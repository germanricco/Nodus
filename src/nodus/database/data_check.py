"""The rules the services keep when saving that the schema cannot: each check finds the rows
that break one of them.

The checks read rows as they are stored and never build a model from them, so a row a
model would reject is found here instead of stopping the reading. They only read: fixing
what they find is the user's, from the usual screens or by restoring a copy.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from nodus.models.currency import HOME_CURRENCY, Currency
from nodus.models.money import CENTS_PER_UNIT, MAX_CENTS
from nodus.models.names import normalize_name
from nodus.models.period import FIRST_DAY, LAST_DAY, format_date

Check = Callable[[sqlite3.Connection], list["ProblemRow"]]


@dataclass(frozen=True)
class ProblemRow:
    """A row that breaks a rule: its ``table`` and ``id`` (a transfer's is its
    ``transfer_id``), and a ``label`` to find it in Nodus, such as the day, account and
    payee of a movement. ``id`` is None for something missing."""

    table: str
    id: int | str | None
    label: str


def _rows(
    connection: sqlite3.Connection, sql: str, params: Iterable[object] = ()
) -> list[sqlite3.Row]:
    return connection.execute(sql, tuple(params)).fetchall()


def _day(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def _shown_day(text: str) -> str:
    day = _day(text)
    return format_date(day) if day else text


def _joined(*parts: str | None) -> str:
    return " · ".join(part for part in parts if part)


_MOVEMENT = (
    "SELECT t.id, t.occurred_on, a.name AS account, p.name AS payee, c.name AS category,"
    " t.note FROM transactions t LEFT JOIN accounts a ON a.id = t.account_id"
    " LEFT JOIN payees p ON p.id = t.payee_id LEFT JOIN categories c ON c.id = t.category_id"
)


def _movements(connection: sqlite3.Connection, ids: Iterable[int]) -> list[ProblemRow]:
    """Movements named as the lists show them: day, account and payee (or category, or
    note)."""
    found = []
    for transaction_id in sorted(set(ids)):
        row = connection.execute(f"{_MOVEMENT} WHERE t.id = ?", (transaction_id,)).fetchone()
        label = _joined(
            _shown_day(row["occurred_on"]),
            row["account"],
            row["payee"] or row["category"] or row["note"],
        )
        found.append(ProblemRow("transactions", transaction_id, label))
    return found


def _named(connection: sqlite3.Connection, table: str, ids: Iterable[int]) -> list[ProblemRow]:
    return [
        ProblemRow(table, row_id, connection.execute(
            f"SELECT name FROM {table} WHERE id = ?", (row_id,)  # noqa: S608 - fixed tables
        ).fetchone()[0])
        for row_id in sorted(set(ids))
    ]  # fmt: skip


def _labelled(table: str, rows: Iterable[tuple[int | str, str]]) -> list[ProblemRow]:
    return [ProblemRow(table, row_id, label) for row_id, label in sorted(set(rows))]


def _whole_units_only(currency: str) -> bool:
    return Currency(currency).decimals == 0


def amount_out_of_range(connection: sqlite3.Connection) -> list[ProblemRow]:
    """An amount beyond what Nodus can add up, or with cents in a currency without them."""

    def wrong(cents: int, currency: str) -> bool:
        return abs(cents) > MAX_CENTS or (
            _whole_units_only(currency) and cents % CENTS_PER_UNIT != 0
        )

    def amounts(sql: str) -> list[int]:
        return [row[0] for row in _rows(connection, sql) if wrong(row[1], row[2])]

    accounts = "JOIN accounts a ON a.id = x.account_id"
    found = _movements(
        connection,
        amounts(f"SELECT x.id, x.amount_cents, a.currency FROM transactions x {accounts}"),
    )
    found += _named(
        connection, "accounts", amounts("SELECT id, initial_balance_cents, currency FROM accounts")
    )
    found += _named(
        connection,
        "recurring_charges",
        amounts("SELECT id, amount_cents, currency FROM recurring_charges"),
    )
    found += _named(connection, "goals", amounts("SELECT id, target_cents, currency FROM goals"))
    found += _budgets(
        connection,
        amounts(
            f"SELECT id, amount_cents, '{HOME_CURRENCY.value}' FROM budget_limits"
            " WHERE amount_cents IS NOT NULL"
        ),
    )
    found += _adjustments(
        connection,
        amounts(f"SELECT x.id, x.amount_cents, a.currency FROM value_adjustments x {accounts}"),
    )
    found += _plans(
        connection,
        amounts(
            "SELECT p.id, p.total_cents, MIN(a.currency) FROM installment_plans p"
            " JOIN transactions t ON t.installment_plan_id = p.id"
            " JOIN accounts a ON a.id = t.account_id GROUP BY p.id"
        ),
    )
    return found  # fmt: skip


def _budgets(connection: sqlite3.Connection, ids: Iterable[int]) -> list[ProblemRow]:
    rows = []
    for budget_id in set(ids):
        name, month = connection.execute(
            "SELECT c.name, b.start_month FROM budget_limits b"
            " JOIN categories c ON c.id = b.category_id WHERE b.id = ?",
            (budget_id,),
        ).fetchone()
        rows.append((budget_id, _joined(name, month)))
    return _labelled("budget_limits", rows)


def _adjustments(connection: sqlite3.Connection, ids: Iterable[int]) -> list[ProblemRow]:
    rows = []
    for adjustment_id in set(ids):
        day, account = connection.execute(
            "SELECT x.occurred_on, a.name FROM value_adjustments x"
            " JOIN accounts a ON a.id = x.account_id WHERE x.id = ?",
            (adjustment_id,),
        ).fetchone()
        rows.append((adjustment_id, _joined(_shown_day(day), account)))
    return _labelled("value_adjustments", rows)


def _plans(connection: sqlite3.Connection, ids: Iterable[int]) -> list[ProblemRow]:
    """A purchase in installments, named as its first installment."""
    rows = []
    for plan_id in set(ids):
        first = connection.execute(
            "SELECT MIN(id) FROM transactions WHERE installment_plan_id = ?", (plan_id,)
        ).fetchone()[0]
        label = _movements(connection, [first])[0].label if first else ""
        rows.append((plan_id, label))
    return _labelled("installment_plans", rows)


def _transfers(connection: sqlite3.Connection, ids: Iterable[str]) -> list[ProblemRow]:
    """A transfer, named as its first leg."""
    rows = []
    for transfer_id in set(ids):
        first = connection.execute(
            "SELECT MIN(id) FROM transactions WHERE transfer_id = ?", (transfer_id,)
        ).fetchone()[0]
        rows.append((transfer_id, _movements(connection, [first])[0].label))
    return _labelled("transfers", rows)


def date_out_of_range(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A date that is not one, or falls outside the calendar Nodus works in."""

    def wrong(text: str | None, optional: bool = False) -> bool:
        if text is None:
            return not optional
        day = _day(text)
        return day is None or not FIRST_DAY <= day <= LAST_DAY

    def ids(sql: str, optional: bool = False) -> list[int]:
        return [
            row[0]
            for row in _rows(connection, sql)
            if any(wrong(value, optional) for value in tuple(row)[1:])
        ]

    found = _movements(connection, ids("SELECT id, occurred_on FROM transactions"))
    found += _named(
        connection, "recurring_charges", ids("SELECT id, next_due_on FROM recurring_charges")
    )
    found += _named(connection, "goals", ids("SELECT id, target_date FROM goals", optional=True))
    found += _plans(
        connection, ids("SELECT id, first_due_on, settled_on FROM installment_plans", optional=True)
    )
    found += _adjustments(connection, ids("SELECT id, occurred_on FROM value_adjustments"))
    found += _labelled(
        "exchange_rates",
        [
            (row[0], _joined(row[1], row[2]))
            for row in _rows(connection, "SELECT id, rate_date, base_currency FROM exchange_rates")
            if wrong(row[1])
        ],
    )
    found += _budgets(
        connection,
        [
            row[0]
            for row in _rows(connection, "SELECT id, start_month FROM budget_limits")
            if wrong(f"{row[1]}-01")
        ],
    )
    return found  # fmt: skip


