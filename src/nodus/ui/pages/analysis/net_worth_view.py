"""Análisis, Patrimonio: the net worth at the end of each month."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QVBoxLayout

from nodus.i18n import N_, _
from nodus.models.currency import HOME_CURRENCY, Currency
from nodus.models.money import Money
from nodus.models.period import Month, Period, format_month
from nodus.services.container import Services
from nodus.services.reports.net_worth_service import NetWorth, NetWorthPoint
from nodus.ui.pages.analysis.common import MONTH, AnalysisView, ModelIndex
from nodus.ui.pages.base.net_worth_card import (
    CURRENCIES,
    CURRENCY_LABELS,
    NetWorthCard,
    rate_effect_text,
)
from nodus.ui.text.formatting import amount_text, format_date, signed
from nodus.ui.text.labels import NO_RATE_TEXT, held_in_label
from nodus.ui.theme.design import Chart, Space
from nodus.ui.theme.theme import Theme
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.card import Card, card_header
from nodus.ui.widgets.style import RIGHT_ALIGNED
from nodus.ui.widgets.tables.table import fit_rows, record_table


class NetWorthTableModel(QAbstractTableModel):
    """The net worth at each month end: what is held in each currency, the total in the
    chosen currency and how much it moved since the month before.

    Columns: the month, one per currency held, the total and the change.
    """

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self._points: list[NetWorthPoint] = []
        self._hidden = False
        self._rate_effects: list[Money | None] = []
        self._opening: NetWorth | None = None
        self._currency = HOME_CURRENCY
        self._held: list[Currency] = []
        self._theme = theme

    def set_points(
        self,
        points: list[NetWorthPoint],
        opening: NetWorth | None,
        currency: Currency,
        rate_effects: list[Money | None] | None = None,
        hidden: bool = False,
    ) -> None:
        """``opening`` is the net worth before the first point, to show its change;
        ``rate_effects``, how much of each point's change comes from the rates; with
        ``hidden``, the amounts show only their currency."""
        self.beginResetModel()
        self._hidden = hidden
        self._points, self._opening, self._currency = points, opening, currency
        self._rate_effects = rate_effects or [None] * len(points)
        self._held = list(points[0].net_worth.by_currency) if points else []
        self.endResetModel()

    @property
    def total_column(self) -> int:
        return 1 + len(self._held)

    @property
    def change_column(self) -> int:
        return self.total_column + 1

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        if self._points:
            last = self.index(len(self._points) - 1, self.change_column)
            self.dataChanged.emit(self.index(0, 0), last)

    def rowCount(self, parent: ModelIndex = QModelIndex()) -> int:  # noqa: B008, N802
        return 0 if parent.isValid() else len(self._points)

    def columnCount(self, parent: ModelIndex = QModelIndex()) -> int:  # noqa: B008, N802
        return 0 if parent.isValid() else self.change_column + 1

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0) -> object:  # noqa: N802
        if orientation is Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            if section == self.total_column:
                symbol = CURRENCY_LABELS[CURRENCIES.index(self._currency)]
                return _("Total en {currency}").format(currency=symbol)
            held = [held_in_label(currency) for currency in self._held]
            return [_("Mes"), *held, _("Total"), _("Variación")][section]
        if role == Qt.ItemDataRole.TextAlignmentRole and section != MONTH:
            return RIGHT_ALIGNED
        return None

    def data(self, index: ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        row, column = index.row(), index.column()
        point = self._points[row]
        change = self._change(row)
        if role == Qt.ItemDataRole.DisplayRole:
            by_currency = point.net_worth.by_currency
            total = point.net_worth.total_in[self._currency]
            return [
                self._month_text(point.day),
                *(amount_text(by_currency[currency], self._hidden) for currency in self._held),
                amount_text(total, self._hidden) if total is not None else _(NO_RATE_TEXT).lower(),
                signed(change, self._hidden) if change is not None else "—",
            ][column]
        is_change = column == self.change_column
        if role == Qt.ItemDataRole.ToolTipRole and is_change:
            return rate_effect_text(self._rate_effects[row], self._previous(row)) or None
        if role == Qt.ItemDataRole.ForegroundRole and is_change and change is not None:
            return QColor(self._theme.amount_color(change))
        if role == Qt.ItemDataRole.TextAlignmentRole and column != MONTH:
            return RIGHT_ALIGNED
        return None

    def _change(self, row: int) -> Money | None:
        """The move from the previous point (the opening one for the first row)."""
        current = self._points[row].net_worth.total_in[self._currency]
        previous = self._previous(row)
        if current is None or previous is None:
            return None
        return current - previous

    def _previous(self, row: int) -> Money | None:
        before = self._points[row - 1].net_worth if row else self._opening
        return before.total_in[self._currency] if before else None

    @staticmethod
    def _month_text(day: date) -> str:
        """The month, and the day when the point is not its last one (today)."""
        month = Month.of(day)
        if day == month.end:
            return format_month(month)
        return " · ".join([format_month(month), _("al {date}").format(date=format_date(day))])


class NetWorthView(AnalysisView):
    """The net worth along the period, in pesos or dollars, with its change and split by
    currency, and a table of what there was at each month end."""

    DESCRIPTION = N_("Cuánto tienes al cierre de cada mes, sumando todas tus cuentas y monedas.")

    rate_requested = Signal()

    def __init__(self, services: Services, theme_manager: ThemeManager) -> None:
        super().__init__()
        self._services = services
        self._period: Period | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Space.L)

        self.card = NetWorthCard(services, theme_manager)
        assert self.card.chart is not None  # only a compact card leaves it out
        self.card.chart.setMinimumHeight(Chart.STACKED_MIN_HEIGHT)
        self.card.rate_requested.connect(self.rate_requested)
        self.card.currency_input.changed.connect(lambda _index: self._fill_table())
        layout.addWidget(self.card)

        table_card = Card()
        card_header(table_card, _("Fin de cada mes"))
        self.model = NetWorthTableModel(theme_manager.theme)
        self.table = record_table(self.model, MONTH)
        table_card.body.addWidget(self.table)
        layout.addWidget(table_card)
        layout.addStretch()

        theme_manager.theme_changed.connect(self.model.set_theme)

    def show_period(self, period: Period) -> None:
        self._period = period
        hidden = self._services.settings.amounts_hidden()
        if hidden != self.card.amounts_hidden:
            self.card.set_amounts_hidden(hidden)
        self.card.show_day(min(period.end, self._services.clock.today()), period)
        self._fill_table()

    def _fill_table(self) -> None:
        if self._period is None:
            return
        currency = self.card.currency()
        ends = self._services.net_worth.month_ends_with_effects(
            self._period, self._services.clock.today(), currency
        )
        self.model.set_points(
            ends.points, ends.opening, currency, ends.rate_effects, self.card.amounts_hidden
        )
        fit_rows(self.table)
