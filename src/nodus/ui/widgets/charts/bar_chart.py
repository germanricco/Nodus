"""Paired income and expense bars, for the month-by-month cash flow."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QRectF, QSize, Qt, Signal, SignalInstance
from PySide6.QtGui import QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from nodus.i18n import _
from nodus.models.period import Month, format_month
from nodus.services.reports.dashboard_service import MonthFlow
from nodus.ui.text.formatting import amount_text
from nodus.ui.theme.design import Chart, Opacity, Radius
from nodus.ui.theme.theme import Theme
from nodus.ui.widgets.charts.chart_base import (
    BarColumnsChart,
    lerp,
    rounded_bar_path,
    starting_values,
    value_axis,
    with_alpha,
)


@dataclass(frozen=True)
class BarGroup:
    """One month: its label under the axis, what came in and what went out (both as
    positive amounts) and the lines of its tooltip. ``selected`` marks the month being
    viewed, and ``key`` tells it apart from the others (the label repeats every year)."""

    label: str
    income: float
    expenses: float
    tooltip_title: str
    tooltip_lines: tuple[str, ...]
    selected: bool = False
    key: Hashable = None

    @property
    def identity(self) -> Hashable:
        return self.label if self.key is None else self.key

    @property
    def has_data(self) -> bool:
        return bool(self.income or self.expenses)


class BarChart(BarColumnsChart):
    """A green income bar next to a red expense bar for each month, so both sides of the
    result can be compared at a glance.

    Bars grow from the baseline the first time and resize to new values afterwards. The
    month under the mouse lights up, the others fade, and a box shows its details.
    Clicking a month emits ``clicked`` with its index.
    """

    clicked = Signal(int)

    TOP = 8.0  # geometry
    GROUP_GAP_RATIO = 0.3  # geometry

    def __init__(
        self, theme: Theme, format_axis: Callable[[float], str], parent: QWidget | None = None
    ) -> None:
        super().__init__(theme, format_axis, parent)
        self._groups: list[BarGroup] = []
        # Where each bar begins the transition, in the order of ``_groups``.
        self._previous: list[tuple[float, float]] = []
        self.setMinimumHeight(Chart.BAR_MIN_HEIGHT)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(*Chart.BAR_SIZE)

    def set_groups(self, groups: list[BarGroup]) -> None:
        if groups == self._groups:
            return
        values = self.values_at(self.progress)
        shown = dict(zip((g.identity for g in self._groups), values, strict=True))
        # A month on screen resizes from where it is; a new one grows from the baseline.
        self._previous = starting_values(shown, [g.identity for g in groups], (0.0, 0.0))
        self._groups = groups
        self.hover_index = None
        self._start_transition()

    def click_signal(self) -> SignalInstance:
        return self.clicked

    def groups(self) -> list[BarGroup]:
        return self._groups

    def columns(self) -> Sequence[BarGroup]:
        return self._groups

    def values_at(self, progress: float) -> list[tuple[float, float]]:
        """The (income, expenses) heights on screen at ``progress``, never below zero."""
        targets = [(max(g.income, 0.0), max(g.expenses, 0.0)) for g in self._groups]
        if len(self._previous) != len(targets):
            return targets
        return [
            (lerp(begin[0], end[0], progress), lerp(begin[1], end[1], progress))
            for begin, end in zip(self._previous, targets, strict=True)
        ]

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        values = self.values_at(self.progress)
        top, baseline = self.TOP, self.height() - self.BOTTOM
        room = baseline - top
        axis = value_axis(0.0, max([v for pair in values for v in pair] + [0.0]))
        largest = axis[-1] or 1.0
        self.paint_guides(painter, [(baseline - room * v / largest, v) for v in axis])

        for index, (slot, group, pair) in enumerate(
            zip(self.slots(), self._groups, values, strict=True)
        ):
            faded = self.hover_index is not None and index != self.hover_index
            inner = slot.width() * (1 - self.GROUP_GAP_RATIO)
            bar_width = min((inner - Chart.BAR_PAIR_GAP) / 2, Chart.BAR_MAX_WIDTH)
            left = slot.center().x() - bar_width - Chart.BAR_PAIR_GAP / 2
            for offset, value, color in (
                (0.0, pair[0], self._theme.income),
                (bar_width + Chart.BAR_PAIR_GAP, pair[1], self._theme.expense),
            ):
                if value <= 0:
                    continue
                height = max(room * value / largest, 2.0)
                rect = QRectF(left + offset, baseline - height, bar_width, height)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(with_alpha(color, Opacity.FADED if faded else Opacity.BAR))
                painter.drawPath(rounded_bar_path(rect, Radius.S, round_top=True))
            self.paint_label(painter, slot, group.label, group.selected)
        self.paint_baseline(painter, baseline)
        self.paint_hover(painter)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        index = self.clicked_index(event)
        if index is not None:
            self.clicked.emit(index)


def flow_bar_groups(
    flow: list[MonthFlow], hidden: bool, selected: Month | None = None
) -> list[BarGroup]:
    """The income and expense bars of each month, with ``selected`` highlighted; its
    tooltip without the amounts when they are hidden."""
    return [
        BarGroup(
            month.month.short_name,
            month.income.cents,
            month.expenses.cents,
            format_month(month.month),
            (
                _("Ingresos {amount}").format(amount=amount_text(month.income, hidden)),
                _("Gastos {amount}").format(amount=amount_text(month.expenses, hidden)),
                _("Ahorro {amount}").format(amount=amount_text(month.savings, hidden)),
            ),
            selected=month.month == selected,
            key=month.month,
        )
        for month in flow
    ]
