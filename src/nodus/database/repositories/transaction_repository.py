"""Persistence of transactions."""

from __future__ import annotations

import builtins
import dataclasses
import sqlite3
from datetime import date
from enum import Enum

from nodus.database.repositories.base import LIKE, RecordRepository, contains
from nodus.models.currency import Currency
from nodus.models.installment_plan import Installment
from nodus.models.money import Money
from nodus.models.names import normalize_name
from nodus.models.transaction import Transaction, TransactionType
from nodus.models.transaction_filter import TransactionFilter

# The amount's currency is the account's, so every read joins accounts. The payee is
# joined so the text search can match its name, and the installment plan for its count.
_FROM = (
    "FROM transactions t JOIN accounts a ON a.id = t.account_id"
    " LEFT JOIN payees p ON p.id = t.payee_id"
    " LEFT JOIN installment_plans ip ON ip.id = t.installment_plan_id"
)
_SELECT = f"SELECT t.*, a.currency, ip.count AS installment_count {_FROM}"


class TransactionRepository(RecordRepository[Transaction]):
    """Reads and writes the ``transactions`` table, income, expenses and both legs of transfers
    alike; the rules live in the services of ``services/transactions``."""

    TABLE = "transactions"

    def add(self, transaction: Transaction) -> Transaction:
        transaction_id = self._insert(
            "INSERT INTO transactions"
            " (account_id, type, amount_cents, occurred_on, category_id, note, transfer_id,"
            " payee_id, refund_of_id, installment_plan_id, installment_number)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            self._values(transaction),
        )
        return dataclasses.replace(transaction, id=transaction_id)

    def update(self, transaction: Transaction) -> None:
        self._execute(
            "UPDATE transactions SET account_id = ?, type = ?, amount_cents = ?, occurred_on = ?,"
            " category_id = ?, note = ?, transfer_id = ?, payee_id = ?, refund_of_id = ?,"
            " installment_plan_id = ?, installment_number = ?,"
            " updated_at = strftime('%Y-%m-%dT%H:%M:%S', 'now')"
            " WHERE id = ?",
            (*self._values(transaction), transaction.id),
        )

    def get(self, transaction_id: int) -> Transaction | None:
        row = self._fetch_one(f"{_SELECT} WHERE t.id = ?", (transaction_id,))
        return self._from_row(row) if row else None

    def list_transfer_legs(self, transfer_id: str) -> list[Transaction]:
        return self.list_legs_of([transfer_id])

    def get_many(self, transaction_ids: list[int]) -> list[Transaction]:
        """The transactions with these ids, in one query however many there are."""
        rows = self._fetch_in(f"{_SELECT} WHERE t.id IN ({{}})", transaction_ids)
        return [self._from_row(row) for row in rows]

    def list_legs_of(self, transfer_ids: list[str]) -> list[Transaction]:
        """Both legs of each of these transfers, in one query however many there are."""
        rows = self._fetch_in(f"{_SELECT} WHERE t.transfer_id IN ({{}})", transfer_ids)
        return [self._from_row(row) for row in rows]

    def list(self, criteria: TransactionFilter) -> list[Transaction]:
        """Matching transactions, newest first."""
        conditions, params = self._where(criteria)
        sql = _SELECT
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY t.occurred_on DESC, t.id DESC"
        if criteria.limit is not None:
            sql += " LIMIT ?"
            params.append(criteria.limit)
        return [self._from_row(row) for row in self._fetch_all(sql, params)]

    def date_range(self, criteria: TransactionFilter) -> tuple[date, date] | None:
        """The first and last day of the matching transactions, or None if there are none."""
        conditions, params = self._where(criteria)
        sql = f"SELECT MIN(t.occurred_on), MAX(t.occurred_on) {_FROM}"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        first, last = self._fetch_row(sql, params)
        if first is None:
            return None
        return date.fromisoformat(first), date.fromisoformat(last)

    def list_refunds_of(self, expense_id: int) -> builtins.list[Transaction]:
        """The refunds of ``expense_id``, newest first."""
        rows = self._fetch_all(
            f"{_SELECT} WHERE t.refund_of_id = ? ORDER BY t.occurred_on DESC, t.id DESC",
            (expense_id,),
        )
        return [self._from_row(row) for row in rows]

    def refund_totals(self) -> dict[int, builtins.list[Money]]:
        """What has been refunded of each refunded expense, one amount per currency."""
        rows = self._fetch_all(
            "SELECT t.refund_of_id, a.currency, SUM(t.amount_cents) AS cents"
            " FROM transactions t JOIN accounts a ON a.id = t.account_id"
            " WHERE t.refund_of_id IS NOT NULL GROUP BY t.refund_of_id, a.currency"
        )
        totals: dict[int, list[Money]] = {}
        for row in rows:
            money = Money(row["cents"], Currency(row["currency"]))
            totals.setdefault(row["refund_of_id"], []).append(money)
        return totals

    def unlink_refunds_of(self, expense_id: int) -> None:
        """Turns the refunds of ``expense_id`` back into plain income."""
        self._execute(
            "UPDATE transactions SET refund_of_id = NULL WHERE refund_of_id = ?", (expense_id,)
        )

    def delete(self, transaction_id: int) -> None:
        self._delete_id(transaction_id)

    def delete_transfer(self, transfer_id: str) -> None:
        self._execute("DELETE FROM transactions WHERE transfer_id = ?", (transfer_id,))

    def delete_installments(self, plan_id: int) -> None:
        """Deletes every installment of a purchase; a trigger then deletes its plan."""
        self._execute("DELETE FROM transactions WHERE installment_plan_id = ?", (plan_id,))

    @staticmethod
    def _where(criteria: TransactionFilter) -> tuple[builtins.list[str], builtins.list[object]]:
        conditions: list[str] = []
        params: list[object] = []
        for attribute, condition in _MATCHES:
            value = getattr(criteria, attribute)
            if value is not None:
                conditions.append(condition)
                params.extend([_sql_value(value)] * condition.count("?"))
        if criteria.own_only:
            conditions.append("(a.excluded = 0 OR t.transfer_id IS NOT NULL)")
        if criteria.is_transfer is not None:
            conditions.append(
                "t.transfer_id IS NOT NULL" if criteria.is_transfer else "t.transfer_id IS NULL"
            )
        if criteria.refund_linked is not None:
            linked = (
                "(t.refund_of_id IS NOT NULL"
                " OR EXISTS (SELECT 1 FROM transactions r WHERE r.refund_of_id = t.id))"
            )
            conditions.append(linked if criteria.refund_linked else f"NOT {linked}")
        if criteria.text:
            condition, values = _text_condition(criteria.text)
            conditions.append(condition)
            params.extend(values)
        return conditions, params

    @staticmethod
    def _values(transaction: Transaction) -> tuple[object, ...]:
        installment = transaction.installment
        return (
            transaction.account_id,
            transaction.type.value,
            transaction.amount.cents,
            transaction.occurred_on.isoformat(),
            transaction.category_id,
            transaction.note,
            transaction.transfer_id,
            transaction.payee_id,
            transaction.refund_of_id,
            installment.plan_id if installment else None,
            installment.number if installment else None,
        )

    @staticmethod
    def _from_row(row: sqlite3.Row) -> Transaction:
        return Transaction(
            id=row["id"],
            account_id=row["account_id"],
            type=TransactionType(row["type"]),
            amount=Money(row["amount_cents"], Currency(row["currency"])),
            occurred_on=date.fromisoformat(row["occurred_on"]),
            category_id=row["category_id"],
            note=row["note"],
            transfer_id=row["transfer_id"],
            payee_id=row["payee_id"],
            refund_of_id=row["refund_of_id"],
            installment=(
                Installment(
                    row["installment_plan_id"], row["installment_number"], row["installment_count"]
                )
                if row["installment_plan_id"] is not None
                else None
            ),
        )


