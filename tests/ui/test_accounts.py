from decimal import Decimal

import pytest
from dragging import send_drop
from factories import TODAY, ars, eur, expense_draft, in_view, usd
from menus import run_action
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from nodus.models.account import AccountType
from nodus.models.currency import Currency
from nodus.ui.dialogs import confirm as confirm_dialog
from nodus.ui.dialogs.account_dialog import AccountDialog
from nodus.ui.dialogs.value_adjustment_dialog import ValueAdjustmentDialog
from nodus.ui.navigation import PageId
from nodus.ui.pages import accounts_page
from nodus.ui.pages.accounts_page import AccountRow, AccountsPage
from nodus.ui.shell.sidebar import SidebarAccountRow


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager) -> AccountsPage:
    accounts_page = AccountsPage(services, event_bus, theme_manager)
    qtbot.addWidget(accounts_page)
    in_view(accounts_page, event_bus, theme_manager)
    accounts_page.refresh()
    return accounts_page


def texts(widget) -> list[str]:
    return [label.text() for label in widget.findChildren(QLabel)]


def rows(page) -> list[AccountRow]:
    """Current rows; rows of a replaced card linger hidden until Qt deletes them."""
    return [row for row in page.findChildren(AccountRow) if row.isVisibleTo(page)]


def test_an_account_out_of_the_net_worth_says_so(qtbot, services, event_bus, window):
    """In Cuentas, in its detail line; in the sidebar, its balance muted, and why."""
    services.accounts.create("Banda", AccountType.BANK, Currency.ARS, ars("50000"), excluded=True)
    event_bus.accounts_changed.emit()
    window.show_page(PageId.ACCOUNTS)
    page = window.page(PageId.ACCOUNTS)

    [row] = rows(page)
    sidebar_row = window.sidebar.findChild(SidebarAccountRow)

    assert "Cuenta bancaria · ARS · Fuera del patrimonio" in texts(row)
    assert sidebar_row.amount_label.property("muted")
    assert sidebar_row.toolTip().startswith("Fuera del patrimonio.")


class TestAccountDialog:
    def make(self, qtbot, services, event_bus, account=None) -> AccountDialog:
        dialog = AccountDialog(services, event_bus, account)
        qtbot.addWidget(dialog)
        return dialog

    def test_creates_account_and_announces_it(self, qtbot, services, event_bus):
        dialog = self.make(qtbot, services, event_bus)
        dialog.name_input.setText("Dólares")
        dialog.type_input.setCurrentIndex(dialog.type_input.findData(AccountType.SAVINGS))
        dialog.currency_input.setCurrentIndex(dialog.currency_input.findData(Currency.USD))
        dialog.balance_input.line_edit.setText("1.500,50")

        with qtbot.waitSignal(event_bus.accounts_changed):
            qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        [account] = services.accounts.list_accounts()
        assert (account.name, account.type, account.initial_balance) == (
            "Dólares", AccountType.SAVINGS, usd("1500.50"),
        )  # fmt: skip
        assert dialog.result() == AccountDialog.DialogCode.Accepted

    def test_an_account_can_be_left_out_of_the_net_worth(self, qtbot, services, event_bus):
        """«No sumar a mi patrimonio», for one shared with a band; editing shows it."""
        dialog = self.make(qtbot, services, event_bus)
        dialog.name_input.setText("Banda")
        dialog.excluded_input.setChecked(True)
        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        [band] = services.accounts.list_accounts()
        assert band.excluded
        assert self.make(qtbot, services, event_bus, band).excluded_input.isChecked()

    def test_validation_error_is_shown_and_dialog_stays_open(self, qtbot, services, event_bus):
        dialog = self.make(qtbot, services, event_bus)
        dialog.show()
        dialog.balance_input.line_edit.setText("100")

        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        assert dialog.isVisible()
        assert dialog.field_error(dialog.name_input) == "Escribe un nombre."
        assert not dialog.error_label.isVisibleTo(dialog)
        assert services.accounts.list_accounts() == []

    def test_invalid_amount_is_reported(self, qtbot, services, event_bus):
        dialog = self.make(qtbot, services, event_bus)
        dialog.name_input.setText("Caja")
        dialog.balance_input.line_edit.setText("mil")

        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        assert "no es un monto válido" in dialog.field_error(dialog.balance_input)

    def test_edit_loads_values_and_locks_currency(self, qtbot, services, event_bus, dollars):
        dialog = self.make(qtbot, services, event_bus, dollars)

        assert dialog.name_input.text() == "Ahorro"
        assert dialog.balance_input.line_edit.text() == "500,00"
        assert not dialog.currency_input.isEnabled()

        dialog.name_input.setText("Ahorro MEP")
        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        assert services.accounts.get(dollars.id).name == "Ahorro MEP"


