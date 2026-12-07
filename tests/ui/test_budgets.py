from datetime import date

import pytest
from factories import TODAY, ars, category_id, expense_draft, in_view
from menus import run_action
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QScrollArea

from nodus.models.budget import BudgetState
from nodus.models.period import Month, Period
from nodus.models.transaction import TransactionType
from nodus.ui.dialogs import confirm as confirm_dialog
from nodus.ui.dialogs.budget_dialog import BudgetDialog
from nodus.ui.navigation import PageId, RecordLink, TransactionFocus
from nodus.ui.pages.budgets_page import BudgetsPage

NOVEMBER = Month.of(TODAY)


def expense(name: str, services) -> int:
    return category_id(services, name, TransactionType.EXPENSE)


def spend(services, account_id, amount, category, on=TODAY):
    services.transactions.create(
        expense_draft(services, account_id, ars(amount), on, category_id=category)
    )


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager) -> BudgetsPage:
    budgets = BudgetsPage(services, event_bus, theme_manager)
    qtbot.addWidget(budgets)
    in_view(budgets, event_bus, theme_manager)
    budgets.show_month(NOVEMBER)
    budgets.refresh()
    return budgets


class TestDialog:
    def test_creates_a_budget_from_the_month_shown(self, qtbot, services, event_bus, pesos):
        food = expense("Supermercado y comida", services)
        dialog = BudgetDialog(services, event_bus, NOVEMBER)
        qtbot.addWidget(dialog)
        dialog.category_input.select(food)
        dialog.amount_input.line_edit.setText("400.000")

        with qtbot.waitSignal(event_bus.budgets_changed):
            qtbot.mouseClick(dialog.save_button, Qt.MouseButton.LeftButton)

        assert services.budgets.limits_on(NOVEMBER) == {food: ars("400000")}
        assert services.budgets.limits_on(NOVEMBER.previous()) == {}

    def test_offers_only_categories_without_a_budget(self, qtbot, services, event_bus):
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER, ars("100"))

        dialog = BudgetDialog(services, event_bus, NOVEMBER)
        qtbot.addWidget(dialog)

        ids = {dialog.category_input.itemData(i) for i in range(dialog.category_input.count())}
        assert food not in ids
        assert expense("Ocio", services) in ids

    def test_suggests_the_recent_average(self, qtbot, services, event_bus, pesos):
        leisure = expense("Ocio", services)
        for month in (8, 9, 10):
            spend(services, pesos.id, "30000", leisure, on=date(2026, month, 3))

        dialog = BudgetDialog(services, event_bus, NOVEMBER, services.categories.get(leisure))
        qtbot.addWidget(dialog)

        assert dialog.amount_input.money() == ars("30000")
        assert dialog.suggestion_hint.text() == "Promedio de los últimos 3 meses: $\xa030.000,00"
        assert dialog.windowTitle() == "Nuevo presupuesto"

    def test_after_one_month_of_use_suggests_that_month(self, qtbot, services, event_bus, pesos):
        leisure = expense("Ocio", services)
        spend(services, pesos.id, "30000", leisure, on=date(2026, 10, 3))

        dialog = BudgetDialog(services, event_bus, NOVEMBER, services.categories.get(leisure))
        qtbot.addWidget(dialog)

        assert dialog.amount_input.money() == ars("30000")
        assert dialog.suggestion_hint.text() == "Lo gastado el mes pasado: $\xa030.000,00"

    def test_changing_a_limit_starts_from_the_current_one(self, qtbot, services, event_bus):
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER, ars("250000"))

        dialog = BudgetDialog(services, event_bus, NOVEMBER, services.categories.get(food))
        qtbot.addWidget(dialog)

        assert dialog.windowTitle() == "Cambiar límite"
        assert dialog.amount_input.money() == ars("250000")
        assert not dialog.category_input.isEnabled()


