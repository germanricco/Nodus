from datetime import date, timedelta

import pytest
from boxes import saying_yes
from factories import (
    ars,
    category_id,
    expense_draft,
    in_view,
    income_draft,
    transaction_dialog,
    usd,
    visible_rows,
)
from menus import run_action, texts
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocumentFragment

from nodus.models.account import AccountType
from nodus.models.currency import Currency
from nodus.models.period import Month, Period
from nodus.models.transaction import TransactionType
from nodus.models.transaction_filter import TransactionFilter
from nodus.services.transactions.transfer_service import TransferDraft
from nodus.ui.dialogs import confirm as confirm_dialog
from nodus.ui.dialogs import export
from nodus.ui.dialogs.bulk_edit_dialog import BulkEditDialog
from nodus.ui.dialogs.transaction_dialog import (
    EXPENSE_MODE,
    INCOME_MODE,
    TRANSFER_MODE,
    TransactionDialog,
)
from nodus.ui.navigation import PageId, RecordLink
from nodus.ui.pages.accounts_page import AccountRow
from nodus.ui.pages.base import transaction_list_view
from nodus.ui.pages.transactions_page import TransactionsPage
from nodus.ui.shell import main_window as main_window_module
from nodus.ui.theme.design import Layout
from nodus.ui.theme.theme import LIGHT
from nodus.ui.widgets.initial_badge import initial_of
from nodus.ui.widgets.inputs.selectors import HEADING_ROLE, MANAGE_ROLE
from nodus.ui.widgets.tables.transaction_table import (
    AMOUNT,
    BADGE,
    CATEGORY,
    DATE,
    LINE_ROLE,
    MARKER_ROLE,
    MOVEMENT,
    SECOND_LINE_ROLE,
    TRANSFER_MARK,
    Line,
)

EXPENSE = TransactionType.EXPENSE
NOVEMBER = Month(2026, 11)


def save(qtbot, dialog) -> None:
    qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)


def all_transactions(services):
    return services.transactions.list_transactions(TransactionFilter())


def buy_dollars(services, pesos, dollars):
    return services.transfers.create(
        TransferDraft(pesos.id, dollars.id, ars("121550"), date(2026, 11, 4), amount_in=usd("100"))
    )


