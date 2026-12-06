"""Dialogs to set up a recurring charge and to pay it."""

from __future__ import annotations

from datetime import date

from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit, QWidget

from nodus.i18n import _
from nodus.models.currency import HOME_CURRENCY, Currency
from nodus.models.exchange_rate import implied_rate
from nodus.models.identity import saved_id
from nodus.models.money import Money
from nodus.models.period import format_date
from nodus.models.recurring_charge import Frequency, RecurringCharge
from nodus.models.transaction import TransactionType
from nodus.services.container import Services
from nodus.services.errors import Field
from nodus.services.transactions.recurring_charge_service import RecurringChargeDraft
from nodus.ui.dialogs.account_fields import required_account, selectable_accounts
from nodus.ui.dialogs.form_dialog import (
    ACCOUNT_PLACEHOLDER,
    CATEGORY_PLACEHOLDER,
    CHOOSE_ACCOUNT,
    CHOOSE_CATEGORY,
    SAVE_CHANGES,
    TYPE_AMOUNT,
    TYPE_NAME,
    FormDialog,
)
from nodus.ui.event_bus import EventBus
from nodus.ui.text.labels import FREQUENCY_LABELS
from nodus.ui.undo import offer_undo
from nodus.ui.widgets.inputs.amount_input import AmountInput
from nodus.ui.widgets.inputs.combo_box import ComboBox
from nodus.ui.widgets.inputs.date_input import DateInput
from nodus.ui.widgets.inputs.selectors import AccountComboBox, CategoryComboBox
from nodus.ui.widgets.style import hint_label


def account_input_for(
    services: Services, amount_input: AmountInput, used_ids: list[int]
) -> AccountComboBox:
    """An account picker whose currency the amount field follows; empty until chosen
    when there is no account to offer."""
    combo = AccountComboBox()
    combo.set_placeholder(_(ACCOUNT_PLACEHOLDER))
    combo.set_accounts(selectable_accounts(services, used_ids))

    def follow() -> None:
        account = combo.current_account()
        if account:
            amount_input.set_currency(account.currency)

    combo.currentIndexChanged.connect(follow)
    follow()
    return combo


class RecurringChargeDialog(FormDialog):
    """Sets up a new recurring charge, or edits ``charge`` when given."""

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        charge: RecurringCharge | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            _("Editar cargo") if charge else _("Nuevo cargo recurrente"),
            parent,
            _(SAVE_CHANGES) if charge else _("Agregar cargo"),
        )
        self._services = services
        self._event_bus = event_bus
        self._charge = charge

        self._create_fields(services, charge)

        self.form.addRow(_("Nombre"), self.name_input)
        self.form.addRow(_("Monto"), self.amount_input)
        self.form.addRow("", self.dollars_input)
        self.form.addRow(_("Cuenta"), self.account_input)
        self.form.addRow(_("Categoría"), self.category_input)
        self.form.addRow(_("Frecuencia"), self.frequency_input)
        self.form.addRow(_("Próximo cobro"), self.due_input)
        self.form.addRow(_("Nota"), self.note_input)
        self.bind_field(self.name_input, Field.NAME)
        self.bind_field(self.amount_input, Field.AMOUNT)
        self.bind_field(self.account_input, Field.ACCOUNT_ID)
        self.bind_field(self.category_input, Field.CATEGORY_ID)

        self.account_input.currentIndexChanged.connect(self._follow_currency)
        self.dollars_input.toggled.connect(self._follow_currency)
        if charge:
            self._load(charge)
        else:
            self.account_input.offer(services.settings.last_account_id())
        self._follow_currency()

    def _create_fields(self, services: Services, charge: RecurringCharge | None) -> None:
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText(_("Por ejemplo, Netflix o Alquiler"))
        self.amount_input = AmountInput(HOME_CURRENCY)
        self.account_input = account_input_for(
            services, self.amount_input, [charge.account_id] if charge else []
        )
        self.category_input = CategoryComboBox()
        self.category_input.set_placeholder(_(CATEGORY_PLACEHOLDER))
        self.category_input.set_categories(
            [(None, services.categories.category_tree(TransactionType.EXPENSE))]
        )
        self.frequency_input = ComboBox()
        for frequency, label in FREQUENCY_LABELS.items():
            self.frequency_input.addItem(_(label), frequency)
        self.frequency_input.setCurrentIndex(self.frequency_input.findData(Frequency.MONTHLY))
        self.due_input = DateInput()
        self.note_input = QLineEdit()
        self.note_input.setPlaceholderText(_("Opcional"))
        self.dollars_input = QCheckBox(_("Se cobra en dólares"))
        self.dollars_input.setToolTip(
            _(
                "Para una suscripción en dólares que se paga con pesos: al pagarla, anotas"
                " los pesos que salieron"
            )
        )

    def _follow_currency(self) -> None:
        """Only a peso account offers dollars; the amount is in the currency chosen."""
        account = self.account_input.current_account()
        in_pesos = account is not None and account.currency is HOME_CURRENCY
        self.form.setRowVisible(self.dollars_input, in_pesos)
        if in_pesos:
            dollars = self.dollars_input.isChecked()
            self.amount_input.set_currency(Currency.USD if dollars else HOME_CURRENCY)
        elif account is not None:
            self.amount_input.set_currency(account.currency)

    def _load(self, charge: RecurringCharge) -> None:
        self.name_input.setText(charge.name)
        self.account_input.select(charge.account_id)
        account = self.account_input.current_account()
        self.dollars_input.setChecked(
            account is not None and charge.amount.currency is not account.currency
        )
        self.amount_input.set_money(charge.amount)
        self.category_input.select(charge.category_id)
        self.frequency_input.setCurrentIndex(self.frequency_input.findData(charge.frequency))
        self.due_input.set_day(charge.next_due_on)
        self.note_input.setText(charge.note)

    def missing(self) -> dict[QWidget, str]:
        return self.required(
            (self.name_input, _(TYPE_NAME)),
            (self.amount_input, _(TYPE_AMOUNT)),
            (self.account_input, _(CHOOSE_ACCOUNT)),
            (self.category_input, _(CHOOSE_CATEGORY)),
        )

    def save(self) -> None:
        category_id = self.category_input.current_id()
        assert category_id is not None  # ``missing`` asks for it first
        draft = RecurringChargeDraft(
            name=self.name_input.text(),
            amount=self.amount_input.money(),
            account_id=saved_id(required_account(self.account_input)),
            category_id=category_id,
            frequency=self.frequency_input.currentData(),
            next_due_on=self.due_input.day(),
            note=self.note_input.text(),
        )
        if self._charge:
            self._services.recurring.update(saved_id(self._charge), draft)
        else:
            self._services.recurring.create(draft)
        self._event_bus.recurring_changed.emit()


