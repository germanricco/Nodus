"""Turns stored transactions into the rows people read in lists.

A transfer is stored as two legs but is one movement for the user, so its legs collapse
into a single row. The transactions page and the dashboard share these rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from nodus.i18n import N_, _
from nodus.models.identity import saved_id
from nodus.models.money import Money
from nodus.models.period import format_date
from nodus.models.tag import Tag
from nodus.models.transaction import Transaction, TransactionType, transfer_id_of
from nodus.services.container import Services
from nodus.ui.text.formatting import amount_text

TRANSFER_LABEL = N_("Transferencia")


def refund_of_text(expense: Transaction, description: str) -> str:
    """ "Reembolso de «Zapatillas» del 20/10/2026"."""
    return _("Reembolso de «{description}» del {date}").format(
        description=description, date=format_date(expense.occurred_on)
    )


def upcoming_text(day: date) -> str:
    """ "Se descuenta el 10/12/2026", for a movement dated later than today."""
    return _("Se descuenta el {date}").format(date=format_date(day))


def edit_text(transaction: Transaction) -> str:
    """An installment edits, and deletes, its whole purchase; the menus say so."""
    return _("Editar compra") if transaction.installment else _("Editar")


def delete_text(transaction: Transaction) -> str:
    return _("Eliminar compra") if transaction.installment else _("Eliminar")


def refunded_text(amounts: list[Money], hidden: bool) -> str:
    """ "Reembolsado $ 400,00", or "Reembolsado $ 400,00 + US$ 2,00" across currencies."""
    return _("Reembolsado {amounts}").format(
        amounts=" + ".join(amount_text(amount, hidden) for amount in amounts)
    )


@dataclass(frozen=True)
class TransactionListItem:
    """Display texts for one movement. ``transaction`` is the outgoing leg of a transfer.

    ``upcoming`` marks one dated after today, such as an installment still to come: it is
    shown dimmed, since it has not come off the account yet.
    """

    transaction: Transaction
    description: str
    category_name: str
    category_color: str | None
    payee_name: str
    account_text: str
    amount_text: str  # a transfer between currencies: what left → what arrived
    tone: str  # "positive", "negative" or "neutral", as MoneyLabel uses it
    refund_text: str = ""  # what the refund pays back, or what was refunded of the expense
    tags: tuple[Tag, ...] = ()
    upcoming: bool = False
    sent_text: str = ""  # a transfer between currencies: what left its account
    received_text: str = ""  # and what arrived at the other
    note: str = ""  # the note as written, with its installment; no category in its place
    amounts_hidden: bool = False  # the user hides amounts: only their currency shows

    @property
    def short_amount_text(self) -> str:
        """The amount where there is room for one: what left, for a transfer between
        currencies."""
        return self.sent_text or self.amount_text

    @property
    def occurred_on(self) -> date:
        return self.transaction.occurred_on

    @property
    def is_transfer(self) -> bool:
        return self.transaction.is_transfer

    @property
    def is_refund(self) -> bool:
        """An income that pays back an expense."""
        return self.transaction.refund_of_id is not None


class TransactionListBuilder:
    """Builds list items, looking up account and category names once per build."""

    def __init__(self, services: Services) -> None:
        self._services = services

    def build(
        self, transactions: list[Transaction], hidden: bool = False
    ) -> list[TransactionListItem]:
        """One item per movement, in the order given; a transfer appears where its first leg is.
        With ``hidden``, the amounts show only their currency, as the user asked with the eye.

        When a filter returned only one leg of a transfer (e.g. filtering by account), the
        other leg is fetched so the row can still show both accounts.
        """
        self._account_names = {
            saved_id(account): account.name
            for account in self._services.accounts.list_accounts(include_archived=True)
        }
        self._categories = {c.id: c for c in self._services.categories.list_categories()}
        # Keyed by id or None, so a movement without a payee reads as no name.
        self._payee_names: dict[int | None, str] = {
            saved_id(p): p.name for p in self._services.payees.list_payees()
        }
        self._refunded = self._services.refunds.totals()
        self._tags = self._services.transactions.tags_for([saved_id(t) for t in transactions])
        # What the rows point to, read in two queries instead of one per row.
        self._refunded_expenses = self._services.transactions.get_many(
            list({t.refund_of_id for t in transactions if t.refund_of_id is not None})
        )
        self._transfers = self._services.transfers.get_many(
            list({t.transfer_id for t in transactions if t.transfer_id is not None})
        )
        self._today = self._services.clock.today()
        self._hidden = hidden
        items: list[TransactionListItem] = []
        seen_transfers: set[str] = set()
        for transaction in transactions:
            if not transaction.is_transfer:
                items.append(self._regular_item(transaction))
            elif (transfer_id := transfer_id_of(transaction)) not in seen_transfers:
                seen_transfers.add(transfer_id)
                items.append(self._transfer_item(transfer_id))
        return items

    def describe(self, transaction: Transaction) -> str:
        """The note, or the category's name when there is none."""
        return transaction.note or self._categories[transaction.category_id].name

    def _refund_text(self, transaction: Transaction) -> str:
        if transaction.refund_of_id is not None:
            expense = self._refunded_expenses[transaction.refund_of_id]
            return refund_of_text(expense, self.describe(expense))
        if saved_id(transaction) in self._refunded:
            return refunded_text(self._refunded[saved_id(transaction)], self._hidden)
        return ""

    def _regular_item(self, transaction: Transaction) -> TransactionListItem:
        category = self._categories[transaction.category_id]
        description = self.describe(transaction)
        note = transaction.note
        if transaction.installment is not None:
            description += f" · {transaction.installment.label}"
            note = " · ".join(part for part in (note, transaction.installment.label) if part)
        return TransactionListItem(
            transaction=transaction,
            description=description,
            category_name=category.name,
            category_color=category.color,
            payee_name=self._payee_names.get(transaction.payee_id, ""),
            account_text=self._account_names[transaction.account_id],
            amount_text=amount_text(transaction.signed_amount, self._hidden),
            tone="positive" if transaction.type is TransactionType.INCOME else "negative",
            refund_text=self._refund_text(transaction),
            tags=tuple(self._tags.get(saved_id(transaction), [])),
            note=note,
            upcoming=transaction.occurred_on > self._today,
            amounts_hidden=self._hidden,
        )

    def _transfer_item(self, transfer_id: str) -> TransactionListItem:
        transfer = self._transfers[transfer_id]
        outgoing, incoming = transfer.outgoing, transfer.incoming
        sent_text = amount_text(outgoing.amount, self._hidden)
        shown = sent_text
        received_text = ""
        if incoming.amount.currency is not outgoing.amount.currency:
            received_text = amount_text(incoming.amount, self._hidden)
            shown += f" → {received_text}"
        return TransactionListItem(
            transaction=outgoing,
            description=outgoing.note or _(TRANSFER_LABEL),
            category_name=_(TRANSFER_LABEL),
            category_color=None,
            payee_name="",
            account_text=(
                f"{self._account_names[outgoing.account_id]}"
                f" → {self._account_names[incoming.account_id]}"
            ),
            amount_text=shown,
            tone="neutral",
            upcoming=outgoing.occurred_on > self._today,
            sent_text=sent_text,
            received_text=received_text,
            amounts_hidden=self._hidden,
        )