# The filters that hold a value to compare with: the criteria's attribute, and the
# condition it adds, with one ``?`` per time the value is used.
_MATCHES = (
    ("start", "t.occurred_on >= ?"),
    ("end", "t.occurred_on <= ?"),
    ("account_id", "t.account_id = ?"),
    ("category_id", "t.category_id IN (SELECT id FROM categories WHERE id = ? OR parent_id = ?)"),
    ("payee_id", "t.payee_id = ?"),
    ("tag_id", "t.id IN (SELECT transaction_id FROM transaction_tags WHERE tag_id = ?)"),
    ("installment_plan_id", "t.installment_plan_id = ?"),
    ("type", "t.type = ?"),
)


def _sql_value(value: object) -> object:
    """``value`` as SQLite stores it: days as ISO text, and enums by their value."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    return value


def _text_condition(text: str) -> tuple[str, list[str]]:
    """The search box: the note, and the payee and tag names however they are written;
    only the note when the text is all signs, which names drop."""
    name_text = normalize_name(text)
    if not name_text:
        return f"t.note {LIKE}", [contains(text)]
    return (
        f"(t.note {LIKE} OR p.normalized_name {LIKE} OR t.id IN ("
        "SELECT tt.transaction_id FROM transaction_tags tt"
        f" JOIN tags g ON g.id = tt.tag_id WHERE g.normalized_name {LIKE}))",
        [contains(text), contains(name_text), contains(name_text)],
    )