class PayChargeDialog(FormDialog):
    """Records the payment of ``charge``, filled in with what is expected: its amount,
    today's date and its account. The amount can be corrected, as for a bill that came
    in higher than usual.

    A dollar charge paid from a peso account asks for the pesos that came out, filled in
    with the estimate: the rate of the last payment, or the saved one the first time.
    """

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        charge: RecurringCharge,
        today: date | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(_("Pagar {name}").format(name=charge.name), parent, _("Registrar pago"))
        self._services = services
        self._event_bus = event_bus
        self._charge = charge

        self._today = today or date.today()
        self.amount_input = AmountInput(charge.amount.currency)
        self.account_input = account_input_for(services, self.amount_input, [charge.account_id])
        self.account_input.select(charge.account_id)
        self.charge_label = QLabel(charge.amount.format())
        self.rate_hint = hint_label()
        self.date_input = DateInput()
        self.date_input.set_day(self._today)
        self.next_hint = hint_label(
            _("Se registra como gasto y el próximo cobro pasa al {date}.").format(
                date=format_date(charge.following_due())
            )
        )

        self.form.addRow(_("Cargo"), self.charge_label)
        self.form.addRow(_("Monto"), self.amount_input)
        self.form.addRow("", self.rate_hint)
        self.form.addRow(_("Cuenta"), self.account_input)
        self.form.addRow(_("Fecha"), self.date_input)
        self.form.addRow("", self.next_hint)
        self.bind_field(self.amount_input, Field.AMOUNT)
        self.bind_field(self.account_input, Field.ACCOUNT_ID)

        self.account_input.currentIndexChanged.connect(self._fill_amount)
        self._fill_amount()

    def _fill_amount(self) -> None:
        """The charge's amount, or for a payment in another currency the estimate, with
        where it comes from."""
        account = self.account_input.current_account()
        charge = self._charge
        other_currency = account is not None and account.currency is not charge.amount.currency
        self.form.setRowVisible(self.charge_label, other_currency)
        self.form.setRowVisible(self.rate_hint, other_currency)
        self.set_label(self.amount_input, _("Pesos que salieron") if other_currency else _("Monto"))
        if not other_currency:
            self.amount_input.set_money(charge.amount)
            return
        estimate = self._services.recurring.estimated_payment(charge, self._today)
        if estimate is None:
            self.amount_input.line_edit.clear()
            self.rate_hint.setText(_("Sin cotización guardada: escribe los pesos que salieron."))
            return
        self.amount_input.set_money(estimate)
        implied = implied_rate(charge.amount, estimate)
        if implied is None:
            self.rate_hint.clear()
            return
        rate = Money.from_decimal(implied.value, implied.quote)
        text = (
            _("A {rate} por dólar, como el último pago.")
            if charge.last_paid_rate is not None
            else _("A {rate} por dólar, la cotización guardada; corrígelo con lo que te cobraron.")
        )
        self.rate_hint.setText(text.format(rate=rate.format()))

    def missing(self) -> dict[QWidget, str]:
        return self.required(
            (self.amount_input, _(TYPE_AMOUNT)), (self.account_input, _(CHOOSE_ACCOUNT))
        )

    def save(self) -> None:
        self._services.recurring.pay(
            saved_id(self._charge),
            self.amount_input.money(),
            self.date_input.day(),
            saved_id(required_account(self.account_input)),
        )
        self._event_bus.transactions_changed.emit()
        self._event_bus.recurring_changed.emit()
        bus = self._event_bus
        offer_undo(self, self._services, bus.transactions_changed, bus.recurring_changed)