class TestAccountsPage:
    def test_empty_state(self, page):
        assert "Todavía no hay cuentas" in texts(page)

    def test_lists_accounts_and_net_worth(self, services, page, pesos, dollars):
        services.exchange_rates.set_rate(TODAY, Decimal("1000"))

        page.refresh()

        assert [row.account.name for row in rows(page)] == ["Banco", "Ahorro"]  # as created
        card = page.net_worth_card
        assert card.total_label.text() == "$\xa0600.000,00"
        assert card.legends[Currency.ARS].amount.text() == "$\xa0100.000,00"
        assert card.legends[Currency.USD].amount.text() == "US$\xa0500,00"
        assert [card.legends[c].share.text() for c in (Currency.ARS, Currency.USD)] == [
            "17\xa0%",
            "83\xa0%",
        ]
        assert card.rate_label.text() == f"US$\xa01 = $\xa01.000,00 · {TODAY:%d/%m}"

        card.currency_input.set_index(1)

        assert card.total_label.text() == "US$\xa0600,00"
        assert services.settings.net_worth_currency() is Currency.USD

    def test_shows_missing_rate_instead_of_inventing_totals(self, page, pesos, dollars):
        page.refresh()

        card = page.net_worth_card
        assert card.missing_rate.isVisibleTo(page) and not card.total_label.isVisibleTo(page)
        assert card.subtotal_labels[Currency.ARS].text() == "$\xa0100.000,00"
        assert card.subtotal_labels[Currency.USD].text() == "US$\xa0500,00"
        assert card.rate_label.text() == "Sin cotización"

    def test_lists_a_euro_account_with_its_rate(self, services, page, pesos, dollars):
        services.accounts.create("Europa", AccountType.CASH, Currency.EUR, eur("100"))
        services.exchange_rates.set_rate(TODAY, Decimal("1000"))
        page.refresh()

        card = page.net_worth_card
        assert card.subtotal_labels[Currency.EUR].text() == "€\xa0100,00"  # no euro rate yet
        assert (
            card.rate_label.text()
            == f"US$\xa01 = $\xa01.000,00 · {TODAY:%d/%m}    €\xa0sin cotización"
        )

        services.exchange_rates.set_rate(TODAY, Decimal("1500"), Currency.EUR)
        page.refresh()

        assert card.total_label.text() == "$\xa0750.000,00"
        assert card.legends[Currency.EUR].amount.text() == "€\xa0100,00"
        assert not card.legends[Currency.CLP].isVisibleTo(page)

    def test_load_rate_leads_to_settings(self, qtbot, page, pesos, dollars):
        page.refresh()

        with qtbot.waitSignal(page.navigate_requested) as navigation:
            page.net_worth_card.load_rate_button.click()

        assert navigation.args == [PageId.SETTINGS]

    def test_archive_moves_account_to_archived_section(
        self, qtbot, services, event_bus, page, pesos, dollars
    ):
        page.refresh()
        row = next(r for r in rows(page) if r.account.id == dollars.id)

        run_action(row.row_actions(), "Archivar")

        assert services.accounts.get(dollars.id).is_archived
        assert page.archived.toggle.text() == "ARCHIVADAS (1)  ▾"
        archived_row = next(r for r in rows(page) if r.account.id == dollars.id)
        assert [a.text for a in archived_row.row_actions()] == [
            "Abrir",
            "Ver movimientos",
            "Editar",
            "Desarchivar",
            "Eliminar",
        ]

    def test_archived_accounts_fold_away_as_archived_goals_do(self, services, page, pesos, dollars):
        """The same title folds the archived items of every page, and each page
        remembers its own choice."""
        services.accounts.set_archived(dollars.id, True)
        page.refresh()

        page.archived.toggle.click()

        assert services.settings.archive_folded("accounts")
        assert not services.settings.archive_folded("goals")
        assert not any(row.account.id == dollars.id for row in rows(page))
        page.refresh()
        assert page.archived.folded

    def test_see_movements_filters_by_the_account(self, qtbot, services, page, pesos, dollars):
        services.transactions.create(expense_draft(services, pesos.id, ars("10")))
        page.refresh()
        by_name = {row.account.name: row for row in rows(page)}
        assert not by_name["Ahorro"].row_actions()[1].enabled  # no movements

        with qtbot.waitSignal(page.transactions_requested) as signal:
            run_action(by_name["Banco"].row_actions(), "Ver movimientos")

        assert signal.args[0].account_id == pesos.id

    def test_refreshes_when_accounts_change(self, services, event_bus, page):
        services.accounts.create("Efectivo", AccountType.CASH, Currency.ARS, ars("10"))

        event_bus.accounts_changed.emit()

        assert [row.account.name for row in rows(page)] == ["Efectivo"]

    def test_delete_after_confirmation_warns_about_movements(
        self, qtbot, monkeypatch, services, event_bus, page, pesos
    ):
        services.transactions.create(expense_draft(services, pesos.id, ars("10")))
        page.refresh()
        warnings = []
        monkeypatch.setattr(
            confirm_dialog, "confirm", lambda _parent, _title, text: warnings.append(text) or True
        )

        with qtbot.waitSignal(event_bus.accounts_changed):
            run_action(rows(page)[0].row_actions(), "Eliminar")

        assert warnings == [
            "Se va a eliminar la cuenta «Banco». Su única transacción también se elimina."
            " Para conservar el historial, archívala en su lugar."
        ]
        assert services.accounts.list_accounts(include_archived=True) == []

    def test_delete_is_cancelled_when_not_confirmed(
        self, qtbot, monkeypatch, services, page, pesos
    ):
        page.refresh()
        monkeypatch.setattr(confirm_dialog, "confirm", lambda *_args: False)

        run_action(rows(page)[0].row_actions(), "Eliminar")

        assert services.accounts.list_accounts() == [pesos]