def category_of_other_kind(connection: sqlite3.Connection) -> list[ProblemRow]:
    """An expense in an income category, or the other way around."""
    rows = _rows(
        connection,
        "SELECT t.id FROM transactions t JOIN categories c ON c.id = t.category_id"
        " WHERE c.kind <> t.type",
    )
    return _movements(connection, (row[0] for row in rows))


def refund_of_non_expense(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A refund that is not an income, or of something that is not an expense, such as a
    transfer."""
    rows = _rows(
        connection,
        "SELECT r.id FROM transactions r JOIN transactions e ON e.id = r.refund_of_id"
        " WHERE r.type <> 'income' OR r.transfer_id IS NOT NULL"
        " OR e.type <> 'expense' OR e.transfer_id IS NOT NULL",
    )
    return _movements(connection, (row[0] for row in rows))


def refunds_exceed_expense(connection: sqlite3.Connection) -> list[ProblemRow]:
    """An expense whose refunds in its own currency add up to more than it."""
    rows = _rows(
        connection,
        "SELECT e.id FROM transactions e JOIN accounts ea ON ea.id = e.account_id"
        " JOIN transactions r ON r.refund_of_id = e.id JOIN accounts ra ON ra.id = r.account_id"
        " WHERE ra.currency = ea.currency GROUP BY e.id"
        " HAVING SUM(r.amount_cents) > e.amount_cents",
    )
    return _movements(connection, (row[0] for row in rows))


def transfer_legs(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A transfer without exactly one leg out and one in, in two different accounts."""
    rows = _rows(
        connection,
        "SELECT transfer_id FROM transactions WHERE transfer_id IS NOT NULL"
        " GROUP BY transfer_id HAVING COUNT(*) <> 2"
        " OR SUM(type = 'expense') <> 1 OR COUNT(DISTINCT account_id) <> 2",
    )
    return _transfers(connection, (row[0] for row in rows))


def transfer_amounts(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A transfer between two accounts in one currency that takes out one amount and puts
    in another."""
    rows = _rows(
        connection,
        "SELECT t.transfer_id FROM transactions t JOIN accounts a ON a.id = t.account_id"
        " WHERE t.transfer_id IS NOT NULL GROUP BY t.transfer_id"
        " HAVING COUNT(*) = 2 AND COUNT(DISTINCT a.currency) = 1"
        " AND COUNT(DISTINCT t.amount_cents) > 1",
    )
    return _transfers(connection, (row[0] for row in rows))


def transfer_leg_extras(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A leg of a transfer with a payee, a refund or an installment, which only a
    movement can have."""
    rows = _rows(
        connection,
        "SELECT id FROM transactions WHERE transfer_id IS NOT NULL AND (payee_id IS NOT NULL"
        " OR refund_of_id IS NOT NULL OR installment_plan_id IS NOT NULL)",
    )
    return _movements(connection, (row[0] for row in rows))


def installment_plan_rows(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A purchase in installments whose installments are not 1 to N, do not add up to its
    total, are not expenses or are worth less than one unit of their currency."""
    wrong = []
    for plan in _rows(connection, "SELECT id, count, total_cents FROM installment_plans"):
        installments = _rows(
            connection,
            "SELECT t.installment_number, t.amount_cents, t.type, t.transfer_id, a.currency"
            " FROM transactions t JOIN accounts a ON a.id = t.account_id"
            " WHERE t.installment_plan_id = ?",
            (plan["id"],),
        )
        numbers = sorted(row[0] or 0 for row in installments)
        unit = {row[4]: CENTS_PER_UNIT if _whole_units_only(row[4]) else 1 for row in installments}
        if (
            numbers != list(range(1, plan["count"] + 1))
            or sum(row[1] for row in installments) != plan["total_cents"]
            or any(row[2] != "expense" or row[3] is not None for row in installments)
            or any(row[1] < unit[row[4]] for row in installments)
        ):
            wrong.append(plan["id"])
    return _plans(connection, wrong)


SYSTEM_KINDS = ("expense", "income")
REFUNDS = "refunds"


def category_tree(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A category deeper than a subcategory, of another kind than its parent, or under
    «Otros» or the refunds category, which take no subcategories."""
    rows = _rows(
        connection,
        "SELECT c.id FROM categories c JOIN categories p ON p.id = c.parent_id"
        " WHERE p.parent_id IS NOT NULL OR p.kind <> c.kind"
        " OR p.is_system = 1 OR p.is_refunds = 1",
    )
    return _named(connection, "categories", (row[0] for row in rows))


def system_categories(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A category Nodus needs that is missing, or there twice: «Otros» of each kind and
    the refunds one. Its ``label`` says which: the kind, or ``REFUNDS``."""
    sql = "SELECT kind, COUNT(*) FROM categories WHERE is_system = 1 GROUP BY kind"
    counts: dict[str, int] = {row[0]: row[1] for row in _rows(connection, sql)}
    counts[REFUNDS] = connection.execute(
        "SELECT COUNT(*) FROM categories WHERE is_refunds = 1"
    ).fetchone()[0]
    return [
        ProblemRow("categories", None, key)
        for key in (*SYSTEM_KINDS, REFUNDS)
        if counts.get(key, 0) != 1
    ]


def duplicate_names(connection: sqlite3.Connection) -> list[ProblemRow]:
    """Two accounts, or two categories of one kind under one parent, whose names are the
    same once accents, case and signs are left aside."""

    def repeated(table: str, sql: str) -> list[ProblemRow]:
        groups: defaultdict[tuple[object, ...], list[int]] = defaultdict(list)
        for row in _rows(connection, sql):
            groups[(*tuple(row)[2:], normalize_name(row[1]))].append(row[0])
        return _named(
            connection, table, (i for ids in groups.values() if len(ids) > 1 for i in ids)
        )

    return repeated("accounts", "SELECT id, name FROM accounts") + repeated(
        "categories", "SELECT id, name, kind, parent_id FROM categories"
    )


def stale_names(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A payee, tag or group whose name has no letters or numbers, or whose stored form
    for comparing is not that of its name, so looking it up would miss it."""
    found = []
    for table in ("payees", "tags", "account_groups"):
        rows = _rows(connection, f"SELECT id, name, normalized_name FROM {table}")  # noqa: S608
        found += _labelled(table, [
            (row[0], row[1])
            for row in rows
            if not normalize_name(row[1]) or normalize_name(row[1]) != row[2]
        ])  # fmt: skip
    return found


def budget_category(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A budget on a subcategory or on an income category: budgets go on the main
    expense categories."""
    rows = _rows(
        connection,
        "SELECT b.id FROM budget_limits b JOIN categories c ON c.id = b.category_id"
        " WHERE c.parent_id IS NOT NULL OR c.kind <> 'expense'",
    )
    return _budgets(connection, (row[0] for row in rows))


def goal_accounts(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A goal without accounts or with a credit card, or one an account gives more than it
    has: its shares in the goals in progress add up to over 100 %."""
    rows = _rows(
        connection,
        "SELECT g.id FROM goals g WHERE NOT EXISTS"
        " (SELECT 1 FROM goal_accounts s WHERE s.goal_id = g.id)"
        " UNION SELECT s.goal_id FROM goal_accounts s JOIN accounts a ON a.id = s.account_id"
        " WHERE a.type = 'credit_card'"
        " UNION SELECT s.goal_id FROM goal_accounts s JOIN goals g ON g.id = s.goal_id"
        " WHERE g.is_archived = 0 AND s.account_id IN (SELECT s2.account_id FROM goal_accounts s2"
        " JOIN goals g2 ON g2.id = s2.goal_id WHERE g2.is_archived = 0"
        " GROUP BY s2.account_id HAVING SUM(s2.share_percent) > 100)",
    )
    return _named(connection, "goals", (row[0] for row in rows))


def value_adjustment_account(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A change of value on an account that is not savings or an investment."""
    rows = _rows(
        connection,
        "SELECT x.id FROM value_adjustments x JOIN accounts a ON a.id = x.account_id"
        " WHERE a.type NOT IN ('savings', 'investment')",
    )
    return _adjustments(connection, (row[0] for row in rows))


def recurring_charge_rules(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A charge in an income category, or in a currency other than its account's that is
    not dollars paid from pesos."""
    rows = _rows(
        connection,
        "SELECT r.id FROM recurring_charges r JOIN categories c ON c.id = r.category_id"
        " JOIN accounts a ON a.id = r.account_id WHERE c.kind <> 'expense'"
        " OR (r.currency <> a.currency AND NOT (r.currency = ? AND a.currency = ?))",
        (Currency.USD.value, HOME_CURRENCY.value),
    )
    return _named(connection, "recurring_charges", (row[0] for row in rows))


def exchange_rate_value(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A rate that is not a positive, finite number."""

    def wrong(text: str) -> bool:
        try:
            value = Decimal(text)
        except InvalidOperation:
            return True
        return not value.is_finite() or value <= 0

    rows = _rows(connection, "SELECT id, rate_date, base_currency, rate FROM exchange_rates")
    return _labelled(
        "exchange_rates", [(row[0], _joined(row[1], row[2])) for row in rows if wrong(row[3])]
    )


_NAMED_TABLES = frozenset(
    {"accounts", "account_groups", "categories", "goals", "payees", "recurring_charges", "tags"}
)


def missing_references(connection: sqlite3.Connection) -> list[ProblemRow]:
    """A row that points to another that is no longer there, such as a movement of an
    account that was removed."""
    found: list[ProblemRow] = []
    for table, row_id, _parent, _key in _rows(connection, "PRAGMA foreign_key_check"):
        if table == "transactions":
            found += _movements(connection, [row_id])
        elif table in _NAMED_TABLES:
            found += _named(connection, table, [row_id])
        else:
            found.append(ProblemRow(table, row_id, ""))
    return list(dict.fromkeys(found))


CHECKS: dict[str, Check] = {
    check.__name__: check
    for check in (
        missing_references,
        amount_out_of_range,
        date_out_of_range,
        category_of_other_kind,
        refund_of_non_expense,
        refunds_exceed_expense,
        transfer_legs,
        transfer_amounts,
        transfer_leg_extras,
        installment_plan_rows,
        category_tree,
        system_categories,
        duplicate_names,
        stale_names,
        budget_category,
        goal_accounts,
        value_adjustment_account,
        recurring_charge_rules,
        exchange_rate_value,
    )
}