class TestTransactionDialog:
    def test_new_dialog_offers_the_last_account_used(
        self, qtbot, services, event_bus, pesos, dollars
    ):
        first = transaction_dialog(qtbot, services, event_bus)
        assert first.account_input.current_id() is None  # two accounts, none used yet
        first.account_input.select(dollars.id)
        first.amount_input.line_edit.setText("100")
        first.category_input.select(category_id(services, "Ocio", EXPENSE))
        save(qtbot, first)

        assert (
            transaction_dialog(qtbot, services, event_bus).account_input.current_id() == dollars.id
        )

    def test_archived_last_account_is_not_offered(self, qtbot, services, event_bus, pesos, dollars):
        services.settings.set_last_account_id(pesos.id)
        services.accounts.set_archived(pesos.id, True)

        assert (
            transaction_dialog(qtbot, services, event_bus).account_input.current_id() == dollars.id
        )

    def test_records_expense_in_chosen_category(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus)
        dialog.amount_input.line_edit.setText("1.500,50")
        dialog.category_input.select(category_id(services, "Ocio", EXPENSE))
        dialog.note_input.setText("Cine")

        with qtbot.waitSignal(event_bus.transactions_changed):
            save(qtbot, dialog)

        [saved] = all_transactions(services)
        assert saved.type is EXPENSE
        assert saved.amount == ars("1500.50")
        assert saved.category_id == category_id(services, "Ocio", EXPENSE)
        assert saved.note == "Cine"
        assert saved.occurred_on == date.today()

    def test_dialog_shrinks_and_grows_with_its_fields(
        self, qtbot, services, event_bus, pesos, dollars
    ):
        dialog = transaction_dialog(qtbot, services, event_bus)
        dialog.show()
        qtbot.waitExposed(dialog)
        expense_height = dialog.height()

        # The layout applies a new size on the next pass of the event loop.
        dialog.mode_input.set_index(TRANSFER_MODE)
        qtbot.waitUntil(lambda: dialog.height() < expense_height)  # no payee, category, tags
        transfer_width = dialog.width()
        dialog.mode_input.set_index(EXPENSE_MODE)
        qtbot.waitUntil(lambda: dialog.height() == expense_height)

        # Only the height follows the fields: the width is the widest look's, always.
        assert dialog.width() == transfer_width

    def test_fields_stay_in_place_across_modes(self, qtbot, services, event_bus, pesos, dollars):
        dialog = transaction_dialog(qtbot, services, event_bus)
        dialog.show()
        qtbot.waitExposed(dialog)
        positions = set()

        for mode in (EXPENSE_MODE, INCOME_MODE, TRANSFER_MODE):
            dialog.mode_input.set_index(mode)
            layout = dialog.layout()
            assert layout is not None
            layout.activate()
            positions.add(dialog.amount_input.geometry().x())

        assert len(positions) == 1

    def test_category_choices_follow_mode(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus)

        dialog.mode_input.set_index(INCOME_MODE)

        names = [
            dialog.category_input.itemText(i).strip() for i in range(dialog.category_input.count())
        ]
        assert names == ["Reembolsos", "Sueldo", "Trabajo freelance", "Otros"]

    def test_transfer_between_currencies_shows_implied_rate(
        self, qtbot, services, event_bus, pesos, dollars
    ):
        dialog = transaction_dialog(qtbot, services, event_bus)
        dialog.mode_input.set_index(TRANSFER_MODE)
        dialog.account_input.select(pesos.id)
        dialog.to_account_input.select(dollars.id)
        dialog.amount_input.line_edit.setText("121.550")
        assert not dialog.rate_hint.isVisibleTo(dialog)
        dialog.amount_in_input.line_edit.setText("100")

        assert dialog.amount_in_input.isVisibleTo(dialog)
        assert dialog.rate_hint.isVisibleTo(dialog)
        assert not dialog.category_input.isVisibleTo(dialog)
        assert dialog.rate_hint.text() == "Cotización implícita: US$\xa01 = $\xa01.215,50"

        save(qtbot, dialog)

        [outgoing] = services.transactions.list_transactions(TransactionFilter(account_id=pesos.id))
        transfer = services.transfers.get(outgoing.transfer_id)
        assert transfer.incoming.amount == usd("100")

    def test_new_transfer_waits_for_its_destination(
        self, qtbot, services, event_bus, pesos, dollars
    ):
        """A wrong destination moves money to the wrong account: it is always chosen."""
        services.settings.set_last_account_id(pesos.id)
        dialog = transaction_dialog(qtbot, services, event_bus)

        dialog.mode_input.set_index(TRANSFER_MODE)

        assert dialog.account_input.current_id() == pesos.id
        assert dialog.to_account_input.current_id() is None

    def test_same_currency_transfer_hides_incoming_amount(self, qtbot, services, event_bus, pesos):
        services.accounts.create("Efectivo", pesos.type, pesos.currency, ars("0"))
        dialog = transaction_dialog(qtbot, services, event_bus)

        dialog.mode_input.set_index(TRANSFER_MODE)

        assert not dialog.amount_in_input.isVisibleTo(dialog)

    def test_editing_transfer_locks_mode_and_updates_both_legs(
        self, qtbot, services, event_bus, pesos, dollars
    ):
        transfer = buy_dollars(services, pesos, dollars)
        dialog = transaction_dialog(qtbot, services, event_bus, transfer.incoming)

        assert dialog.mode_input.index() == TRANSFER_MODE
        assert not dialog.mode_input.buttons[EXPENSE_MODE].isEnabled()
        assert dialog.account_input.current_id() == pesos.id
        assert dialog.amount_in_input.money() == usd("100")

        dialog.amount_in_input.line_edit.setText("101")
        save(qtbot, dialog)

        assert services.transfers.get(transfer.id).incoming.amount == usd("101")
        assert len(all_transactions(services)) == 2

    def test_editing_expense_keeps_category_and_can_become_income(
        self, qtbot, services, event_bus, pesos
    ):
        expense = services.transactions.create(expense_draft(services, pesos.id, ars("10")))
        dialog = transaction_dialog(qtbot, services, event_bus, expense)

        assert dialog.category_input.current_id() == expense.category_id
        assert not dialog.mode_input.buttons[TRANSFER_MODE].isEnabled()

        dialog.mode_input.set_index(INCOME_MODE)
        assert dialog.category_input.current_id() is None  # an expense category no longer fits
        dialog.category_input.select(category_id(services, "Sueldo", TransactionType.INCOME))
        save(qtbot, dialog)

        assert services.transactions.get(expense.id).type is TransactionType.INCOME

    def test_invalid_amount_keeps_dialog_open_with_error(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus)
        dialog.amount_input.line_edit.setText("0")
        dialog.category_input.select(category_id(services, "Ocio", EXPENSE))

        save(qtbot, dialog)

        assert dialog.field_error(dialog.amount_input) == "El monto debe ser mayor que cero."
        assert not dialog.error_label.isVisibleTo(dialog)
        assert all_transactions(services) == []


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager) -> TransactionsPage:
    transactions = TransactionsPage(services, event_bus, theme_manager)
    in_view(transactions, event_bus)
    qtbot.addWidget(transactions)
    transactions.period_selector.set_period(Period.of_months(NOVEMBER))
    transactions.refresh()
    return transactions


def column(page, index: int) -> list[str]:
    model = page.model
    return [model.data(model.index(row, index)) for row in range(model.rowCount())]