class TestValueAdjustment:
    def make(self, qtbot, services, event_bus, account) -> ValueAdjustmentDialog:
        dialog = ValueAdjustmentDialog(services, event_bus, account)
        qtbot.addWidget(dialog)
        return dialog

    def test_only_savings_and_investments_offer_it(self, page, event_bus, pesos, investment):
        event_bus.accounts_changed.emit()

        offered = {
            row.account.name: "Actualizar valor" in [a.text for a in row.row_actions()]
            for row in rows(page)
        }

        assert offered == {"Banco": False, "MP Inversiones": True}

    def test_shows_the_difference_and_saves_it_as_gain(
        self, qtbot, services, event_bus, investment
    ):
        dialog = self.make(qtbot, services, event_bus, investment)
        assert dialog.value_input.money() == ars("1000000")

        dialog.value_input.line_edit.setText("1.012.300")

        assert dialog.difference_label.text() == "Ganancia: +$\xa012.300,00"
        with qtbot.waitSignal(event_bus.accounts_changed):
            dialog.save_button.click()
        assert services.accounts.balance(investment.id) == ars("1012300")

    def test_row_shows_the_gain(self, page, services, event_bus, investment):
        services.accounts.adjust_value(investment.id, ars("1012300"), TODAY)
        event_bus.accounts_changed.emit()

        assert "Inversión · ARS · Rendimiento +$\xa012.300,00" in texts(page)

    def test_undo_removes_the_last_adjustment(self, qtbot, services, event_bus, investment):
        services.accounts.adjust_value(investment.id, ars("1012300"), TODAY)
        dialog = self.make(qtbot, services, event_bus, investment)

        dialog.undo_button.click()

        assert services.accounts.balance(investment.id) == ars("1000000")