class TestPage:
    def test_empty_state(self, page):
        assert page.rows == []

    def test_shows_budgets_by_use_with_totals(self, qtbot, services, event_bus, pesos, page):
        food, leisure = expense("Supermercado y comida", services), expense("Ocio", services)
        services.budgets.set_limit(food, NOVEMBER, ars("1000"))
        services.budgets.set_limit(leisure, NOVEMBER, ars("100"))
        spend(services, pesos.id, "200", food)
        spend(services, pesos.id, "150", leisure)
        spend(services, pesos.id, "50", expense("Transporte", services))

        event_bus.budgets_changed.emit()

        over, ok = page.rows
        assert over.budget.category.name == "Ocio"
        assert over.budget.state is BudgetState.OVER
        assert over.pill.text() == "Excedido en $\xa050,00"
        assert ok.pill.text() == "Quedan $\xa0800,00"
        assert ok.pill.toolTip() == "20\xa0% usado · $\xa0200,00 de $\xa01.000,00"
        assert [line.name for line in page.unbudgeted_rows] == ["Transporte"]

    def test_the_header_answers_how_much_is_left(self, qtbot, services, event_bus, pesos, page):
        """What is left of all the limits, how much a day for the 26 days to go (the 5th
        included), the month's bar and, as they happen, what was passed and what no
        budget sees, which leads down to it."""
        food, leisure = expense("Supermercado y comida", services), expense("Ocio", services)
        services.budgets.set_limit(food, NOVEMBER, ars("1000"))
        services.budgets.set_limit(leisure, NOVEMBER, ars("100"))
        spend(services, pesos.id, "200", food)
        spend(services, pesos.id, "150", leisure)
        spend(services, pesos.id, "50", expense("Transporte", services))

        event_bus.budgets_changed.emit()

        assert page.remaining_label.text() == "$\xa0750,00"
        assert page.per_day_label.text() == "Unos $\xa028,84 por día"
        assert page.share_label.text() == "32\xa0% de $\xa01.100,00"
        assert page.total_bar.fraction == pytest.approx(350 / 1100)
        assert page.over_label.text() == "Ocio se pasó $\xa050,00"
        assert page.unbudgeted_link.text() == "Transporte gastó $\xa050,00 sin presupuesto ›"
        assert page.over_label.isVisibleTo(page) and page.unbudgeted_link.isVisibleTo(page)

    def test_the_warning_leads_down_to_the_categories_without_a_budget(
        self, qtbot, services, event_bus, pesos, page
    ):
        services.budgets.set_limit(expense("Supermercado y comida", services), NOVEMBER, ars("1"))
        for name in ("Transporte", "Salud", "Ocio", "Ropa", "Vivienda", "Educación"):
            spend(services, pesos.id, "50", expense(name, services))
        event_bus.budgets_changed.emit()
        page.resize(900, 300)
        page.show()
        qtbot.waitExposed(page)
        scroll = next(
            a for a in page.findChildren(QScrollArea) if a.isAncestorOf(page.unbudgeted_card)
        )
        qtbot.waitUntil(lambda: scroll.verticalScrollBar().maximum() > 0)

        page.unbudgeted_link.click()

        assert scroll.verticalScrollBar().value() > 0
        assert page.unbudgeted_card.property("attention") is True
        qtbot.waitUntil(lambda: page.unbudgeted_card.property("attention") is False, timeout=3000)
        assert page.unbudgeted_link.text().endswith(
            " y 4 más gastaron $\xa0300,00 sin presupuesto ›"
        )

    def test_the_header_says_only_what_happens(self, services, event_bus, pesos, page):
        """Nothing passed and nothing outside a budget: no warnings."""
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER, ars("1000"))
        spend(services, pesos.id, "200", food)

        event_bus.budgets_changed.emit()

        assert not page.over_label.isVisibleTo(page)
        assert not page.unbudgeted_link.isVisibleTo(page)

    def test_past_the_limits_the_header_says_by_how_much(self, services, event_bus, pesos, page):
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER, ars("100"))
        spend(services, pesos.id, "130", food)

        event_bus.budgets_changed.emit()

        assert page.remaining_label.text() == "-$\xa030,00"
        assert not page.per_day_label.isVisibleTo(page)

    def test_each_month_shows_its_own_limit(self, services, event_bus, page):
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER.previous(), ars("300"))
        services.budgets.set_limit(food, NOVEMBER, ars("500"))

        page.refresh()
        assert page.rows[0].budget.limit == ars("500")

        page.month_selector.previous_button.click()
        assert page.rows[0].budget.limit == ars("300")

    def test_pace_mark_only_in_the_current_month(self, services, page):
        services.budgets.set_limit(expense("Ocio", services), NOVEMBER.previous(), ars("100"))
        page.refresh()
        assert page.rows[0].bar.shows_pace

        page.show_month(NOVEMBER.previous())

        assert not page.rows[0].bar.shows_pace

    def test_remove_keeps_earlier_months(self, services, page, monkeypatch):
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER.previous(), ars("300"))
        page.refresh()
        monkeypatch.setattr(confirm_dialog, "confirm", lambda *_args, **_kwargs: True)

        page.rows[0].remove_requested.emit()

        assert page.rows == []
        assert services.budgets.limits_on(NOVEMBER.previous()) == {food: ars("300")}

    def test_a_click_opens_the_category_and_its_menu_the_month(self, qtbot, services, page):
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER, ars("300"))
        page.refresh()

        with qtbot.waitSignal(page.record_requested) as opened:
            qtbot.mouseClick(page.rows[0].line, Qt.MouseButton.LeftButton)
        with qtbot.waitSignal(page.transactions_requested) as movements:
            run_action(page.rows[0].row_actions(), "Ver movimientos")

        assert opened.args == [RecordLink.category(food)]
        assert movements.args == [TransactionFocus(Period.of_months(NOVEMBER), food)]

    def test_a_category_without_a_budget_is_a_row_like_a_budget(
        self, qtbot, services, pesos, page, monkeypatch
    ):
        """It opens with a click, has the same menu and «›», and its «Poner límite»
        ends where the pills do, so both cards line up."""
        food, rent = expense("Supermercado y comida", services), expense("Vivienda", services)
        services.budgets.set_limit(food, NOVEMBER, ars("300"))
        spend(services, pesos.id, "500", rent)
        page.resize(900, 900)
        page.refresh()
        page.show()
        qtbot.waitExposed(page)
        budgeted, unbudgeted = page.rows[0], page.unbudgeted_rows[0]
        asked: list[int | None] = []
        monkeypatch.setattr(page, "open_budget_dialog", lambda c=None: asked.append(c.id))

        with qtbot.waitSignal(page.record_requested) as opened:
            qtbot.mouseClick(unbudgeted.line, Qt.MouseButton.LeftButton)
        qtbot.mouseClick(unbudgeted.limit_button, Qt.MouseButton.LeftButton)
        run_action(unbudgeted.row_actions(), "Poner límite")

        assert opened.args == [RecordLink.category(rent)]
        assert asked == [rent, rent]

        def right_edge(widget):
            return widget.mapTo(page, widget.rect().topRight()).x()

        assert right_edge(unbudgeted.limit_button) == right_edge(budgeted.pill)
        assert right_edge(unbudgeted.more_button) == right_edge(budgeted.more_button)

    def test_the_name_and_the_bar_open_alike_with_one_click(self, qtbot, services, page):
        """The whole row is one target: a click on the name or on the bar opens the
        category, once."""
        food = expense("Supermercado y comida", services)
        services.budgets.set_limit(food, NOVEMBER, ars("300"))
        page.refresh()
        row = page.rows[0]
        opened: list[RecordLink] = []
        page.record_requested.connect(opened.append)

        qtbot.mouseClick(row.line, Qt.MouseButton.LeftButton)
        assert len(opened) == 1  # once, though the line and the row both see the click
        qtbot.wait(QApplication.doubleClickInterval() + 50)  # two clicks, not a double one
        qtbot.mouseClick(row.bar, Qt.MouseButton.LeftButton)

        assert opened == [RecordLink.category(food), RecordLink.category(food)]
        assert row.cursor().shape() == Qt.CursorShape.PointingHandCursor


def test_page_is_in_the_sidebar(window):
    window.show_page(PageId.BUDGETS)

    assert isinstance(window.current_page, BudgetsPage)


def test_a_refresh_with_the_same_figures_leaves_the_bars_still(
    qtbot, page, services, event_bus, pesos, animations
):
    """The rows are built anew, but each bar starts where the one it replaces was."""
    food = expense("Supermercado y comida", services)
    services.budgets.set_limit(food, NOVEMBER, ars("1000"))
    spend(services, pesos.id, "400", food)
    page.refresh()
    page.show()
    qtbot.waitUntil(lambda: page.rows[0].bar.progress == 1)

    services.settings.set_amounts_hidden(True)
    event_bus.amounts_hidden_changed.emit(True)
    assert page.rows[0].bar.progress == 1

    spend(services, pesos.id, "200", food)
    event_bus.transactions_changed.emit()
    bar = page.rows[0].bar
    assert bar.shown_fraction == pytest.approx(0.4, abs=0.05)  # from 40 % toward 60 %
    qtbot.waitUntil(lambda: bar.progress == 1)
    assert bar.shown_fraction == pytest.approx(0.6)
