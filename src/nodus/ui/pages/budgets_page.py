"""Budgets section: each category's monthly limit, what was spent and how the month goes."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QScrollArea, QWidget

from nodus.i18n import N_, _, ngettext
from nodus.models.budget import Budget, BudgetState
from nodus.models.category import Category
from nodus.models.identity import saved_id
from nodus.models.period import Month, Period, format_month, format_month_in_sentence
from nodus.services.container import Services
from nodus.services.planning.budget_service import MonthBudgets
from nodus.services.reports.dashboard_service import CategoryTotal
from nodus.ui.dialogs.budget_dialog import BudgetDialog
from nodus.ui.dialogs.confirm import delete_with_confirm
from nodus.ui.event_bus import EventBus
from nodus.ui.navigation import PageId, TransactionFocus
from nodus.ui.pages.base.page import Page
from nodus.ui.period_selector import PeriodSelector
from nodus.ui.text.formatting import amount_text
from nodus.ui.text.labels import days_left_text, names_text, unconverted_note
from nodus.ui.theme.design import Space
from nodus.ui.theme.theme import Theme
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.card import Card
from nodus.ui.widgets.charts.budget_bar import BudgetBar, budget_pill, share_of_limit, usage_text
from nodus.ui.widgets.charts.chart_base import ProgressStrip, shown_fractions
from nodus.ui.widgets.empty_state import empty_page_card
from nodus.ui.widgets.flow_layout import FlowLayout
from nodus.ui.widgets.hero_figure import HeroFigure
from nodus.ui.widgets.money_label import MoneyLabel
from nodus.ui.widgets.style import (
    amount_label,
    bring_into_view,
    clear_layout,
    hint_label,
    muted_label,
    name_after,
)
from nodus.ui.widgets.tables.budget_row import BudgetRow, CategoryRow
from nodus.ui.widgets.tables.row_actions import Effect, MoreButton, RowAction
from nodus.ui.widgets.tables.row_layout import row_list

EMPTY_TEXT = N_(
    "Ponle un límite mensual a las categorías que quieres cuidar, como el supermercado o "
    "las salidas. Nodus te muestra cuánto llevas gastado, si vas más rápido que el mes y "
    "te avisa cuando te pasas."
)


def remaining_caption(month: MonthBudgets) -> str:
    """What the header's figure is: what is left to spend, what was left over in a
    month gone by, or how far the limits were passed."""
    if month.remaining.is_negative:
        return N_("Te pasaste en")
    if month.days_left == 0:
        return N_("Te sobraron")
    return N_("Te quedan para gastar")


def over_text(month: MonthBudgets, hidden: bool) -> str:
    """ "Ocio se pasó $ 10.500,00", or "2 presupuestos excedidos: Ocio y Servicios"."""
    over = month.over
    if len(over) == 1:
        return _("{name} se pasó {amount}").format(
            name=over[0].category.name, amount=amount_text(-over[0].remaining, hidden)
        )
    return ngettext(
        "{count} presupuesto excedido: {names}",
        "{count} presupuestos excedidos: {names}",
        len(over),
    ).format(count=len(over), names=names_text([b.category.name for b in over]))


def unbudgeted_text(month: MonthBudgets, hidden: bool) -> str:
    """ "Vivienda y Educación gastaron $ 610.000,00 sin presupuesto": what the limits do
    not see, so the figure above is not taken for all that can be spent."""
    names = [t.category.name for t in month.unbudgeted]
    return ngettext(
        "{names} gastó {amount} sin presupuesto",
        "{names} gastaron {amount} sin presupuesto",
        len(names),
    ).format(names=names_text(names), amount=amount_text(month.unbudgeted_spent, hidden))


class BudgetPageRow(BudgetRow):
    """A budget row with what is left, in its pill, and a menu to change or remove the
    limit. How much of it went is in the pill's tooltip and on the category's page."""

    transactions_requested = Signal()
    edit_requested = Signal()
    remove_requested = Signal()

    def __init__(self, budget: Budget, theme: Theme, start: float | None, hidden: bool) -> None:
        super().__init__(budget, theme, start)
        self.pill = self.line.add(budget_pill(budget, hidden))
        self.pill.setToolTip(usage_text(budget, hidden))
        self.more_button = self.line.add(MoreButton(self.row_actions, budget.category.name))

    def row_actions(self) -> list[RowAction]:
        """Its category's page first, as a click on the row; its movements of the month;
        then changing or removing it."""
        return [
            *super().row_actions(),
            RowAction(
                _("Ver movimientos"), self.transactions_requested.emit, "list", effect=Effect.OPEN
            ),
            RowAction(_("Cambiar límite"), self.edit_requested.emit, "pencil", effect=Effect.OPEN),
            RowAction(
                _("Quitar presupuesto"),
                self.remove_requested.emit,
                "trash",
                destructive=True,
                effect=Effect.CONFIRMED,
            ),
        ]


class UnbudgetedRow(CategoryRow):
    """A category spent in without a budget: what went, the button to give it a limit,
    and the same «⋯» and «›» as a budget's row, so the button lines up with the pills."""

    transactions_requested = Signal()
    limit_requested = Signal()

    def __init__(self, total: CategoryTotal, hidden: bool) -> None:
        super().__init__(total.category)
        self.line.add(amount_label(total.total, hidden))
        self.limit_button = self.line.add(QPushButton(_("Poner límite")))
        self.limit_button.setObjectName("SmallButton")
        name_after(self.limit_button, _("Poner límite"), total.category.name)
        self.limit_button.clicked.connect(self.limit_requested.emit)
        self.more_button = self.line.add(MoreButton(self.row_actions, total.category.name))

    def row_actions(self) -> list[RowAction]:
        """Its category's page first, as a click on the row; its movements of the month;
        then giving it a limit, as the button."""
        return [
            *super().row_actions(),
            RowAction(
                _("Ver movimientos"), self.transactions_requested.emit, "list", effect=Effect.OPEN
            ),
            RowAction(_("Poner límite"), self.limit_requested.emit, "plus", effect=Effect.OPEN),
        ]