class TestOrder:
    def test_wallet_is_offered_and_shown(self, qtbot, services, event_bus, page):
        dialog = AccountDialog(services, event_bus)
        qtbot.addWidget(dialog)
        assert dialog.type_input.findText("Billetera virtual") == 1  # right after the bank
        services.accounts.create("Mercado Pago", AccountType.WALLET, Currency.ARS, ars("0"))

        page.refresh()

        assert "Billetera virtual · ARS" in texts(page)

    def test_a_single_account_has_nothing_to_reorder(self, page, pesos):
        page.refresh()

        assert page.account_list is None

    def test_dropping_an_account_saves_the_order_everywhere(
        self, qtbot, services, event_bus, window, pesos, dollars
    ):
        services.accounts.create("Efectivo", AccountType.CASH, Currency.ARS, ars("0"))
        event_bus.accounts_changed.emit()
        window.show_page(PageId.ACCOUNTS)  # dragged where the user sees it
        page = window.page(PageId.ACCOUNTS)
        assert [row.account.name for row in rows(page)] == ["Banco", "Ahorro", "Efectivo"]

        with qtbot.waitSignal(event_bus.accounts_changed):
            page.account_list.move_row(2, 0)  # «Efectivo» to the top

        new_order = ["Efectivo", "Banco", "Ahorro"]
        # Rows added to a page in view show on the next pass of the event loop.
        qtbot.waitUntil(lambda: [row.account.name for row in rows(page)] == new_order)
        # Qt lays out the rebuilt sidebar on the next pass of the event loop.
        qtbot.waitUntil(lambda: sidebar_accounts(window, services) == new_order)
        account_filter = window.page(PageId.TRANSACTIONS).account_filter
        assert [account_filter.itemText(i) for i in range(1, 4)] == new_order


def sidebar_accounts(window, services) -> list[str]:
    """Names of the accounts in the sidebar, top to bottom."""
    names = {account.name for account in services.accounts.list_accounts()}
    labels = [
        label
        for label in window.sidebar.findChildren(QLabel)
        if label.isVisibleTo(window) and label.text() in names
    ]
    labels.sort(key=lambda label: label.mapTo(window, label.rect().topLeft()).y())
    return [label.text() for label in labels]


