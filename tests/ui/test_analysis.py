"""The analysis page and its reports."""

from datetime import date
from decimal import Decimal
from typing import cast

import pytest
from demo_data import FULL_HISTORY_MONTHS, load_demo_data
from factories import ars, category_id, eur, expense_draft, income_draft
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from nodus.i18n import _
from nodus.models.account import AccountType
from nodus.models.currency import Currency
from nodus.models.period import Month, Period, format_month
from nodus.models.transaction import TransactionType
from nodus.services.reports.dashboard_service import MonthFlow
from nodus.ui.navigation import DetailId, PageId, RecordLink, TransactionFocus
from nodus.ui.pages.analysis.analysis_page import AnalysisPage
from nodus.ui.pages.analysis.cash_flow_view import CashFlowView, months_to_list
from nodus.ui.pages.analysis.net_worth_view import NetWorthView
from nodus.ui.pages.analysis.trends_view import NO_PAYEE_LABEL, TrendsView
from nodus.ui.text.labels import NO_RATE_TEXT
from nodus.ui.widgets.tables.category_line import CategoryLine
from nodus.ui.widgets.tables.table import _LinkRows

EXPENSE = TransactionType.EXPENSE
SEP_NOV = Period.of_months(Month(2026, 9), Month(2026, 11))
SAVINGS_TAB = 2
CASH_FLOW_TAB = 1
NET_WORTH_TAB = 2


@pytest.fixture
def movements(services, pesos):
    services.transactions.create(income_draft(services, pesos.id, ars("1000"), date(2026, 9, 1)))
    services.transactions.create(
        expense_draft(services, pesos.id, ars("300"), date(2026, 9, 5), payee_name="Coto")
    )
    services.transactions.create(
        expense_draft(
            services, pesos.id, ars("100"), date(2026, 10, 5),
            category_id=category_id(services, "Servicios", EXPENSE),
        )
    )  # fmt: skip


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager) -> AnalysisPage:
    analysis = AnalysisPage(services, event_bus, theme_manager)
    qtbot.addWidget(analysis)
    analysis.resize(1100, 800)
    analysis.show()
    analysis.period_selector.set_period(SEP_NOV)
    return analysis


@pytest.fixture
def filled(page, movements) -> AnalysisPage:
    """The page after the movements are recorded, as the window would refresh it."""
    page.refresh()
    return page


def trends_view(page) -> TrendsView:
    return page.views[0]


def cash_flow_view(page) -> CashFlowView:
    page.tabs.set_index(CASH_FLOW_TAB)
    return page.views[CASH_FLOW_TAB]


def net_worth_view(page) -> NetWorthView:
    page.tabs.set_index(NET_WORTH_TAB)
    return page.views[NET_WORTH_TAB]


def table_row(view: CashFlowView | NetWorthView, row: int) -> list[str]:
    model = view.model
    return [model.index(row, column).data() for column in range(model.columnCount())]


def rows_of(card) -> list[CategoryLine]:
    """The rows a card shows, in order, once the ones a refresh replaced are gone."""
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return card.findChildren(CategoryLine)


def row_texts(card) -> list[str]:
    return [row.name for row in rows_of(card)]


def test_the_demo_fills_every_report_of_the_default_period(services):
    """The demonstration, which the screenshots show, reaches back past the default period:
    Flujo de caja compares with the year before instead of saying there is no data, and the
    net worth moves at every month end instead of starting flat."""
    today = date.today()
    load_demo_data(services, today, FULL_HISTORY_MONTHS)
    period = Period.last_months(12, today)

    report = services.analysis.cash_flow(period)
    assert None not in (
        report.income_change,
        report.expenses_change,
        report.savings_change,
        report.savings_rate_change,
    )
    ends = services.net_worth.month_ends_with_effects(period, today, Currency.ARS)
    holdings = [ends.opening.by_currency] + [point.net_worth.by_currency for point in ends.points]
    assert all(before != after for before, after in zip(holdings, holdings[1:], strict=False))


def test_starts_on_the_last_twelve_months(qtbot, services, event_bus, theme_manager):
    analysis = AnalysisPage(services, event_bus, theme_manager)
    qtbot.addWidget(analysis)

    assert analysis.period_selector.period() == Period.last_months(12, date.today())


def test_expenses_trend_with_totals_and_breakdown(filled):
    view = trends_view(filled)

    assert view.total_label.money() == ars("400")
    assert view.average_label.text() == "$\xa0133,33"
    assert [bar.label for bar in view.chart.bars()] == ["Sep", "Oct", "Nov"]
    assert row_texts(view.categories_card) == ["Supermercado y comida", "Servicios"]
    assert row_texts(view.payees_card) == ["Coto", NO_PAYEE_LABEL]


