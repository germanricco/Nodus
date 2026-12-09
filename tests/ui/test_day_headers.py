"""Transacciones, in date order, groups its movements by day: the first movement of each day
carries a header with the day («Hoy», «Ayer», «Martes 3 de noviembre») and what the day
netted. The header belongs to that row, so the rows are still only the movements: the
selection, the keyboard and the «⋯» work as they did."""

from datetime import date

import pytest
from factories import ars, expense_draft, income_draft
from PySide6.QtCore import QPoint, Qt

from nodus.models.period import Month, Period
from nodus.ui.navigation import DetailId
from nodus.ui.pages.transactions_page import TransactionsPage
from nodus.ui.text.formatting import signed
from nodus.ui.theme.design import RowRole
from nodus.ui.widgets.tables.selectable_table import CHECK_GUTTER
from nodus.ui.widgets.tables.transaction_table import AMOUNT, DATE, MOVEMENT

NOVEMBER = Period.of_months(Month(2026, 11))


def add_movements(services, account) -> None:
    """Two today (the test day, 2026-11-05), one yesterday and one on Monday the 2nd."""
    services.transactions.create(expense_draft(services, account.id, ars("500")))
    services.transactions.create(income_draft(services, account.id, ars("2000")))
    services.transactions.create(expense_draft(services, account.id, ars("300"), date(2026, 11, 4)))
    services.transactions.create(expense_draft(services, account.id, ars("100"), date(2026, 11, 2)))


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager, pesos) -> TransactionsPage:
    add_movements(services, pesos)
    transactions = TransactionsPage(services, event_bus, theme_manager)
    qtbot.addWidget(transactions)
    transactions.resize(1280, 800)
    transactions.period_selector.set_period(NOVEMBER)
    transactions.refresh()
    return transactions


def headers(page) -> list:
    return [page.model.day_header(row) for row in range(page.model.rowCount())]


def titles(page) -> list[str | None]:
    return [header and header.title for header in headers(page)]


def test_the_first_movement_of_each_day_carries_the_days_header(page):
    assert titles(page) == ["Hoy", None, "Ayer", "Lunes 2 de noviembre"]


def test_the_header_says_what_the_day_netted(page):
    nets = [header.net for header in headers(page) if header]

    assert nets == [signed(ars("1500")), signed(ars("-300")), signed(ars("-100"))]


def test_with_hidden_amounts_the_net_keeps_only_its_sign(page, services):
    services.settings.set_amounts_hidden(True)
    page.refresh()

    assert headers(page)[0].net == signed(ars("1500"), hidden=True)


def test_a_row_with_a_header_is_taller_by_the_header(page):
    table = page.table

    heights = [table.rowHeight(row) for row in range(page.model.rowCount())]

    header = RowRole.DOUBLE + RowRole.DAY
    assert heights == [header, RowRole.DOUBLE, header, header]


def test_another_order_drops_the_headers_and_the_date_brings_them_back(page):
    table = page.table

    table.sortByColumn(AMOUNT, Qt.SortOrder.DescendingOrder)
    assert titles(page) == [None] * 4
    assert {table.rowHeight(row) for row in range(4)} == {RowRole.DOUBLE}

    table.sortByColumn(DATE, Qt.SortOrder.AscendingOrder)
    assert titles(page) == ["Lunes 2 de noviembre", "Ayer", "Hoy", None]


def test_the_rows_are_still_only_the_movements(page):
    page.table.selectAll()

    assert page.model.rowCount() == 4
    assert len(page.list_view.selected_items()) == 4


def test_a_screen_reader_hears_the_day_with_its_first_movement(page):
    text = page.model.index(0, DATE).data(Qt.ItemDataRole.AccessibleTextRole)

    assert text.startswith("Hoy")


def test_a_click_on_a_header_chooses_nothing_and_the_check_box_sits_below_it(page, qtbot):
    page.show()
    qtbot.waitExposed(page)
    table = page.table
    movement = table.visualRect(page.model.index(0, MOVEMENT))
    first = table.visualRect(page.model.index(0, DATE))

    on_header = QPoint(movement.center().x(), movement.top() + RowRole.DAY // 2)
    qtbot.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=on_header)
    assert table.selected_rows() == []

    on_box = QPoint(
        first.left() + CHECK_GUTTER // 2, first.top() + RowRole.DAY + RowRole.DOUBLE // 2
    )
    qtbot.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=on_box)
    assert table.selected_rows() == [0]


def test_a_records_page_lists_its_movements_without_day_headers(window, services, pesos):
    """A record's page spans its whole history, often one movement a day: a header per
    day would double the list without grouping anything."""
    add_movements(services, pesos)

    window.show_detail(DetailId.ACCOUNT, pesos.id)

    table = window.current_page.list_view.table
    assert [table.model().day_header(row) for row in range(4)] == [None] * 4
    assert {table.rowHeight(row) for row in range(4)} == {RowRole.DOUBLE}