class TestGroups:
    """Groups in the account form and one card per group in Cuentas."""

    def dialog(self, qtbot, services, event_bus, account=None) -> AccountDialog:
        dialog = AccountDialog(services, event_bus, account)
        qtbot.addWidget(dialog)
        dialog.show()
        return dialog

    def choose(self, picker, text):
        picker.input.setCurrentIndex(picker.input.findText(text))

    def card_titles(self, page) -> list[str]:
        return [
            label.text()
            for label in page.findChildren(QLabel)
            if label.objectName() == "CardTitle" and label.isVisibleTo(page)
        ]

    def subtotals(self, page) -> list[str]:
        return [
            label.text()
            for label in page.findChildren(QLabel)
            if label.objectName() == "GroupTotal" and label.isVisibleTo(page)
        ]

    def test_the_form_puts_a_new_account_in_a_group(self, qtbot, services, event_bus):
        bancos = services.account_groups.create("Bancos")
        dialog = self.dialog(qtbot, services, event_bus)
        assert dialog.group_picker.input.currentText() == "Sin grupo"
        assert not dialog.group_picker.name_input.isVisibleTo(dialog)
        dialog.name_input.setText("Galicia")
        self.choose(dialog.group_picker, "Bancos")

        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        [account] = services.accounts.list_accounts()
        assert account.group_id == bancos.id

    def test_a_new_group_is_made_from_the_form(self, qtbot, services, event_bus, pesos):
        dialog = self.dialog(qtbot, services, event_bus, pesos)
        self.choose(dialog.group_picker, "Nuevo grupo…")
        assert dialog.group_picker.name_input.isVisibleTo(dialog)

        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)
        assert dialog.field_error(dialog.group_picker.name_input) == "Escribe un nombre."

        dialog.group_picker.name_input.setText("Bancos")
        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        [group] = services.account_groups.list_groups()
        assert group.name == "Bancos"
        assert services.accounts.get(pesos.id).group_id == group.id

    def test_a_repeated_group_name_is_shown_under_it(self, qtbot, services, event_bus, pesos):
        services.account_groups.create("Bancos")
        dialog = self.dialog(qtbot, services, event_bus, pesos)
        self.choose(dialog.group_picker, "Nuevo grupo…")
        dialog.group_picker.name_input.setText("bancos")

        qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        assert dialog.isVisible()
        assert dialog.field_error(dialog.group_picker.name_input) == "Ya existe el grupo «Bancos»."

    def test_without_groups_the_page_stays_as_it_was(self, page, pesos, dollars):
        page.refresh()

        assert self.card_titles(page)[-1] == "CUENTAS ACTIVAS"
        assert self.subtotals(page) == []

    def test_a_card_per_group_with_its_subtotal(self, services, page, pesos, dollars):
        bancos = services.account_groups.create("Bancos")
        services.account_groups.create("Inversiones")
        services.account_groups.move_account(pesos.id, bancos.id)

        page.refresh()

        assert self.card_titles(page)[-3:] == ["BANCOS", "INVERSIONES", "SIN GRUPO"]
        assert self.subtotals(page) == ["$\xa0100.000,00", "$\xa00,00", "US$\xa0500,00"]
        assert "Sin cuentas. Arrastra una aquí o usa «Mover a grupo…»." in texts(page)

    def test_a_mixed_group_is_approximate_and_hides_with_the_amounts(
        self, services, page, pesos, dollars
    ):
        services.exchange_rates.set_rate(TODAY, Decimal("1000"))
        todo = services.account_groups.create("Todo")
        for account in (pesos, dollars):
            services.account_groups.move_account(account.id, todo.id)

        page.refresh()
        assert self.subtotals(page) == ["≈ $\xa0600.000,00"]

        services.settings.set_amounts_hidden(True)
        page.refresh()
        assert self.subtotals(page) == ["≈ $\xa0••••"]

    def test_move_to_group_from_the_row(self, qtbot, monkeypatch, services, event_bus, page, pesos):
        bancos = services.account_groups.create("Bancos")
        page.refresh()
        opened = []
        monkeypatch.setattr(
            accounts_page.MoveToGroupDialog, "exec", lambda dialog: opened.append(dialog)
        )

        run_action(rows(page)[0].row_actions(), "Mover a grupo…")
        [dialog] = opened
        self.choose(dialog.group_picker, "Bancos")
        with qtbot.waitSignal(event_bus.accounts_changed):
            dialog.save_button.click()

        assert services.accounts.get(pesos.id).group_id == bancos.id
        assert self.card_titles(page)[-1] == "BANCOS"

    def test_groups_move_up_and_down(self, qtbot, services, event_bus, page, pesos):
        services.account_groups.create("A")
        b = services.account_groups.create("B")
        page.refresh()
        assert [a.enabled for a in page.group_actions(b) if a.text in ("Subir", "Bajar")] == [
            True,
            False,
        ]

        with qtbot.waitSignal(event_bus.accounts_changed):
            run_action(page.group_actions(b), "Subir")

        assert [g.name for g in services.account_groups.list_groups()] == ["B", "A"]

    def test_deleting_a_group_keeps_its_accounts(
        self, qtbot, monkeypatch, services, event_bus, page, pesos, dollars
    ):
        bancos = services.account_groups.create("Bancos")
        services.account_groups.move_account(pesos.id, bancos.id)
        page.refresh()
        warnings = []
        monkeypatch.setattr(
            confirm_dialog, "confirm", lambda _parent, _title, text: warnings.append(text) or True
        )

        with qtbot.waitSignal(event_bus.accounts_changed):
            run_action(page.group_actions(bancos), "Eliminar grupo")

        assert warnings == [
            "Se va a eliminar el grupo «Bancos». Su cuenta queda sin grupo; no se elimina"
            " ninguna cuenta ni movimiento."
        ]
        assert services.account_groups.list_groups() == []
        assert len(services.accounts.list_accounts()) == 2
        assert self.card_titles(page)[-1] == "CUENTAS ACTIVAS"

    def test_an_account_dragged_to_another_group_moves_there(
        self, qtbot, monkeypatch, services, event_bus, page, pesos, dollars
    ):
        bancos = services.account_groups.create("Bancos")
        vacio = services.account_groups.create("Vacío")
        services.account_groups.move_account(pesos.id, bancos.id)
        page.refresh()
        toasts = []
        monkeypatch.setattr("nodus.ui.undo.toast_host", lambda _widget: page)
        monkeypatch.setattr("nodus.ui.undo.show_toast", lambda *args: toasts.append(args))
        loose = page.account_lists[None]
        target = page.account_lists[vacio.id]
        assert not target.placeholder.isHidden()

        with qtbot.waitSignal(event_bus.accounts_changed):
            assert send_drop(target, loose.mime_data(0), 10)

        assert services.accounts.get(dollars.id).group_id == vacio.id
        assert self.card_titles(page)[-2:] == ["BANCOS", "VACÍO"]
        [(_host, text, action, undo)] = toasts
        assert (text, action) == ("Ahorro ahora está en Vacío.", "Deshacer")

        with qtbot.waitSignal(event_bus.accounts_changed):
            undo()
        assert services.accounts.get(dollars.id).group_id is None

    def test_a_lone_account_in_a_group_can_be_dragged(self, services, page, pesos, dollars):
        bancos = services.account_groups.create("Bancos")
        services.account_groups.move_account(pesos.id, bancos.id)

        page.refresh()

        assert page.account_lists[bancos.id].keys() == [pesos.id]
        assert page.account_lists[None].family == page.account_lists[bancos.id].family

    def test_accounts_are_reordered_within_their_group(
        self, qtbot, services, event_bus, page, pesos, dollars
    ):
        bancos = services.account_groups.create("Bancos")
        efectivo = services.accounts.create("Efectivo", AccountType.CASH, Currency.ARS, ars("0"))
        for account in (pesos, efectivo):
            services.account_groups.move_account(account.id, bancos.id)
        page.refresh()

        with qtbot.waitSignal(event_bus.accounts_changed):
            page.account_lists[bancos.id].move_row(1, 0)

        sections = services.account_groups.sections(services.accounts.list_accounts())
        assert [[a.name for a in s.accounts] for s in sections] == [
            ["Efectivo", "Banco"],
            ["Ahorro"],
        ]

    def test_archived_accounts_cannot_be_moved(self, services, page, pesos):
        services.accounts.set_archived(pesos.id, True)
        page.refresh()

        assert "Mover a grupo…" not in [a.text for a in rows(page)[0].row_actions()]