def test_savings_hides_the_breakdown(filled):
    view = trends_view(filled)

    view.metric_input.set_index(SAVINGS_TAB)

    assert view.total_label.money() == ars("600")
    assert [bar.segments[0].value for bar in view.chart.bars()] == [70000, -10000, 0]
    assert view.categories_card.isHidden()
    assert view.payees_card.isHidden()
    assert view.tags_card.isHidden()


def test_tags_card_shows_only_with_tagged_movements(qtbot, services, pesos, filled):
    view = trends_view(filled)
    assert view.tags_card.isHidden()

    services.transactions.create(
        expense_draft(services, pesos.id, ars("80"), date(2026, 10, 9), tag_names=("Viaje",))
    )
    filled.refresh()

    assert not view.tags_card.isHidden()
    assert row_texts(view.tags_card) == ["Viaje"]
    with qtbot.waitSignal(filled.record_requested) as from_tag:
        qtbot.mouseClick(rows_of(view.tags_card)[0], Qt.MouseButton.LeftButton)
    assert from_tag.args == [RecordLink.tag(services.tags.find("Viaje").id)]


def test_empty_period_says_so(page):
    view = trends_view(page)

    assert view.chart.isHidden()
    assert not view.empty_label.isHidden()


def test_a_bar_leads_to_its_month_and_a_row_to_its_page(qtbot, filled, services):
    page = filled
    view = trends_view(page)
    servicios = category_id(services, "Servicios", EXPENSE)

    with qtbot.waitSignal(page.transactions_requested) as from_bar:
        view.chart.clicked.emit(1, servicios)
    assert from_bar.args == [TransactionFocus(Period.of_months(Month(2026, 10)), servicios)]

    with qtbot.waitSignal(page.record_requested) as from_payee:
        qtbot.mouseClick(rows_of(view.payees_card)[0], Qt.MouseButton.LeftButton)
    assert from_payee.args == [RecordLink.payee(services.payees.find("Coto").id)]
    with qtbot.waitSignal(page.record_requested) as from_category:
        qtbot.mouseClick(rows_of(view.categories_card)[0], Qt.MouseButton.LeftButton)
    assert from_category.args[0].detail is DetailId.CATEGORY


def test_window_opens_transactions_filtered(window, services, movements):
    window.show_page(PageId.ANALYSIS)
    analysis = window.page(PageId.ANALYSIS)
    analysis.period_selector.set_period(SEP_NOV)
    servicios = category_id(services, "Servicios", EXPENSE)

    analysis.views[0].chart.clicked.emit(1, servicios)

    transactions = window.page(PageId.TRANSACTIONS)
    assert window.current_page is transactions
    assert transactions.period_selector.period() == Period.of_months(Month(2026, 10))
    assert transactions.category_filter.current_id() == servicios


# Cash flow


def test_cash_flow_totals_and_months(filled):
    view = cash_flow_view(filled)

    assert filled.current_view is view
    assert view.income_label.money() == ars("1000")
    assert view.expenses_label.money() == -ars("400")
    assert view.savings_label.money() == ars("600")
    assert view.rate_label.text() == "60\xa0%"
    assert view.rate_badge.text() == "Período anterior: sin datos"
    assert [group.label for group in view.chart.groups()] == ["Sep", "Oct", "Nov"]
    assert view.model.rowCount() == 3
    assert table_row(view, 0) == [
        format_month(Month(2026, 9)),
        "$\xa01.000,00",
        "$\xa0300,00",
        "$\xa0700,00",
        "70\xa0%",
    ]
    assert table_row(view, 2)[4] == "—"  # no income in November


def test_cash_flow_compares_the_savings_rate_in_points(services, pesos, filled):
    services.transactions.create(income_draft(services, pesos.id, ars("1000"), date(2026, 8, 1)))
    services.transactions.create(expense_draft(services, pesos.id, ars("500"), date(2026, 8, 2)))
    view = cash_flow_view(filled)

    assert view.rate_badge.text() == "↗ 10\xa0pp"  # 50 % in Jun-Aug, 60 % in Sep-Nov
    assert view.income_badge.text() == "→ 0\xa0%"
    assert view.expenses_badge.text() == "↘ 20\xa0%"


def test_cash_flow_month_opens_its_transactions(qtbot, filled):
    view = cash_flow_view(filled)
    october = Period.of_months(Month(2026, 10))

    with qtbot.waitSignal(filled.transactions_requested) as from_bar:
        view.chart.clicked.emit(1)
    assert from_bar.args == [TransactionFocus(october)]

    view.table_card.show()
    cell = view.table.visualRect(view.model.index(1, 0)).center()
    with qtbot.waitSignal(filled.transactions_requested) as from_row:
        qtbot.mouseClick(view.table.viewport(), Qt.MouseButton.LeftButton, pos=cell)
    assert from_row.args == [TransactionFocus(october)]