def populate(services, pesos, dollars) -> None:
    services.transactions.create(
        expense_draft(services, pesos.id, ars("2500"), occurred_on=date(2026, 11, 2), note="Pizza")
    )
    services.transactions.create(
        income_draft(services, pesos.id, ars("900000"), occurred_on=date(2026, 11, 1))
    )
    services.transactions.create(
        expense_draft(services, pesos.id, ars("99"), occurred_on=date(2026, 10, 31), note="Viejo")
    )
    buy_dollars(services, pesos, dollars)


class TestTransactionsPage:
    def test_lists_month_newest_first_with_transfer_as_one_row(
        self, services, page, pesos, dollars
    ):
        populate(services, pesos, dollars)

        page.refresh()

        assert column(page, AMOUNT) == ["$\xa0121.550,00", "-$\xa02.500,00", "+$\xa0900.000,00"]
        assert page.model.index(0, AMOUNT).data(SECOND_LINE_ROLE) == "→ US$\xa0100,00"
        assert column(page, CATEGORY)[0] == "Transferencia"
        assert page.model.item(0).account_text == "Banco → Ahorro"

    def test_filters_by_type_text_and_month(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()

        page.type_filter.setCurrentText("Gastos")
        assert column(page, AMOUNT) == ["-$\xa02.500,00"]

        page.type_filter.setCurrentText("Tipo")
        page.search_input.setText("viejo")
        assert column(page, AMOUNT) == []
        assert page.empty_state.isVisibleTo(page)

        page.period_selector.set_period(Period.of_months(NOVEMBER.previous()))
        assert column(page, AMOUNT) == ["-$\xa099,00"]

    def test_clear_filters_keeps_month_and_shows_everything(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()
        assert not page.clear_filters_button.isEnabled()
        page.account_filter.select(dollars.id)
        page.type_filter.setCurrentText("Transferencias")
        page.search_input.setText("nada")
        assert page.clear_filters_button.isEnabled()

        page.clear_filters_button.click()

        assert page.current_filter() == TransactionFilter(start=NOVEMBER.start, end=NOVEMBER.end)
        assert len(column(page, AMOUNT)) == 3
        assert not page.clear_filters_button.isEnabled()

    def test_unused_filters_show_their_name_and_active_ones_stand_out(self, page, pesos):
        page.refresh()
        assert page.category_filter.currentText() == "Categoría"
        assert page.category_filter.property("filter") == "idle"

        page.account_filter.select(pesos.id)

        assert page.account_filter.property("filter") == "active"
        assert page.type_filter.property("filter") == "idle"
        page.clear_filters_button.click()
        assert page.account_filter.property("filter") == "idle"

    def test_category_filter_splits_sections_with_unselectable_headings(self, page):
        page.refresh()
        combo = page.category_filter
        headings = [i for i in range(combo.count()) if combo.itemData(i, HEADING_ROLE)]

        assert [combo.itemText(i) for i in headings] == ["GASTOS", "INGRESOS"]
        assert not any(combo.model().item(i).isEnabled() for i in headings)

    @pytest.mark.parametrize(
        ("name", "page_id"),
        [
            ("account_filter", PageId.ACCOUNTS),
            ("category_filter", PageId.CATEGORIES),
            ("payee_filter", PageId.PAYEES),
            ("tag_filter", PageId.TAGS),
        ],
    )
    def test_list_filters_end_with_edit_that_leads_to_their_page(
        self, qtbot, services, page, pesos, name, page_id
    ):
        services.payees.create("Kiosco")
        services.tags.create("Viaje")
        page.refresh()
        combo = getattr(page, name)
        last = combo.count() - 1
        before = combo.currentIndex()

        assert combo.itemText(last) == "Editar"
        assert combo.itemData(last, MANAGE_ROLE)
        with qtbot.waitSignal(page.navigate_requested) as signal:
            combo.view().pressed.emit(combo.model().index(last, 0))

        assert signal.args == [page_id]
        assert combo.currentIndex() == before

    def test_edit_row_is_never_selected(self, services, page, pesos):
        page.refresh()
        combo = page.account_filter

        combo.select(None)  # the "any" item
        assert combo.currentIndex() == 0
        combo.select(12345)  # an id that is not there falls back to the first choice
        assert combo.currentIndex() == 0
        page.refresh()  # refilling keeps a single «Editar» at the end
        assert [combo.itemText(i) for i in range(combo.count())].count("Editar") == 1

    def test_type_filter_has_no_edit_row(self, page):
        page.refresh()
        texts = [page.type_filter.itemText(i) for i in range(page.type_filter.count())]

        assert "Editar" not in texts

    def test_account_filter_still_shows_both_ends_of_transfer(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()

        page.account_filter.select(dollars.id)

        assert column(page, AMOUNT) == ["$\xa0121.550,00"]

    def test_delete_key_deletes_the_selected_row(
        self, qtbot, monkeypatch, services, event_bus, page, pesos, dollars
    ):
        populate(services, pesos, dollars)
        page.refresh()
        monkeypatch.setattr(confirm_dialog, "confirm", lambda *_args: True)

        qtbot.keyClick(page.table, Qt.Key.Key_Delete)  # nothing selected: nothing happens
        assert len(all_transactions(services)) == 5
        page.table.selectRow(column(page, AMOUNT).index("-$\xa02.500,00"))
        with qtbot.waitSignal(event_bus.transactions_changed):
            qtbot.keyClick(page.table, Qt.Key.Key_Delete)

        assert len(all_transactions(services)) == 4

    def test_delete_transfer_after_confirmation(
        self, qtbot, monkeypatch, services, event_bus, page, pesos, dollars
    ):
        buy_dollars(services, pesos, dollars)
        page.refresh()
        monkeypatch.setattr(confirm_dialog, "confirm", lambda *_args: True)

        with qtbot.waitSignal(event_bus.transactions_changed):
            run_action(page.row_actions(0), "Eliminar")

        assert all_transactions(services) == []
        assert page.model.rowCount() == 0

    def test_payee_column_filter_and_search(self, services, page, pesos):
        for amount, payee in [("100", "Coto"), ("200", "Verdulería"), ("300", "")]:
            services.transactions.create(
                expense_draft(services, pesos.id, ars(amount), date(2026, 11, 3), payee_name=payee)
            )
        page.refresh()
        payees = [page.model.item(row).payee_name for row in range(page.model.rowCount())]
        assert sorted(payees) == ["", "Coto", "Verdulería"]

        page.payee_filter.select(services.payees.find("Coto").id)
        assert column(page, AMOUNT) == ["-$\xa0100,00"]
        assert page.clear_filters_button.isEnabled()

        page.clear_filters_button.click()
        page.search_input.setText("verduleria")
        assert column(page, AMOUNT) == ["-$\xa0200,00"]

    def test_cut_cells_show_their_whole_text(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()

        tooltip = page.model.index(0, MOVEMENT).data(Qt.ItemDataRole.ToolTipRole)

        assert tooltip.endswith("\nBanco → Ahorro")  # the transfer
        assert page.model.index(1, AMOUNT).data(Qt.ItemDataRole.ToolTipRole) is None

    def test_row_menu_offers_what_the_row_allows(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()

        assert texts(page.row_actions(0)) == ["Editar", "Duplicar", "Eliminar"]  # the transfer
        assert texts(page.row_actions(1)) == ["Editar", "Duplicar", "Eliminar"]

    def test_selection_bar_takes_the_header_with_two_rows(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()
        page.show()

        page.table.selectRow(1)
        assert not page.selection_bar.isVisible()
        assert page.export_button.isVisible()

        page.table.toggle_row(2)
        assert page.selection_bar.isVisible()
        assert not page.export_button.isVisible()
        assert page.selection_bar.count_label.text() == "2 seleccionadas"
        detail = page.selection_bar.detail_label.text()
        assert plain(detail) == ("Entró +$ 900.000,00 · Salió -$ 2.500,00 · Neto +$ 897.500,00")
        theme = LIGHT
        assert f'color:{theme.income}">+\N{WORD JOINER}$\xa0900.000,00' in detail
        assert f'color:{theme.expense}">-\N{WORD JOINER}$\xa02.500,00' in detail
        assert page.delete_button.objectName() == "DangerButton"
        assert page.edit_button.isEnabled()

        page.selection_bar.clear_button.click()
        assert not page.selection_bar.isVisible()
        assert page.export_button.isVisible()

    def test_check_boxes_add_rows_and_the_header_box_chooses_all(
        self, qtbot, services, page, pesos, dollars
    ):
        populate(services, pesos, dollars)
        page.refresh()
        page.show()
        table = page.table

        for row in (0, 2):
            box = table.check_rect(table.visualRect(table.model().index(row, 0)))
            qtbot.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=box.center())

        assert table.selected_rows() == [0, 2]
        assert table.check_state() == Qt.CheckState.PartiallyChecked
        table.toggle_all()
        assert table.check_state() == Qt.CheckState.Checked
        table.toggle_all()
        assert table.selected_rows() == []

    def test_deletes_several_after_one_confirmation(
        self, qtbot, monkeypatch, services, event_bus, page, pesos, dollars
    ):
        populate(services, pesos, dollars)
        page.refresh()
        warnings: list[str] = []
        monkeypatch.setattr(confirm_dialog, "confirm", saying_yes(warnings))
        page.table.selectRow(0)
        page.table.toggle_row(1)

        with qtbot.waitSignal(event_bus.transactions_changed):
            qtbot.keyClick(page.table, Qt.Key.Key_Delete)

        assert warnings == [
            "Se van a eliminar 2 transacciones. Las transferencias se eliminan con el"
            " movimiento de las dos cuentas."
        ]
        assert column(page, AMOUNT) == ["+$\xa0900.000,00"]

    def test_edits_several_at_once(self, qtbot, services, event_bus, page, pesos):
        expenses = [
            services.transactions.create(expense_draft(services, pesos.id, ars(a), note=a))
            for a in ("10", "20")
        ]
        ocio = category_id(services, "Ocio", TransactionType.EXPENSE)
        dialog = BulkEditDialog(services, event_bus, expenses)
        qtbot.addWidget(dialog)
        dialog.category_input.select(ocio)
        dialog.payee_input.line_edit.setText("Coto")

        assert dialog.save_button.text() == "Aplicar a 2 transacciones"
        with qtbot.waitSignal(event_bus.payees_changed):
            dialog.save_button.click()

        edited = [services.transactions.get(t.id) for t in expenses]
        assert {t.category_id for t in edited} == {ocio}
        assert {t.payee_id for t in edited} == {services.payees.find("Coto").id}
        assert [t.note for t in edited] == ["10", "20"]  # left as each one had it

    def test_bulk_edit_explains_what_cannot_change(self, qtbot, services, event_bus, pesos):
        expense = services.transactions.create(expense_draft(services, pesos.id, ars("10")))
        income = services.transactions.create(income_draft(services, pesos.id, ars("20")))
        dialog = BulkEditDialog(services, event_bus, [expense, income])
        qtbot.addWidget(dialog)

        assert not dialog.category_input.isEnabled()
        assert dialog.payee_input.isEnabled()
        dialog.save_button.click()  # nothing filled in
        assert "al menos" in dialog.error_label.text()

    def test_selection_bar_opens_the_bulk_edit(self, monkeypatch, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()
        opened = []
        monkeypatch.setattr(
            transaction_list_view.BulkEditDialog,
            "exec",
            lambda dialog: opened.append(dialog.windowTitle()),
        )
        page.table.selectRow(1)
        page.table.toggle_row(2)

        page.edit_button.click()

        assert opened == ["Editar 2 transacciones"]


def test_account_movements_open_filtered_by_account(services, window, pesos, dollars):
    services.transactions.create(expense_draft(services, pesos.id, ars("10"), date(2026, 3, 5)))
    window.show_page(PageId.ACCOUNTS)
    accounts = window.page(PageId.ACCOUNTS)
    banco = next(r for r in accounts.findChildren(AccountRow) if r.account.id == pesos.id)

    run_action(banco.row_actions(), "Ver movimientos")

    transactions = window.page(PageId.TRANSACTIONS)
    assert window.current_page is transactions
    assert transactions.account_filter.current_id() == pesos.id
    assert transactions.period_selector.period().start == date(2026, 3, 1)
    assert column(transactions, AMOUNT) == ["-$\xa010,00"]


class TestAddTransactionButton:
    def test_without_accounts_leads_to_accounts_page(self, monkeypatch, window):
        messages = []
        monkeypatch.setattr(main_window_module, "tell", lambda *args: messages.append(args))

        window.top_bar.add_transaction_requested.emit()

        assert len(messages) == 1
        assert window.current_page is window.page(PageId.ACCOUNTS)

    def test_with_accounts_opens_dialog(self, monkeypatch, window, pesos):
        opened = []
        monkeypatch.setattr(TransactionDialog, "exec", lambda dialog: opened.append(dialog))

        window.top_bar.add_transaction_requested.emit()

        assert len(opened) == 1


def test_export_saves_what_is_shown(monkeypatch, tmp_path, services, window, pesos):
    # Today, so it falls in the month the page opens on.
    services.transactions.create(expense_draft(services, pesos.id, ars("10"), date.today()))
    target = tmp_path / "out.csv"
    suggested = []

    def save_dialog(_parent, _title, path, _filter):
        suggested.append(path)
        return str(target), ""

    monkeypatch.setattr(export.QFileDialog, "getSaveFileName", save_dialog)
    page = window.page(PageId.TRANSACTIONS)
    window.show_page(PageId.TRANSACTIONS)

    page.export_button.click()

    assert target.read_text(encoding="utf-8-sig").count("\n") == 2
    month = page.period_selector.period().start
    assert suggested[0].endswith(f"nodus-transacciones-{month:%Y-%m}.csv")


def test_payee_opens_its_whole_history(qtbot, services, window, pesos):
    services.transactions.create(
        expense_draft(services, pesos.id, ars("10"), date(2026, 3, 5), payee_name="Coto")
    )
    services.transactions.create(
        expense_draft(services, pesos.id, ars("20"), date(2026, 3, 6), payee_name="Día")
    )
    window.show_page(PageId.PAYEES)
    payees = window.page(PageId.PAYEES)
    coto_row = next(
        row for row in range(payees.proxy.rowCount())
        if payees.proxy.index(row, 0).data() == "Coto"
    )  # fmt: skip

    run_action(payees.row_actions(coto_row), "Ver movimientos")

    transactions = window.page(PageId.TRANSACTIONS)
    assert window.current_page is transactions
    assert transactions.period_selector.period().start == date(2026, 3, 1)
    assert transactions.payee_filter.current_id() == services.payees.find("Coto").id
    assert column(transactions, AMOUNT) == ["-$\xa010,00"]


def test_filters_fit_the_narrowest_window(qtbot, window):
    """At the window's minimum size, with the sidebar open, every filter keeps its label
    and «Limpiar filtros» stays clear of the search box."""
    window.show_page(PageId.TRANSACTIONS)
    window.resize(*Layout.WINDOW_MIN_SIZE)
    page = window.findChild(TransactionsPage)
    qtbot.waitUntil(lambda: page.search_input.width() > 0)

    filters = (
        page.account_filter,
        page.category_filter,
        page.payee_filter,
        page.tag_filter,
        page.type_filter,
    )
    for combo in filters:
        assert combo.width() >= combo.minimumSizeHint().width()
    assert page.search_input.geometry().right() < page.clear_filters_button.x()
    assert page.clear_filters_button.width() >= page.clear_filters_button.sizeHint().width()


def test_a_narrowed_filter_opens_its_list_as_wide_as_its_longest_name(qtbot, services, window):
    long_name = "Caja de ahorro en dólares del Banco Nación"
    services.accounts.create(long_name, AccountType.CASH, Currency.ARS, ars("0"))
    window.show_page(PageId.TRANSACTIONS)
    combo = window.findChild(TransactionsPage).account_filter
    row = combo.findText(long_name)

    combo.showPopup()

    view = combo.view()
    assert view.width() >= view.sizeHintForIndex(view.model().index(row, 0)).width()
    assert view.width() > combo.width()
    combo.hidePopup()


class TestMovementRows:
    """Each row reads what it was, of what kind and how much, in four fixed columns."""

    def test_the_payee_goes_above_and_what_it_was_with_its_account_below(
        self, services, page, pesos
    ):
        services.transactions.create(
            expense_draft(
                services, pesos.id, ars("100"), date(2026, 11, 3), note="Compra", payee_name="Coto"
            )
        )
        services.transactions.create(
            expense_draft(services, pesos.id, ars("50"), date(2026, 11, 2), note="Pan")
        )
        page.refresh()
        model = page.model

        assert model.index(0, MOVEMENT).data() == "Coto"
        assert model.index(0, MOVEMENT).data(SECOND_LINE_ROLE) == "Compra · Banco"
        assert model.index(0, BADGE).data() == "C"
        # Without a payee, the description goes up and the account stays below.
        assert model.index(1, MOVEMENT).data() == "Pan"
        assert model.index(1, MOVEMENT).data(SECOND_LINE_ROLE) == "Banco"

    def test_a_payee_reads_apart_from_a_note_and_the_category_is_not_repeated(
        self, services, page, pesos
    ):
        for day, note, payee in [
            (4, "Compra", "Coto"),
            (3, "", "Coto"),
            (2, "Pan", ""),
            (1, "", ""),
        ]:
            services.transactions.create(
                expense_draft(
                    services,
                    pesos.id,
                    ars("10"),
                    date(2026, 11, day),
                    note=note,
                    payee_name=payee,
                )
            )
        page.refresh()
        model = page.model

        def row(index: int) -> tuple:
            cell = model.index(index, MOVEMENT)
            return cell.data(), cell.data(SECOND_LINE_ROLE), cell.data(LINE_ROLE)

        assert row(0) == ("Coto", "Compra · Banco", Line.PAYEE)
        assert row(1) == ("Coto", "Banco", Line.PAYEE)  # no category in the note's place
        assert row(2) == ("Pan", "Banco", Line.NOTE)
        assert row(3) == ("Sin descripción", "Banco", Line.BLANK)
        assert model.index(3, BADGE).data() == initial_of(model.item(3).category_name)
        # A tooltip or a screen reader names the payee as such.
        tooltip = model.index(0, MOVEMENT).data(Qt.ItemDataRole.ToolTipRole)
        assert tooltip == "Beneficiario: Coto\nCompra · Banco"

    def test_a_transfer_shows_its_mark_and_both_accounts(self, services, page, pesos, dollars):
        buy_dollars(services, pesos, dollars)
        page.refresh()
        model = page.model

        assert model.index(0, BADGE).data() == TRANSFER_MARK
        assert model.index(0, MOVEMENT).data(SECOND_LINE_ROLE) == "Banco → Ahorro"
        assert model.index(0, CATEGORY).data(MARKER_ROLE) == TRANSFER_MARK

    def test_a_click_on_a_title_sorts_and_the_order_survives_a_reload(
        self, services, page, pesos, dollars
    ):
        populate(services, pesos, dollars)
        page.refresh()

        page.table.sortByColumn(AMOUNT, Qt.SortOrder.AscendingOrder)
        assert column(page, AMOUNT) == ["-$\xa02.500,00", "$\xa0121.550,00", "+$\xa0900.000,00"]

        page.reload()
        assert column(page, AMOUNT) == ["-$\xa02.500,00", "$\xa0121.550,00", "+$\xa0900.000,00"]

        page.table.sortByColumn(DATE, Qt.SortOrder.AscendingOrder)
        assert column(page, DATE) == ["01/11", "02/11", "04/11"]

    def test_the_initials_title_sorts_nothing(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()

        page.table.sortByColumn(BADGE, Qt.SortOrder.AscendingOrder)

        assert page.table.horizontalHeader().sortIndicatorSection() == DATE
        assert column(page, DATE) == ["04/11", "02/11", "01/11"]

    def test_the_summary_names_the_filter_over_the_list(self, services, page, pesos, dollars):
        populate(services, pesos, dollars)
        page.refresh()
        assert plain(page.summary_label.text()).startswith("Noviembre 2026 · 3 movimientos")

        page.type_filter.setCurrentText("Gastos")

        assert plain(page.summary_label.text()) == (
            "Gastos · Noviembre 2026 · 1 movimiento · -$ 2.500,00"
        )

    def test_the_menu_opens_the_payee(self, services, page, pesos):
        services.transactions.create(
            expense_draft(services, pesos.id, ars("100"), date(2026, 11, 3), payee_name="Coto")
        )
        page.refresh()
        opened: list[RecordLink] = []
        page.record_requested.connect(opened.append)

        run_action(page.row_actions(0), "Ver beneficiario")

        assert opened == [RecordLink.payee(services.payees.find("Coto").id)]


def plain(html: str) -> str:
    """The text as people read it, without the invisible word joiners that keep a sign
    with its amount."""
    return QTextDocumentFragment.fromHtml(html).toPlainText().replace("\N{WORD JOINER}", "")


def test_filters_stay_while_the_app_is_open(window, services, pesos):
    window.show_page(PageId.TRANSACTIONS)
    page = window.page(PageId.TRANSACTIONS)
    page.type_filter.setCurrentIndex(1)
    page.account_filter.select(pesos.id)
    page.search_input.setText("café")

    window.show_page(PageId.ACCOUNTS)
    services.accounts.create("Efectivo", AccountType.CASH, Currency.ARS, ars("0"))
    window.show_page(PageId.TRANSACTIONS)

    assert page.type_filter.currentIndex() == 1
    assert page.account_filter.current_id() == pesos.id
    assert page.search_input.text() == "café"


@pytest.mark.parametrize(
    ("mode", "rows", "button"),
    [
        (
            EXPENSE_MODE,
            ["Cuenta", "Cuotas", "Monto", "Beneficiario", "Categoría", "Fecha"],
            "Agregar gasto",
        ),
        (
            INCOME_MODE,
            ["Cuenta", "Monto", "Beneficiario", "Categoría", "Fecha"],
            "Agregar ingreso",
        ),
        (TRANSFER_MODE, ["Desde", "Hacia", "Sale", "Fecha"], "Agregar transferencia"),
    ],
)
def test_each_mode_asks_first_then_leaves_the_optional_last(
    qtbot, services, event_bus, pesos, mode, rows, button
):
    """Account, how it is paid and the amount, as a payment is thought; what may stay
    empty under «Opcional», in sight; and the button says what it adds."""
    dialog = transaction_dialog(qtbot, services, event_bus)
    dialog.mode_input.set_index(mode)

    optional = ["Nota"] if mode == TRANSFER_MODE else ["Nota", "Etiquetas"]
    assert visible_rows(dialog) == [*rows, "OPCIONAL", *optional]
    assert dialog.save_button.text() == button
    assert dialog.amount_input.line_edit.property("prominent")


def test_an_edited_movement_keeps_its_button(qtbot, services, event_bus, pesos):
    expense = services.transactions.create(expense_draft(services, pesos.id, ars("100")))
    dialog = transaction_dialog(qtbot, services, event_bus, expense)

    assert dialog.save_button.text() == "Guardar cambios"


class TestBalanceUnderTheAccount:
    """Today's balance, the one the bank shows, and how it ends up with what is typed."""

    def test_it_shows_how_the_account_ends_up(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus)
        assert plain_text(dialog.account_balance) == "Saldo: $ 100.000,00"

        dialog.amount_input.line_edit.setText("2.500")

        assert plain_text(dialog.account_balance) == "Saldo: $ 100.000,00 → $ 97.500,00"
        dialog.mode_input.set_index(INCOME_MODE)
        assert plain_text(dialog.account_balance) == "Saldo: $ 100.000,00 → $ 102.500,00"

    def test_what_is_still_to_come_says_so(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus)
        dialog.amount_input.line_edit.setText("2.500")
        dialog.date_input.set_day(date.today() + timedelta(days=3))

        assert plain_text(dialog.account_balance) == ("Saldo: $ 100.000,00 → quedará $ 97.500,00")

    def test_an_edited_movement_is_not_counted_twice(self, qtbot, services, event_bus, pesos):
        expense = services.transactions.create(expense_draft(services, pesos.id, ars("1000")))
        dialog = transaction_dialog(qtbot, services, event_bus, expense)

        # Today's balance already has it: what changes is only the difference, and while
        # the amount is the same there is none, so the balance is said once.
        assert plain_text(dialog.account_balance) == "Saldo: $ 99.000,00"
        dialog.amount_input.line_edit.setText("1.500")
        assert plain_text(dialog.account_balance) == "Saldo: $ 99.000,00 → $ 98.500,00"

    def test_a_transfer_shows_both_accounts(self, qtbot, services, event_bus, pesos, dollars):
        dialog = transaction_dialog(qtbot, services, event_bus)
        dialog.mode_input.set_index(TRANSFER_MODE)
        dialog.account_input.select(pesos.id)
        dialog.to_account_input.select(dollars.id)
        dialog.amount_input.line_edit.setText("120.000")
        dialog.amount_in_input.line_edit.setText("100")

        assert plain_text(dialog.account_balance) == "Saldo: $ 100.000,00 → -$ 20.000,00"
        assert plain_text(dialog.to_account_balance) == "Saldo: US$ 500,00 → US$ 600,00"

    def test_hidden_amounts_stay_hidden(self, qtbot, services, event_bus, pesos):
        services.settings.set_amounts_hidden(True)
        dialog = transaction_dialog(qtbot, services, event_bus)

        assert plain_text(dialog.account_balance) == "Saldo: $ ••••"


def plain_text(label) -> str:
    """A label's text with its no-break spaces as plain ones."""
    return label.text().replace(" ", " ")


class TestSaveAndAddAnother:
    """«Guardar y agregar otra», for several movements in a row."""

    def fill_expense(self, services, dialog, amount: str = "2.500") -> None:
        dialog.amount_input.line_edit.setText(amount)
        dialog.payee_input.set_text("Coto")
        dialog.category_input.select(category_id(services, "Supermercado y comida", EXPENSE))
        dialog.note_input.setText("Almuerzo")
        dialog.tag_input.set_names(["Viaje"])

    def test_it_saves_and_keeps_the_mode_the_account_and_the_day(
        self, qtbot, services, event_bus, pesos
    ):
        dialog = transaction_dialog(qtbot, services, event_bus, show=True)
        last_week = date.today() - timedelta(days=7)
        dialog.date_input.set_day(last_week)
        self.fill_expense(services, dialog)

        qtbot.mouseClick(dialog.another_button, Qt.MouseButton.LeftButton)

        (saved,) = services.transactions.list_transactions(TransactionFilter())
        assert (saved.amount, saved.occurred_on, saved.note) == (ars("2500"), last_week, "Almuerzo")
        assert dialog.isVisible()
        assert plain_text(dialog.added_label) == "Gasto agregado: $ 2.500,00."
        assert dialog.mode_input.index() == EXPENSE_MODE
        assert dialog.account_input.current_id() == pesos.id
        assert dialog.date_input.day() == last_week
        assert dialog.amount_input.line_edit.text() == ""
        assert dialog.payee_input.text() == ""
        assert dialog.category_input.current_id() is None
        assert (dialog.note_input.text(), dialog.tag_input.names()) == ("", ())
        assert not dialog.has_changes()  # closing now asks nothing

    def test_ctrl_enter_does_the_same(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus, show=True)
        self.fill_expense(services, dialog)
        dialog.activateWindow()
        qtbot.waitUntil(dialog.isActiveWindow)

        qtbot.keyClick(
            dialog.amount_input.line_edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier
        )

        assert len(services.transactions.list_transactions(TransactionFilter())) == 1
        assert dialog.isVisible()

    def test_what_is_missing_keeps_it_unsaved(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus, show=True)
        dialog.amount_input.line_edit.setText("2.500")

        qtbot.mouseClick(dialog.another_button, Qt.MouseButton.LeftButton)

        assert services.transactions.list_transactions(TransactionFilter()) == []
        assert dialog.field_error(dialog.category_input)
        assert dialog.amount_input.line_edit.text() == "2.500"  # nothing cleared

    def test_the_next_one_hides_what_was_said(self, qtbot, services, event_bus, pesos):
        dialog = transaction_dialog(qtbot, services, event_bus, show=True)
        self.fill_expense(services, dialog)
        qtbot.mouseClick(dialog.another_button, Qt.MouseButton.LeftButton)

        qtbot.keyClicks(dialog.amount_input.line_edit, "1")

        assert dialog.added_label.isHidden()

    def test_an_edited_movement_does_not_offer_it(self, qtbot, services, event_bus, pesos):
        expense = services.transactions.create(expense_draft(services, pesos.id, ars("100")))
        dialog = transaction_dialog(qtbot, services, event_bus, expense)

        assert not hasattr(dialog, "another_button")
