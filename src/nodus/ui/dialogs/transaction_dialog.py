"""Dialog to record or edit an expense, an income or a transfer."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from PySide6.QtGui import QShortcut, QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from nodus.i18n import N_, _
from nodus.models.account import Account
from nodus.models.currency import HOME_CURRENCY, Currency
from nodus.models.exchange_rate import ImpliedRate, implied_rate
from nodus.models.identity import saved_id
from nodus.models.money import Money
from nodus.models.payee import Payee
from nodus.models.transaction import (
    Transaction,
    TransactionType,
    balance_effect,
    transfer_id_of,
)
from nodus.models.transaction_filter import TransactionFilter
from nodus.services.container import Services
from nodus.services.errors import Field, ValidationError
from nodus.services.transactions.transaction_service import TransactionDraft
from nodus.services.transactions.transfer_service import TransferDraft
from nodus.ui.dialogs.account_fields import required_account, selectable_accounts
from nodus.ui.dialogs.form_dialog import (
    ACCOUNT_PLACEHOLDER,
    CATEGORY_PLACEHOLDER,
    CHOOSE_ACCOUNT,
    CHOOSE_CATEGORY,
    SAVE_CHANGES,
    TYPE_AMOUNT,
    FormDialog,
)
from nodus.ui.dialogs.installment_fields import TOTAL, InstallmentFields, ask_count
from nodus.ui.dialogs.refund_extra_dialog import RefundExtraDialog
from nodus.ui.dialogs.refund_picker import RefundField
from nodus.ui.event_bus import EventBus
from nodus.ui.shortcuts import SAVE_AND_ADD_ANOTHER, with_keys
from nodus.ui.text.formatting import unbroken
from nodus.ui.text.labels import rate_text
from nodus.ui.theme.design import Space
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.inputs.amount_input import AmountInput
from nodus.ui.widgets.inputs.date_input import DateInput
from nodus.ui.widgets.inputs.payee_input import PayeeInput
from nodus.ui.widgets.inputs.segmented import SegmentedControl
from nodus.ui.widgets.inputs.selectors import AccountComboBox, CategoryComboBox
from nodus.ui.widgets.inputs.tag_input import TagInput
from nodus.ui.widgets.money_label import amount_text
from nodus.ui.widgets.style import form_section, hint_label, secondary_button

# Segment order of the mode selector.
EXPENSE_MODE, INCOME_MODE, TRANSFER_MODE = range(3)
MODE_LABELS = [N_("Gasto"), N_("Ingreso"), N_("Transferencia")]
# What the main button of a new movement adds, by mode.
ADD_LABELS = [N_("Agregar gasto"), N_("Agregar ingreso"), N_("Agregar transferencia")]
# What «Guardar y agregar otra» says it saved, by mode.
ADDED_LABELS = [
    N_("Gasto agregado: {amount}."),
    N_("Ingreso agregado: {amount}."),
    N_("Transferencia agregada: {amount}."),
]
FIRST_INSTALLMENT_LABEL = N_("Primera cuota")
_MODE_TYPES = {EXPENSE_MODE: TransactionType.EXPENSE, INCOME_MODE: TransactionType.INCOME}
# The default income category for refunds.


@dataclass(frozen=True)
class TransactionStart:
    """What a new movement starts with when it is added from a page about one account,
    category, payee or tag: that item, already in its field. A category also sets the
    kind of movement, expense or income.

    ``copy_of`` starts it as a copy of a movement («Duplicar»): its kind, accounts,
    amount, payee, category, tags and note, dated today. Never an installment, which
    belongs to a purchase."""

    account_id: int | None = None
    payee: str = ""
    tag: str = ""
    category_id: int | None = None
    copy_of: Transaction | None = None


class TransactionDialog(FormDialog):
    """Records a new movement, or edits ``transaction`` when given.

    One form serves the three modes, showing only the fields each needs. A transfer
    between accounts of different currencies also asks for the amount that arrives and
    shows the rate it implies. When editing, an expense can become an income and vice
    versa, but a transfer stays a transfer, since they are stored differently.

    Choosing a known payee fills in its suggested category, unless the user already
    picked one by hand, which an edited transaction counts as. An income can be linked to
    the expense it pays back; an edited expense shows how much of it was refunded.

    An expense can be paid in installments («Cuotas»). Opening any installment edits the
    whole purchase, which stays an expense.
    """

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        theme_manager: ThemeManager,
        transaction: Transaction | None = None,
        parent: QWidget | None = None,
        start: TransactionStart | None = None,
    ) -> None:
        super().__init__(
            _("Editar transacción") if transaction else _("Nueva transacción"),
            parent,
            _(SAVE_CHANGES) if transaction else _("Agregar transacción"),
        )
        self._services = services
        self._event_bus = event_bus
        self._transaction = transaction
        self._category_picked = transaction is not None
        # The category the form keeps through changes of mode: the edited or copied one's.
        self._kept_category_id = (
            transaction.category_id if transaction and not transaction.is_transfer else None
        )
        # What is being edited, whose effect on today's balance the preview leaves out.
        self._replaced = self._movements_of(transaction) if transaction else []
        self._create_fields(services, theme_manager, transaction)
        self._lay_out()
        if transaction is None:
            self._add_another_button()
        self._connect()
        self._load_accounts()
        if transaction:
            self._load(transaction)
        else:
            self._start(start or TransactionStart())
        self._update_mode()

    def _create_fields(
        self, services: Services, theme_manager: ThemeManager, transaction: Transaction | None
    ) -> None:
        self.mode_input = SegmentedControl([_(label) for label in MODE_LABELS])
        self.add_above_form(self.mode_input)
        # Nothing stands chosen that the user did not choose: only the account comes
        # filled in, with the last one used.
        self.account_input = AccountComboBox()
        self.account_input.set_placeholder(_(ACCOUNT_PLACEHOLDER))
        self.to_account_input = AccountComboBox()
        self.to_account_input.set_placeholder(_(ACCOUNT_PLACEHOLDER))
        # Each account's balance today and how it ends up, at the moment of choosing it.
        self.account_balance = hint_label()
        self.to_account_balance = hint_label()
        # The amount stays where a payment is thought (account, installments, amount), but
        # it is the figure of the form, and the cursor starts in it.
        self.amount_input = AmountInput(HOME_CURRENCY, prominent=True)
        self.amount_in_input = AmountInput(Currency.USD)
        self.installment_fields = InstallmentFields()
        self.installments_hint = hint_label()
        self.installments_hint.hide()
        self.rate_hint = hint_label()
        self.payee_input = PayeeInput(services.payees, self._payee_context)
        self.category_input = CategoryComboBox()
        self.category_input.set_placeholder(_(CATEGORY_PLACEHOLDER))
        self.date_input = DateInput()
        # What may be left empty goes last, under «Opcional», so what is asked stands out
        # and nothing is hidden.
        self.optional_section = form_section(_("Opcional"))
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText(_("Un detalle para recordar"))
        self.tag_input = TagInput(services.tags)
        self.tag_input.line_edit.setPlaceholderText(_("Enter para agregar"))
        self.refund_input = RefundField(
            services, theme_manager, saved_id(transaction) if transaction else None
        )
        self.refunded_hint = hint_label()

    def _add_another_button(self) -> None:
        """«Guardar y agregar otra» (Ctrl+Enter), for several movements in a row: it
        saves, says so above the foot, and leaves the form ready for the next one."""
        self.another_button = secondary_button(_("Guardar y agregar otra"), self._save_another)
        self.another_button.setToolTip(
            with_keys(_(SAVE_AND_ADD_ANOTHER.text), SAVE_AND_ADD_ANOTHER.label)
        )
        self.add_button(self.another_button)
        QShortcut(SAVE_AND_ADD_ANOTHER.sequence, self, self._save_another)
        self.added_label = hint_label()
        self.added_label.hide()
        self.add_below_form(self.added_label)

    def _lay_out(self) -> None:
        self.account_row = _with_line_under(self.account_input, self.account_balance)
        self.to_account_row = _with_line_under(self.to_account_input, self.to_account_balance)
        self.form.addRow(_("Cuenta"), self.account_row)
        self.form.addRow(_("Hacia"), self.to_account_row)
        # How it is paid before how much: the amount then reads as the total or as one
        # installment, and what the installments come to is said once, under it.
        self.form.addRow(_("Cuotas"), self.installment_fields)
        # «Total | Por cuota» says how to read the amount, so it goes next to it, and
        # the hint right under it.
        self.amount_row = QWidget()
        amount_layout = QVBoxLayout(self.amount_row)
        amount_layout.setContentsMargins(0, 0, 0, 0)
        amount_layout.setSpacing(Space.XS)
        amount_line = QHBoxLayout()
        amount_line.setSpacing(Space.S)
        amount_line.addWidget(self.amount_input, stretch=1)
        amount_line.addWidget(self.installment_fields.amount_mode)
        amount_layout.addLayout(amount_line)
        amount_layout.addWidget(self.installments_hint)
        self.form.addRow(_("Monto"), self.amount_row)
        # Each line that follows from a field goes right under it, so the form is filled
        # top to bottom: how much of an expense came back, under its amount, and the
        # expense a refund pays back, under the category that makes it one.
        self.form.addRow("", self.refunded_hint)
        self.form.addRow(_("Entra"), self.amount_in_input)
        self.form.addRow("", self.rate_hint)
        self.form.addRow(_("Beneficiario"), self.payee_input)
        self.form.addRow(_("Categoría"), self.category_input)
        self.form.addRow(_("Reembolso de"), self.refund_input)
        self.form.addRow(_("Fecha"), self.date_input)
        self.form.addRow(self.optional_section)
        self.form.addRow(_("Nota"), self.note_input)
        self.form.addRow(_("Etiquetas"), self.tag_input)

        # The names the services give these fields in their errors.
        self.bind_field(self.account_input, Field.ACCOUNT_ID, Field.FROM_ACCOUNT_ID)
        self.bind_field(self.to_account_input, Field.TO_ACCOUNT_ID)
        self.bind_field(self.amount_input, Field.AMOUNT, Field.AMOUNT_OUT)
        self.bind_field(self.amount_in_input, Field.AMOUNT_IN)
        self.bind_field(self.category_input, Field.CATEGORY_ID)
        self.bind_field(self.date_input, Field.OCCURRED_ON)

    def _connect(self) -> None:
        self.mode_input.changed.connect(self._update_mode)
        self.account_input.currentIndexChanged.connect(self._update_currencies)
        self.to_account_input.currentIndexChanged.connect(self._update_currencies)
        self.amount_input.line_edit.textChanged.connect(self._update_rate_hint)
        self.amount_in_input.line_edit.textChanged.connect(self._update_rate_hint)
        self.payee_input.payee_chosen.connect(self._suggest_category)
        self.category_input.activated.connect(self._category_chosen)
        self.category_input.currentIndexChanged.connect(self._update_refund_row)
        self.refund_input.changed.connect(self._update_refund_row)
        self.installment_fields.changed.connect(self._update_installments)
        if self._transaction is None:
            # What was saved stays said until the next one is begun.
            self.amount_input.line_edit.textEdited.connect(self.added_label.hide)
        self.amount_input.line_edit.textChanged.connect(self._update_installments)
        self.date_input.dateChanged.connect(self._update_installments)
        for signal in (
            self.account_input.currentIndexChanged,
            self.to_account_input.currentIndexChanged,
            self.amount_input.line_edit.textChanged,
            self.amount_in_input.line_edit.textChanged,
            self.installment_fields.changed,
            self.date_input.dateChanged,
        ):
            signal.connect(self._update_balances)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802
        """Sizes the dialog for its widest look, so it keeps its width while installments
        come and go: the amount with «Total | Por cuota», and the labels with «Primera
        cuota». Measured here, once the style sheet has sized everything."""
        self.ensurePolished()
        self.amount_input.keep_room()
        switch = self.installment_fields.amount_mode
        hidden = switch.isHidden()
        switch.show()
        self.amount_row.setMinimumWidth(self.amount_row.sizeHint().width())
        switch.setHidden(hidden)
        self.set_label(self.date_input, _(FIRST_INSTALLMENT_LABEL))
        if self._transaction is None:
            # The main button as wide as its longest text, so no mode widens the foot.
            shown = self.save_button.text()
            widths = []
            for label in ADD_LABELS:
                self.save_button.setText(_(label))
                widths.append(self.save_button.sizeHint().width())
            self.save_button.setText(shown)
            self.save_button.setMinimumWidth(max(widths))
        # The amount's label on the line of its larger text, as every label is on its field's.
        amount_box = self.amount_input.line_edit
        taller = amount_box.sizeHint().height() - self.note_input.sizeHint().height()
        half = taller // 2
        self.form.labelForField(self.amount_row).setContentsMargins(0, half, 0, 0)
        super().showEvent(event)  # gives every label the width of the longest
        self._update_installments()
        # The amount is what is always typed, so it is ready for the keyboard.
        self.amount_input.line_edit.setFocus()
        self.amount_input.line_edit.selectAll()

    def _start(self, start: TransactionStart) -> None:
        """Fills what the page it was opened from already knows; otherwise the account is
        the last one used, where most movements go."""
        if start.copy_of is not None:
            self._copy(start.copy_of)
            return
        self.account_input.offer(start.account_id or self._services.settings.last_account_id())
        if start.payee:
            self.payee_input.set_text(start.payee)
            payee = self._services.payees.find(start.payee)
            if payee is not None:
                self._suggest_category(payee)
        if start.tag:
            self.tag_input.set_names([start.tag])
        if start.category_id is not None:
            category = self._services.categories.get(start.category_id)
            income = category.kind is TransactionType.INCOME
            self.mode_input.set_index(INCOME_MODE if income else EXPENSE_MODE)
            self.category_input.select(category.id)
            self._category_picked = True

    def _payee_context(self) -> tuple[TransactionType | None, int | None]:
        """The kind and category the payee suggestions follow; none for a transfer."""
        if self.is_transfer_mode:
            return None, None
        return _MODE_TYPES[self.mode_input.index()], self.category_input.current_id()

    @property
    def is_transfer_mode(self) -> bool:
        return self.mode_input.index() == TRANSFER_MODE

    # Loading

    def _load_accounts(self) -> None:
        """Active accounts, plus the archived ones the edited movement already uses."""
        used = (
            [leg.account_id for leg in self._legs(self._transaction)] if self._transaction else []
        )
        accounts = selectable_accounts(self._services, used)
        self.account_input.set_accounts(accounts)
        self.to_account_input.set_accounts(accounts)

    def _load(self, transaction: Transaction) -> None:
        if transaction.is_transfer:
            transfer = self._services.transfers.get(transfer_id_of(transaction))
            self.mode_input.set_index(TRANSFER_MODE)
            self.mode_input.set_segment_enabled(EXPENSE_MODE, False)
            self.mode_input.set_segment_enabled(INCOME_MODE, False)
            self.account_input.select(transfer.outgoing.account_id)
            self.to_account_input.select(transfer.incoming.account_id)
            self.amount_input.set_money(transfer.outgoing.amount)
            self.amount_in_input.set_money(transfer.incoming.amount)
        else:
            mode = EXPENSE_MODE if transaction.type is TransactionType.EXPENSE else INCOME_MODE
            self.mode_input.set_index(mode)
            self.mode_input.set_segment_enabled(TRANSFER_MODE, False)
            self.account_input.select(transaction.account_id)
            self.amount_input.set_money(transaction.amount)
            if transaction.installment is not None:
                self._load_purchase(transaction)
                return
            if transaction.payee_id is not None:
                self.payee_input.set_text(self._services.payees.get(transaction.payee_id).name)
            tags = self._services.transactions.tags_for([saved_id(transaction)])
            self.tag_input.set_names([tag.name for tag in tags.get(saved_id(transaction), [])])
            if transaction.refund_of_id is not None:
                self.refund_input.set_expense(
                    self._services.transactions.get(transaction.refund_of_id)
                )
            self._show_refunded(transaction)
        self.date_input.set_day(transaction.occurred_on)
        self.note_input.setText(transaction.note)

    def _copy(self, original: Transaction) -> None:
        """Everything of ``original`` but its day: a copy is dated today."""
        if original.is_transfer:
            transfer = self._services.transfers.get(transfer_id_of(original))
            self.mode_input.set_index(TRANSFER_MODE)
            self.account_input.offer(transfer.outgoing.account_id)
            self.to_account_input.select(transfer.incoming.account_id)
            self.amount_input.set_money(transfer.outgoing.amount)
            self.amount_in_input.set_money(transfer.incoming.amount)
        else:
            income = original.type is TransactionType.INCOME
            self._kept_category_id = original.category_id
            self._category_picked = True
            self.mode_input.set_index(INCOME_MODE if income else EXPENSE_MODE)
            self.account_input.offer(original.account_id)
            self.amount_input.set_money(original.amount)
            self.category_input.select(original.category_id)
            if original.payee_id is not None:
                self.payee_input.set_text(self._services.payees.get(original.payee_id).name)
            tags = self._services.transactions.tags_for([saved_id(original)])
            self.tag_input.set_names([tag.name for tag in tags.get(saved_id(original), [])])
        self.note_input.setText(original.note)

    def _load_purchase(self, installment: Transaction) -> None:
        """An installment opens its whole purchase: the total, the count and the first day.
        A purchase stays an expense."""
        assert installment.installment is not None  # only an installment opens its purchase
        plan = self._services.installments.plan(installment.installment.plan_id)
        self.mode_input.set_segment_enabled(INCOME_MODE, False)
        self.amount_input.set_money(plan.total)
        self.installment_fields.set_plan(plan)
        if installment.payee_id is not None:
            self.payee_input.set_text(self._services.payees.get(installment.payee_id).name)
        tags = self._services.transactions.tags_for([saved_id(installment)])
        self.tag_input.set_names([tag.name for tag in tags.get(saved_id(installment), [])])
        self.date_input.set_day(plan.first_due_on)
        self.note_input.setText(installment.note)

    def _show_refunded(self, transaction: Transaction) -> None:
        """ "Reembolsado $ 400,00 de $ 1.000,00", for an expense with refunds."""
        summary = self._services.refunds.summary(saved_id(transaction))
        if summary.refunds:
            self.refunded_hint.setText(
                _("Reembolsado {refunded} de {amount}").format(
                    refunded=summary.refunded.format(), amount=transaction.amount.format()
                )
            )

    def _movements_of(self, transaction: Transaction) -> list[Transaction]:
        """What saving ``transaction`` replaces: both legs of a transfer, or every
        installment of a purchase."""
        if transaction.installment is not None:
            plan_id = transaction.installment.plan_id
            criteria = TransactionFilter(installment_plan_id=plan_id)
            return self._services.transactions.list_transactions(criteria)
        return self._legs(transaction)

    def _legs(self, transaction: Transaction) -> list[Transaction]:
        if not transaction.is_transfer:
            return [transaction]
        transfer = self._services.transfers.get(transfer_id_of(transaction))
        return [transfer.outgoing, transfer.incoming]

    # Reacting to changes

    def _update_mode(self) -> None:
        transfer = self.is_transfer_mode
        if self._transaction is None:
            self.save_button.setText(_(ADD_LABELS[self.mode_input.index()]))
        self.set_label(self.account_row, _("Desde") if transfer else _("Cuenta"))
        self.form.setRowVisible(self.to_account_row, transfer)
        self.form.setRowVisible(self.payee_input, not transfer)
        self.form.setRowVisible(self.category_input, not transfer)
        self.form.setRowVisible(self.tag_input, not transfer)
        expense = self.mode_input.index() == EXPENSE_MODE
        self.form.setRowVisible(self.refunded_hint, expense and bool(self.refunded_hint.text()))
        self.form.setRowVisible(self.installment_fields, expense)
        if not transfer:
            kind = _MODE_TYPES[self.mode_input.index()]
            self.category_input.set_categories(
                [(None, self._services.categories.category_tree(kind))]
            )
            if self._kept_category_id is not None:
                self.category_input.select(self._kept_category_id)
            payee = self._services.payees.find(self.payee_input.text())
            if payee is not None:
                self._suggest_category(payee)
        self._update_refund_row()
        self._update_currencies()
        self._update_installments()
        self._update_balances()

    def _update_refund_row(self) -> None:
        """«Reembolso de» only for a refund: an income in the refunds category, or one
        already linked to an expense."""
        income = self.mode_input.index() == INCOME_MODE
        linked = self.refund_input.expense_id() is not None
        self.form.setRowVisible(self.refund_input, income and (self._is_refund() or linked))

    def _is_refund(self) -> bool:
        chosen = self.category_input.current_id()
        return chosen is not None and chosen == self._refunds_category_id()

    def _category_chosen(self) -> None:
        """The user picked a category: it is kept over the payee's, and leaving the refunds
        category drops the link to an expense, so no hidden link is ever saved."""
        self._category_picked = True
        if not self._is_refund():
            self.refund_input.set_expense(None)
        self._update_refund_row()

    def _refunds_category_id(self) -> int:
        return saved_id(self._services.categories.refunds_category())

    def _update_installments(self) -> None:
        """Names «Monto» and «Fecha» for what they are in a purchase in installments, and
        shows what the installments come to."""
        fields = self.installment_fields
        in_installments = self.mode_input.index() == EXPENSE_MODE and fields.in_installments
        fields.amount_mode.setVisible(in_installments)
        amount_label = _("Monto")
        if in_installments:
            amount_label = _("Cuota") if fields.is_per_installment else _("Total")
        elif self.is_transfer_mode:
            amount_label = _("Sale")
        self.set_label(self.amount_row, amount_label)
        self.set_label(
            self.date_input, _(FIRST_INSTALLMENT_LABEL) if in_installments else _("Fecha")
        )
        try:
            amount = self.amount_input.money()
        except ValidationError:
            amount = None
        hint = fields.hint_text(amount, self.date_input.day()) if in_installments else None
        self.installments_hint.setText(hint or "")
        self.installments_hint.setVisible(hint is not None)

    def _update_balances(self) -> None:
        """«Saldo: $ 848.460,85 → $ 823.560,85» under each account: today's balance, the
        one the bank shows, and how it ends up with what is typed; «quedará» when part
        of the movement is still to come. When nothing changes, as when editing without
        touching the amount, the balance is said once."""
        outgoing, incoming = self._balance_changes()
        rows = (
            (self.account_row, self.account_input, self.account_balance, outgoing),
            (self.to_account_row, self.to_account_input, self.to_account_balance, incoming),
        )
        hidden = self._services.settings.amounts_hidden()
        for row, field, label, change in rows:
            account = field.current_account()
            label.setVisible(account is not None and self.form.isRowVisible(row))
            if account is None or label.isHidden():
                continue
            preview = self._services.accounts.balance_preview(
                saved_id(account), change or Money.zero(account.currency), self._replaced
            )
            now = unbroken(amount_text(preview.now, hidden))
            after = unbroken(amount_text(preview.after, hidden))
            if change is None or preview.after == preview.now:
                label.setText(_("Saldo: {now}").format(now=now))
            elif self._still_to_come():
                label.setText(_("Saldo: {now} → quedará {after}").format(now=now, after=after))
            else:
                label.setText(_("Saldo: {now} → {after}").format(now=now, after=after))

    def _balance_changes(self) -> tuple[Money | None, Money | None]:
        """What the typed movement does to its account and, in a transfer, to the one it
        goes to: negative for what goes out. None while the amount is not one yet."""
        try:
            amount = self.amount_input.money()
            if self.is_transfer_mode:
                arrives = self.form.isRowVisible(self.amount_in_input)
                incoming = self.amount_in_input.money() if arrives else amount
                return (
                    balance_effect(amount, TransactionType.EXPENSE),
                    balance_effect(incoming, TransactionType.INCOME),
                )
            kind = _MODE_TYPES[self.mode_input.index()]
            if kind is TransactionType.EXPENSE:
                # In installments, the account ends up paying all of them.
                plan = self.installment_fields.plan_for(amount, self.date_input.day())
                amount = plan.total if plan else amount
        except ValidationError:
            return None, None
        return balance_effect(amount, kind), None

    def _still_to_come(self) -> bool:
        """Whether part of the movement happens after today: its day, or the last
        installment of a purchase."""
        in_installments = (
            self.mode_input.index() == EXPENSE_MODE and self.installment_fields.in_installments
        )
        return in_installments or self.date_input.day() > date.today()

    def _save_another(self) -> None:
        """Saves, and clears what changes from one movement to the next; the mode, the
        account and the day stay, as in a card statement or a day's receipts."""
        mode = self.mode_input.index()
        amount = self.amount_input.money() if self.amount_input.line_edit.text() else None
        if not self.submit():
            return
        hidden = self._services.settings.amounts_hidden()
        shown = unbroken(amount_text(amount, hidden)) if amount else ""
        self.added_label.setText(_(ADDED_LABELS[mode]).format(amount=shown))
        self.added_label.show()
        self._clear_for_another()
        self.remember_state()
        self.amount_input.line_edit.setFocus()

    def _clear_for_another(self) -> None:
        for field in (self.amount_input, self.amount_in_input):
            field.line_edit.clear()
        self.payee_input.set_text("")
        self.category_input.setCurrentIndex(-1)
        self._category_picked = False
        self._kept_category_id = None
        self.note_input.clear()
        self.tag_input.set_names([])
        self.refund_input.set_expense(None)
        self.installment_fields.set_count(1)
        self.installment_fields.amount_mode.set_index(TOTAL)
        self._update_mode()

    def _suggest_category(self, payee: Payee) -> None:
        if self._category_picked or self.is_transfer_mode:
            return
        kind = _MODE_TYPES[self.mode_input.index()]
        category_id = self._services.payees.suggested_category(saved_id(payee), kind)
        if category_id is not None:
            self.category_input.select(category_id)

    def _update_currencies(self) -> None:
        """Amount fields follow their account's currency; "Entra" only when they differ."""
        source = self.account_input.current_account()
        destination = self.to_account_input.current_account()
        if source:
            self.amount_input.set_currency(source.currency)
        if destination:
            self.amount_in_input.set_currency(destination.currency)
        needs_amount_in = self.is_transfer_mode and _currencies_differ(source, destination)
        self.form.setRowVisible(self.amount_in_input, needs_amount_in)
        self._update_rate_hint()

    def _update_rate_hint(self) -> None:
        """Shows the rate the transfer implies, once both amounts are filled in."""
        rate = self._implied_rate() if self.form.isRowVisible(self.amount_in_input) else None
        if rate is not None:
            text = rate_text(rate.base, rate.quote, rate.value)
            self.rate_hint.setText(_("Cotización implícita: {rate}").format(rate=text))
        self.form.setRowVisible(self.rate_hint, rate is not None)

    def _implied_rate(self) -> ImpliedRate | None:
        try:
            return implied_rate(self.amount_input.money(), self.amount_in_input.money())
        except ValidationError:
            return None

    # Saving

    def missing(self) -> dict[QWidget, str]:
        """What each mode needs: rows the mode hides are left out by ``required``."""
        fields = self.installment_fields
        return self.required(
            (self.account_input, _(CHOOSE_ACCOUNT)),
            (self.to_account_input, _("Elige la cuenta de destino.")),
            (fields.other_input if fields.is_other else fields.count_input, ask_count()),
            (self.amount_input, _(TYPE_AMOUNT)),
            (self.amount_in_input, _("Escribe el monto que entra.")),
            (self.category_input, _(CHOOSE_CATEGORY)),
        )

    def save(self) -> None:
        if self.is_transfer_mode:
            self._save_transfer()
        else:
            self._save_transaction()
        self._event_bus.transactions_changed.emit()

    def _save_transaction(self) -> None:
        category_id = self.category_input.current_id()
        assert category_id is not None  # ``missing`` asks for it first
        draft = TransactionDraft(
            account_id=saved_id(required_account(self.account_input)),
            type=_MODE_TYPES[self.mode_input.index()],
            amount=self.amount_input.money(),
            occurred_on=self.date_input.day(),
            category_id=category_id,
            note=self.note_input.text(),
            payee_name=self.payee_input.text(),
            refund_of_id=self.refund_input.expense_id(),
            tag_names=self.tag_input.names(),
        )
        creates_tags = self._services.tags.any_new(draft.tag_names)
        plan = (
            self.installment_fields.plan_for(draft.amount, draft.occurred_on)
            if draft.type is TransactionType.EXPENSE
            else None
        )
        transaction_id = self._transaction.id if self._transaction else None
        excess = self._services.refunds.excess(draft, transaction_id)
        if excess is not None:
            extra = RefundExtraDialog(self._services, draft, excess, transaction_id, self)
            if not extra.exec():
                # Not split: the refund goes over, and the form says by how much.
                self._services.transactions.validated(draft, transaction_id)
        else:
            self._services.installments.save(draft, plan, self._transaction)
        if not self._transaction:
            self._services.settings.set_last_account_id(draft.account_id)
        if creates_tags:
            self._event_bus.tags_changed.emit()

    def _save_transfer(self) -> None:
        source = required_account(self.account_input)
        destination = required_account(self.to_account_input)
        draft = TransferDraft(
            from_account_id=saved_id(source),
            to_account_id=saved_id(destination),
            amount_out=self.amount_input.money(),
            occurred_on=self.date_input.day(),
            amount_in=(
                self.amount_in_input.money() if _currencies_differ(source, destination) else None
            ),
            note=self.note_input.text(),
        )
        if self._transaction:
            self._services.transfers.update(transfer_id_of(self._transaction), draft)
        else:
            self._services.transfers.create(draft)
            self._services.settings.set_last_account_id(saved_id(source))


def _with_line_under(field: QWidget, line: QWidget) -> QWidget:
    """``field`` with ``line`` right under it, closer than the next row: what the line
    says is about that field."""
    row = QWidget()
    layout = QVBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(Space.XS)
    layout.addWidget(field)
    layout.addWidget(line)
    return row


def _currencies_differ(first: Account | None, second: Account | None) -> bool:
    return bool(first and second and first.currency is not second.currency)