def test_cash_flow_rows_light_up_under_the_mouse(qtbot, filled):
    view = cash_flow_view(filled)
    cell = view.table.visualRect(view.model.index(1, 0)).center()

    move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(cell),
        QPointF(view.table.viewport().mapToGlobal(cell)),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(view.table.viewport(), move)

    assert cast(_LinkRows, view.table.itemDelegate()).hovered_row == 1


def test_cash_flow_table_leaves_out_months_of_zeros():
    def flow(month: Month, income: str = "0") -> MonthFlow:
        return MonthFlow(month, ars(income), ars("0"))

    months = [
        flow(Month(2026, 8)),  # before the first movement
        flow(Month(2026, 9), "5"),
        flow(Month(2026, 10)),  # empty, but in between
        flow(Month(2026, 11)),
        flow(Month(2026, 12)),  # still to come
        flow(Month(2027, 1), "3"),  # a movement already logged ahead
    ]
    history = [Month(2026, 9), Month(2026, 10), Month(2026, 11)]

    listed = months_to_list(months, history)

    assert [f.month for f in listed] == [
        Month(2026, 9),
        Month(2026, 10),
        Month(2026, 11),
        Month(2027, 1),
    ]


def test_cash_flow_empty_period(page):
    view = cash_flow_view(page)

    assert view.chart.isHidden()
    assert not view.empty_label.isHidden()
    assert view.table_card.isHidden()


# Net worth


def test_net_worth_month_ends_with_their_change(filled):
    view = net_worth_view(filled)

    assert view.card.chart is not None
    assert not view.card.chart.isHidden()
    assert view.model.rowCount() == 3  # September, October and November so far
    september, october = table_row(view, 0), table_row(view, 1)
    assert september[0] == format_month(Month(2026, 9))
    assert september[4] == "+$\xa0700,00"  # from the end of August
    assert october[4] == "-$\xa0100,00"


def test_net_worth_table_follows_the_currency(services, dollars, filled):
    view = net_worth_view(filled)

    view.card.currency_input.set_index(1)

    assert view.model.headerData(3, Qt.Orientation.Horizontal) == "Total en US$"
    assert table_row(view, 0)[3] == _(NO_RATE_TEXT).lower()  # no exchange rate loaded
    assert table_row(view, 0)[4] == "—"


def test_net_worth_table_has_a_column_per_currency_held(services, dollars, movements, page):
    services.accounts.create("Europa", AccountType.CASH, Currency.EUR, eur("100"))
    page.refresh()
    view = net_worth_view(page)

    headers = [view.model.headerData(c, Qt.Orientation.Horizontal) for c in range(6)]

    assert headers == ["Mes", "En pesos", "En dólares", "En euros", "Total en $", "Variación"]
    assert table_row(view, 0)[3] == "€\xa0100,00"


def test_net_worth_asks_for_a_rate_in_settings(qtbot, page):
    view = net_worth_view(page)

    with qtbot.waitSignal(page.navigate_requested) as navigate:
        view.card.rate_requested.emit()
    assert navigate.args == [PageId.SETTINGS]


def test_the_reports_are_tabs_under_the_title_with_what_each_shows(page):
    assert not page.header.isAncestorOf(page.tabs)
    assert page.tab_description.text() == TrendsView.DESCRIPTION

    page.tabs.set_index(CASH_FLOW_TAB)

    assert page.tab_description.text() == CashFlowView.DESCRIPTION


def test_net_worth_change_says_how_much_comes_from_the_rate(services, filled):
    services.exchange_rates.set_rate(date(2026, 9, 1), Decimal("1000"))
    services.exchange_rates.set_rate(date(2026, 10, 1), Decimal("1250"))
    filled.refresh()
    view = net_worth_view(filled)
    caption = view.card.change_note.caption

    assert caption.text() == "vs. inicio del período"  # all in pesos, the rate is not used
    view.card.currency_input.set_index(1)

    assert caption.text() == "vs. inicio del período · -20\xa0% por la cotización"
    assert caption.toolTip().splitlines() == [
        "US$\xa01 = $\xa01.000,00 → $\xa01.250,00",
        "El resto de la variación es por tus movimientos.",
    ]
    october = view.model.index(1, view.model.change_column)
    september = view.model.index(0, view.model.change_column)
    assert view.model.data(october, Qt.ItemDataRole.ToolTipRole) == "-20\xa0% por la cotización"
    assert view.model.data(september, Qt.ItemDataRole.ToolTipRole) is None  # same rate
