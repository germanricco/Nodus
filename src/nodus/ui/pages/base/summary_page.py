"""A page listing named items (payees, tags) with how many movements each had in a period
and their net total, searchable and sortable, with the actions to create, edit, merge and
delete them."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Generic, Protocol, TypeVar

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPersistentModelIndex,
    QSortFilterProxyModel,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QLineEdit

from nodus.i18n import N_, _
from nodus.models.names import normalize_name
from nodus.models.period import Month, Period
from nodus.services.conversion import PeriodTotals
from nodus.services.sorting import name_sort_key
from nodus.ui.navigation import TransactionFocus
from nodus.ui.pages.base.page import Page
from nodus.ui.period_selector import PeriodSelector
from nodus.ui.text.formatting import amount_text
from nodus.ui.text.labels import unconverted_note
from nodus.ui.theme.design import Layout, Space
from nodus.ui.theme.theme import Theme
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.card import Card
from nodus.ui.widgets.empty_state import EmptyState
from nodus.ui.widgets.style import RIGHT_ALIGNED
from nodus.ui.widgets.tables.row_actions import Effect, RowAction
from nodus.ui.widgets.tables.selectable_table import SelectableTable
from nodus.ui.widgets.tables.selection_bar import SelectionBar
from nodus.ui.widgets.tables.table import (
    DELETE_KEY_HINT,
    bind_delete_key,
    drop_columns_when_narrow,
)

# The first three columns of every summary table; subclasses may add more after them.
NAME, COUNT, TOTAL = range(3)

# The value each column sorts by, so numbers sort as numbers and names ignore accents.
SORT_ROLE = Qt.ItemDataRole.UserRole

_ModelIndex = QModelIndex | QPersistentModelIndex


class Summary(Protocol):
    """What a row needs: its movements in the period, counted and added up in pesos, and
    how many it has over its whole history."""

    @property
    def count(self) -> int: ...
    @property
    def totals(self) -> PeriodTotals: ...
    @property
    def latest_on(self) -> date | None: ...


S = TypeVar("S", bound=Summary)


# A row with nothing in the period but movements in others says so, so a tag just put
# on an older movement does not read as unused.
ONLY_ELSEWHERE_HINT = N_("Sus movimientos son de otros períodos. Ábrelo para ver toda su historia.")


def only_elsewhere(summary: Summary) -> bool:
    """Whether ``summary`` has movements, none of them in the period shown."""
    return summary.totals.count == 0 and summary.count > 0


class SummaryTableModel(QAbstractTableModel, Generic[S]):
    """Name, movements and net total in the period of each summary, totals colored with
    the theme.

    Subclasses give the name and may add columns through ``extra_text``, ``extra_sort``
    and ``decoration``.
    """

    TITLES = [N_("Nombre"), N_("Movimientos"), N_("Total")]

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self._summaries: list[S] = []
        self._theme = theme
        self._hidden = False

    def name(self, summary: S) -> str:
        raise NotImplementedError

    def extra_text(self, summary: S, column: int) -> str:
        raise NotImplementedError

    def extra_sort(self, summary: S, column: int) -> object:
        raise NotImplementedError

    def decoration(self, summary: S, column: int) -> object:
        return None

    def set_summaries(self, summaries: list[S], hidden: bool = False) -> None:
        """The rows; with ``hidden``, the totals show only their currency."""
        self.beginResetModel()
        self._summaries = summaries
        self._hidden = hidden
        self.endResetModel()

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        if self._summaries:
            last = len(self._summaries) - 1
            # Every column: amounts and drawn icons both take the theme's colors.
            self.dataChanged.emit(self.index(0, 0), self.index(last, self.columnCount() - 1))

    def summary(self, row: int) -> S:
        return self._summaries[row]

    def rowCount(self, parent: _ModelIndex = QModelIndex()) -> int:  # noqa: B008, N802
        return 0 if parent.isValid() else len(self._summaries)

    def columnCount(self, parent: _ModelIndex = QModelIndex()) -> int:  # noqa: B008, N802
        return 0 if parent.isValid() else len(self.TITLES)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0) -> object:  # noqa: N802
        if orientation is Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return _(self.TITLES[section])
        if orientation is Qt.Orientation.Horizontal and role == Qt.ItemDataRole.ToolTipRole:
            return _("Ordenar por {column}").format(column=_(self.TITLES[section]).lower())
        if role == Qt.ItemDataRole.TextAlignmentRole and section in (COUNT, TOTAL):
            return RIGHT_ALIGNED
        return None

    def data(self, index: _ModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        summary = self._summaries[index.row()]
        column = index.column()
        if role == Qt.ItemDataRole.DisplayRole:
            return self._text(summary, column)
        if role == SORT_ROLE:
            return self._sort_value(summary, column)
        if role == Qt.ItemDataRole.DecorationRole:
            return self.decoration(summary, column)
        totals = summary.totals
        if role == Qt.ItemDataRole.ForegroundRole and column == TOTAL:
            return QColor(self._theme.amount_color(totals.net))
        if role == Qt.ItemDataRole.ToolTipRole and column == TOTAL and totals.unconverted:
            return unconverted_note(totals.unconverted)
        if column == COUNT and only_elsewhere(summary):
            if role == Qt.ItemDataRole.ForegroundRole:
                return QColor(self._theme.text_muted)
            if role == Qt.ItemDataRole.ToolTipRole:
                return _(ONLY_ELSEWHERE_HINT)
        if role == Qt.ItemDataRole.TextAlignmentRole and column in (COUNT, TOTAL):
            return RIGHT_ALIGNED
        return None

    def _text(self, summary: S, column: int) -> str:
        if column == NAME:
            return self.name(summary)
        if column == COUNT:
            if only_elsewhere(summary):
                return _("0 · {count} en total").format(count=summary.count)
            return str(summary.totals.count)
        if column == TOTAL:
            return amount_text(summary.totals.net, self._hidden) if summary.totals.count else "—"
        return self.extra_text(summary, column)

    def _sort_value(self, summary: S, column: int) -> object:
        if column == NAME:
            return name_sort_key(self.name(summary))
        if column == COUNT:
            return summary.totals.count
        if column == TOTAL:
            return summary.totals.net.cents
        return self.extra_sort(summary, column)


class SummaryPage(Page, Generic[S]):
    """Every item with its movements in a period, which starts on the current month as in
    Categorías, sortable by any column, with a search that ignores case and accents.
    Rows are chosen here, so a double click opens the item's page, as in Categorías; its
    «⋯» or a right click offers every action, and several rows can be chosen to merge or
    delete them.

    Subclasses load the summaries and carry out the actions.
    """

    transactions_requested = Signal(object)  # TransactionFocus
    detail_requested = Signal(int)  # item id

    def __init__(
        self,
        title: str,
        noun: str,
        texts: tuple[str, str],
        model: SummaryTableModel[S],
        theme_manager: ThemeManager,
        today: Callable[[], date],
        amounts_hidden: Callable[[], bool],
        chosen_word: str = N_("seleccionadas"),
    ) -> None:
        """``noun`` names one item ("beneficiario"); ``texts`` are what the empty table
        says when there are no items at all and when none matches the search;
        ``chosen_word`` agrees with the items in the selection bar ("seleccionados");
        ``amounts_hidden`` says whether the user hides amounts, read on each refresh."""
        super().__init__(title)
        self._amounts_hidden = amounts_hidden
        self._no_items_text, self._no_matches_text = texts
        self._noun = noun
        self._summaries: list[S] = []

        self.period_selector = PeriodSelector(today, Period.of_months(Month.of(today())))
        self.add_header_filter(self.period_selector)
        self.search_input: QLineEdit = QLineEdit()
        self.search_input.setPlaceholderText(_("Buscar {noun}…").format(noun=_(noun)))
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumWidth(Layout.SEARCH_WIDTH)
        self.add_header_filter(self.search_input)
        self.create_button = self.add_header_button(
            _("Agregar {noun}").format(noun=_(noun)), primary=True
        )
        self.selection_bar = SelectionBar(_(chosen_word))
        self.merge_button = self.selection_bar.add_action(_("Unir…"), self.merge_selected)
        self.merge_button.setToolTip(_("Deja uno solo y le pasa los movimientos de los demás"))
        self.delete_button = self.selection_bar.add_action(
            _("Eliminar"), self.delete_selected, destructive=True
        )
        self.delete_button.setToolTip(_(DELETE_KEY_HINT))
        self.set_selection_bar(self.selection_bar)

        self.model = model
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(SORT_ROLE)
        self.table = self._build_table()
        self.selection_bar.cleared.connect(self.table.clearSelection)
        self.empty_state = EmptyState()
        card = Card()
        card.body.setContentsMargins(Space.S, Space.S, Space.S, Space.S)
        card.body.addWidget(self.table)
        card.body.addWidget(self.empty_state, stretch=1)
        self.content_layout.addWidget(card, stretch=1)

        self.period_selector.period_changed.connect(lambda _period: self.refresh())
        self.search_input.textChanged.connect(self._show_matches)
        self.create_button.clicked.connect(self.create_item)
        theme_manager.theme_changed.connect(self.model.set_theme)

    # To implement

    def load_summaries(self, period: Period) -> list[S]:
        """Every item with its totals in ``period``."""
        raise NotImplementedError

    def item_id(self, summary: S) -> int:
        raise NotImplementedError

    def focus_of(self, summary: S) -> TransactionFocus:
        """The movements of ``summary``, which has at least one."""
        raise NotImplementedError

    def create_item(self) -> None:
        raise NotImplementedError

    def edit_item(self, summary: S) -> None:
        raise NotImplementedError

    def merge_items(self, summaries: list[S]) -> None:
        """One item joins another; several join the one the user keeps."""
        raise NotImplementedError

    def delete_items(self, summaries: list[S]) -> None:
        """Deletes ``summaries`` after the user confirms."""
        raise NotImplementedError

    # Shared

    def refresh(self) -> None:
        self._summaries = self.load_summaries(self.period_selector.period())
        self._show_matches()

    def summary_at(self, row: int) -> S:
        """The item of a table row, which may be sorted differently from the model."""
        return self.model.summary(self.proxy.mapToSource(self.proxy.index(row, 0)).row())

    def selected_summaries(self) -> list[S]:
        return [self.summary_at(row) for row in self.table.selected_rows()]

    def row_actions(self, row: int) -> list[RowAction]:
        """The menu of a row: its page, its movements, edit, merge and delete."""
        summary = self.summary_at(row)
        return [
            RowAction(
                _("Abrir"), lambda: self.open_detail(summary), default=True, effect=Effect.OPEN
            ),
            RowAction(
                _("Ver movimientos"),
                lambda: self.show_transactions(summary),
                "list",
                enabled=summary.count > 0,
                effect=Effect.OPEN,
            ),
            RowAction(_("Editar"), lambda: self.edit_item(summary), "pencil", effect=Effect.OPEN),
            RowAction(
                _("Unir con…"),
                lambda: self.merge_items([summary]),
                "merge",
                enabled=len(self._summaries) > 1,
                effect=Effect.OPEN,
            ),
            RowAction(
                _("Eliminar"),
                lambda: self.delete_items([summary]),
                "trash",
                destructive=True,
                effect=Effect.CONFIRMED,
            ),
        ]

    def open_detail(self, summary: S) -> None:
        self.detail_requested.emit(self.item_id(summary))

    def show_transactions(self, summary: S) -> None:
        if summary.count:
            self.transactions_requested.emit(self.focus_of(summary))

    def merge_selected(self) -> None:
        summaries = self.selected_summaries()
        if len(summaries) > 1:
            self.merge_items(summaries)

    def delete_selected(self) -> None:
        summaries = self.selected_summaries()
        if summaries:
            self.delete_items(summaries)

    def _show_matches(self) -> None:
        wanted = normalize_name(self.search_input.text())
        self.model.set_summaries(
            [s for s in self._summaries if wanted in normalize_name(self.model.name(s))],
            self._amounts_hidden(),
        )
        has_rows = self.model.rowCount() > 0
        self.table.setVisible(has_rows)
        if self._summaries:
            self.empty_state.set_message(
                _(self._no_matches_text), _("Borrar búsqueda"), self.search_input.clear
            )
        else:
            self.empty_state.set_message(
                _(self._no_items_text),
                _("Agregar {noun}").format(noun=_(self._noun)),
                self.create_item,
            )
        self.empty_state.setVisible(not has_rows)
        self._update_actions()

    def _build_table(self) -> SelectableTable:
        table = SelectableTable(self.proxy, NAME, self.row_actions)
        table.setSortingEnabled(True)
        table.sortByColumn(COUNT, Qt.SortOrder.DescendingOrder)
        # A narrow window drops the columns a page adds (Beneficiarios' usual category).
        extras = range(self.proxy.columnCount() - 1, TOTAL, -1)
        drop_columns_when_narrow(table, extras)
        bind_delete_key(table, self.delete_selected)
        table.selection_changed.connect(self._update_actions)
        return table

    def _update_actions(self) -> None:
        """With two or more rows chosen, the header becomes the selection bar."""
        count = len(self.table.selected_rows())
        self.show_selection_bar(count > 1)
        if count > 1:
            self.selection_bar.set_count(count)