class BudgetsPage(Page):
    """A month at a time. On top, the answer to «how much can I still spend?»: what is
    left of all the budgets, how much a day, the month's bar and, only when there are,
    the budgets passed and the spending no budget sees. Under it, the
    budgets from the most to the least used, and the categories without one."""

    transactions_requested = Signal(object)  # TransactionFocus
    record_requested = Signal(object)  # RecordLink

    def __init__(
        self, services: Services, event_bus: EventBus, theme_manager: ThemeManager
    ) -> None:
        super().__init__(PageId.BUDGETS.label)
        self._services = services
        self._event_bus = event_bus
        self._theme_manager = theme_manager
        self.month_selector = PeriodSelector(self._services.clock.today, quick_choices=False)
        self.add_header_filter(self.month_selector)
        self.create_button = self.add_header_button(_("Agregar presupuesto"), primary=True)
        self.create_button.clicked.connect(lambda: self.open_budget_dialog())

        self._sections = self.scrolling_body()
        self.rows: list[BudgetPageRow] = []
        self._shown: dict[int | None, float] = {}  # each bar, where its next one starts
        self.unbudgeted_rows: list[UnbudgetedRow] = []
        self.unbudgeted_card: Card | None = None
        self.remaining_label = MoneyLabel()
        self.per_day_label = muted_label("")
        self.share_label = muted_label("")
        self.over_label = muted_label("")
        self.unbudgeted_link = QPushButton()
        self.total_bar: BudgetBar | None = None
        self._scroll: QScrollArea | None = None
        self._hidden = False

        self.month_selector.period_changed.connect(lambda _period: self.refresh())

    @property
    def month(self) -> Month:
        return self.month_selector.period().first_month

    def show_month(self, month: Month) -> None:
        self.month_selector.set_period(Period.of_months(month))

    def refresh(self) -> None:
        today = self._services.clock.today()
        bars: dict[int | None, ProgressStrip] = {r.budget.category.id: r.bar for r in self.rows}
        if self.total_bar is not None:
            bars[None] = self.total_bar  # the month's bar, keyed apart from any category
        self._shown = shown_fractions(bars)
        self._hidden = self._services.settings.amounts_hidden()
        clear_layout(self._sections)
        self.rows, self.unbudgeted_rows = [], []
        self.total_bar = self.unbudgeted_card = None
        month = self._services.budgets.month_budgets(self.month, today)
        if not month.budgets:
            self._sections.addWidget(self._empty_state())
        else:
            self._sections.addWidget(self._summary_card(month, today))
            self._sections.addWidget(self._budgets_card(month))
        if month.unbudgeted:
            self.unbudgeted_card = self._unbudgeted_card(month.unbudgeted)
            self._sections.addWidget(self.unbudgeted_card)
        self._sections.addStretch()

    # Actions

    def open_budget_dialog(self, category: Category | None = None) -> None:
        BudgetDialog(
            self._services, self._event_bus, self.month, category, parent=self.window()
        ).exec()

    def remove_budget(self, category: Category) -> None:
        text = _(
            "«{name}» deja de tener presupuesto desde {month}. Los meses anteriores "
            "conservan su límite."
        ).format(name=category.name, month=format_month_in_sentence(self.month))
        delete_with_confirm(
            self.window(),
            _("Quitar presupuesto"),
            text,
            lambda: self._services.budgets.remove(saved_id(category), self.month),
            self._event_bus.budgets_changed,
        )

    def _show_transactions(self, category: Category) -> None:
        self.transactions_requested.emit(
            TransactionFocus(Period.of_months(self.month), category.id)
        )

    # Building

    def _summary_card(self, month: MonthBudgets, today: date) -> Card:
        days_left = days_left_text(month.month, today)
        card = Card(format_month(month.month) + (f" · {days_left}" if days_left else ""))
        total = month.total
        self.remaining_label = MoneyLabel(month.remaining)
        self.remaining_label.set_hidden(self._hidden)
        per_day = month.per_day
        self.per_day_label = muted_label(
            _("Unos {amount} por día").format(amount=amount_text(per_day, self._hidden))
            if per_day
            else ""
        )
        card.body.addWidget(
            HeroFigure(_(remaining_caption(month)), self.remaining_label, self.per_day_label)
        )
        self.per_day_label.setVisible(per_day is not None)  # once in place, never a window

        bar_row = QHBoxLayout()
        bar_row.setSpacing(Space.M)
        self.total_bar = BudgetBar(self._theme_manager.theme, total, self._shown.get(None))
        bar_row.addWidget(self.total_bar, stretch=1)
        self.share_label = muted_label(share_of_limit(total, self._hidden))
        bar_row.addWidget(self.share_label)
        card.body.addSpacing(Space.XS)
        card.body.addLayout(bar_row)

        # Only what happens, and on a second line when the window is narrow.
        alerts = QWidget()
        flow = FlowLayout(alerts, h_spacing=Space.L, v_spacing=Space.XS)
        self.over_label = muted_label(over_text(month, self._hidden) if month.over else "")
        if month.over:
            flow.addWidget(self.over_label)
        self.unbudgeted_link = QPushButton(unbudgeted_text(month, self._hidden) + " ›")
        self.unbudgeted_link.setObjectName("LinkButton")
        self.unbudgeted_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.unbudgeted_link.setToolTip(_("Ver las categorías sin presupuesto"))
        self.unbudgeted_link.clicked.connect(self._show_unbudgeted)
        if month.unbudgeted:
            flow.addWidget(self.unbudgeted_link)
        if flow.count():
            card.body.addSpacing(Space.XS)
            card.body.addWidget(alerts)
        if month.unconverted:
            note = hint_label(unconverted_note(month.unconverted))
            card.body.addWidget(note)
        return card

    def _show_unbudgeted(self) -> None:
        """«Sin presupuesto», which the header's warning points to: brought up and lit."""
        if self.unbudgeted_card is not None:
            bring_into_view(self.unbudgeted_card)

    def _budgets_card(self, month: MonthBudgets) -> Card:
        over = sum(1 for b in month.budgets if b.state is BudgetState.OVER)
        title = _("Presupuestos ({count})").format(count=len(month.budgets))
        if over:
            title += " · " + ngettext("{count} excedido", "{count} excedidos", over).format(
                count=over
            )
        card = Card(title)
        column = row_list()
        card.body.addLayout(column)
        theme = self._theme_manager.theme
        for budget in month.budgets:
            row = BudgetPageRow(budget, theme, self._shown.get(budget.category.id), self._hidden)
            category = budget.category
            row.opened.connect(self.record_requested)
            row.transactions_requested.connect(lambda c=category: self._show_transactions(c))
            row.edit_requested.connect(lambda c=category: self.open_budget_dialog(c))
            row.remove_requested.connect(lambda c=category: self.remove_budget(c))
            column.addWidget(row)
            self.rows.append(row)
        return card

    def _unbudgeted_card(self, totals: list[CategoryTotal]) -> Card:
        card = Card(_("Sin presupuesto"))
        hint = hint_label(_("Lo gastado en el mes en categorías sin límite."))
        card.body.addWidget(hint)
        column = row_list()
        card.body.addLayout(column)
        for total in totals:
            category = total.category
            row = UnbudgetedRow(total, self._hidden)
            row.opened.connect(self.record_requested)
            row.transactions_requested.connect(lambda c=category: self._show_transactions(c))
            row.limit_requested.connect(lambda c=category: self.open_budget_dialog(c))
            column.addWidget(row)
            self.unbudgeted_rows.append(row)
        return card

    def _empty_state(self) -> Card:
        card, _state = empty_page_card(_("Todavía no hay presupuestos"), _(EMPTY_TEXT))
        return card
