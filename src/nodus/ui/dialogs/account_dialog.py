"""Dialog to create or edit an account."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QLineEdit, QWidget

from nodus.i18n import _
from nodus.models.account import Account, AccountType
from nodus.models.currency import HOME_CURRENCY, Currency
from nodus.models.identity import saved_id
from nodus.services.container import Services
from nodus.services.errors import Field
from nodus.ui.dialogs.account_group_dialogs import GroupPicker
from nodus.ui.dialogs.form_dialog import SAVE_CHANGES, TYPE_NAME, FormDialog
from nodus.ui.event_bus import EventBus
from nodus.ui.text.labels import ACCOUNT_TYPE_LABELS, currency_label
from nodus.ui.widgets.inputs.amount_input import AmountInput
from nodus.ui.widgets.inputs.combo_box import ComboBox
from nodus.ui.widgets.style import hint_label


class AccountDialog(FormDialog):
    """Creates an account, or edits ``account`` when given.

    The currency can only be chosen when creating: the service forbids changing it later,
    so the field is locked while editing.
    """

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        account: Account | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            _("Editar cuenta") if account else _("Nueva cuenta"),
            parent,
            _(SAVE_CHANGES) if account else _("Agregar cuenta"),
        )
        self._services = services
        self._event_bus = event_bus
        self._account = account

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText(_("Ej.: Banco, Efectivo, Dólares"))
        self.type_input = ComboBox()
        for account_type, label in ACCOUNT_TYPE_LABELS.items():
            self.type_input.addItem(_(label), account_type)
        self.currency_input = ComboBox()
        for currency in Currency:
            self.currency_input.addItem(currency_label(currency), currency)
        self.balance_input = AmountInput(HOME_CURRENCY)
        self.currency_input.currentIndexChanged.connect(
            lambda: self.balance_input.set_currency(self.currency_input.currentData())
        )

        self.form.addRow(_("Nombre"), self.name_input)
        self.form.addRow(_("Tipo"), self.type_input)
        self.form.addRow(_("Moneda"), self.currency_input)
        self.form.addRow(_("Saldo inicial"), self.balance_input)
        self.bind_field(self.name_input, Field.NAME)
        self.bind_field(self.balance_input, Field.INITIAL_BALANCE)
        self.group_picker = GroupPicker(self, services, account.group_id if account else None)
        self.excluded_input = QCheckBox(_("No sumar a mi patrimonio"))
        self.form.addRow("", self.excluded_input)
        self.form.addRow(
            "",
            hint_label(
                _(
                    "Para una cuenta que manejas pero no es tuya, como una compartida o la de "
                    "otra persona: no suma a tu patrimonio, tus totales ni tus análisis."
                )
            ),
        )

        if account:
            self._load(account)

    def _load(self, account: Account) -> None:
        self.name_input.setText(account.name)
        self.type_input.setCurrentIndex(self.type_input.findData(account.type))
        self.currency_input.setCurrentIndex(self.currency_input.findData(account.currency))
        self.currency_input.setEnabled(False)
        self.balance_input.set_money(account.initial_balance)
        self.excluded_input.setChecked(account.excluded)

    def missing(self) -> dict[QWidget, str]:
        return self.required((self.name_input, _(TYPE_NAME)), self.group_picker.required())

    def save(self) -> None:
        name = self.name_input.text()
        account_type: AccountType = self.type_input.currentData()
        initial_balance = self.balance_input.money()
        group_id = self.group_picker.group_id()
        excluded = self.excluded_input.isChecked()
        if self._account:
            account_id = saved_id(self._account)
            self._services.accounts.update(
                account_id, name, account_type, initial_balance, excluded
            )
        else:
            created = self._services.accounts.create(
                name, account_type, self.currency_input.currentData(), initial_balance, excluded
            )
            account_id = saved_id(created)
        self._services.account_groups.move_account(account_id, group_id)
        self._event_bus.accounts_changed.emit()
