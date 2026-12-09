"""Transactions section: every movement of a month, with filters."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLineEdit, QWidget

from nodus.i18n import N_, _
from nodus.models.transaction import TransactionType
from nodus.models.transaction_filter import TransactionFilter
from nodus.services.container import Services
from nodus.ui.dialogs.export import export_filename, export_transactions
from nodus.ui.event_bus import EventBus
from nodus.ui.navigation import PageId, TransactionFocus
from nodus.ui.pages.base.page import Page
from nodus.ui.pages.base.transaction_list_view import TransactionListView
from nodus.ui.period_selector import PeriodSelector
from nodus.ui.theme.design import Layout, Space
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.flow_layout import FlowLayout
from nodus.ui.widgets.inputs.combo_box import ComboBox
from nodus.ui.widgets.inputs.selectors import (
    AccountComboBox,
    CategoryComboBox,
    PayeeComboBox,
    TagComboBox,
)
from nodus.ui.widgets.style import secondary_button, set_style_property

# Type filter: label -> (transaction type, is_transfer, refund_linked) criteria, in the
# combo's order; the labels are translated where the combo shows them.
TYPE_FILTERS = {
    N_("Tipo"): (None, None, None),
    N_("Gastos"): (TransactionType.EXPENSE, False, None),
    N_("Ingresos"): (TransactionType.INCOME, False, None),
    N_("Transferencias"): (None, True, None),
    N_("Reembolsos"): (None, False, True),
}


class TransactionsPage(Page):
    """The movements of a period, newest first, narrowed by account, category, payee, tag,
    type or text, with what they add up to at the foot.

    The list itself (row menus, choosing several rows) is a ``TransactionListView``. Each
    list filter ends with «Editar», which asks for the page that manages that list.
    """

    navigate_requested = Signal(object)  # PageId
    record_requested = Signal(object)  # RecordLink
    new_transaction_requested = Signal()

    def __init__(
        self, services: Services, event_bus: EventBus, theme_manager: ThemeManager
    ) -> None:
        super().__init__(PageId.TRANSACTIONS.label)
        self._services = services
        self._event_bus = event_bus
        self._theme_manager = theme_manager

        # The period goes in the header, as on the dashboard, to leave the row to the filters.
        self.period_selector = PeriodSelector(self._services.clock.today)
        self.add_header_filter(self.period_selector)
        self.export_button = self.add_header_button(_("Exportar"))
        self.export_button.setToolTip(_("Guarda en un archivo CSV los movimientos que se ven"))
        self.export_button.clicked.connect(self.export_shown)
        self._add_filters()
        self._add_list(services, event_bus, theme_manager)
        self.period_selector.period_changed.connect(self.reload)
        self.account_filter.currentIndexChanged.connect(self.reload)
        self.category_filter.currentIndexChanged.connect(self.reload)
        self.payee_filter.currentIndexChanged.connect(self.reload)
        self.tag_filter.currentIndexChanged.connect(self.reload)
        self.type_filter.currentIndexChanged.connect(self.reload)
        self.search_input.textChanged.connect(self.reload)

    def _add_filters(self) -> None:
        """The lists that narrow the movements, the search and «Limpiar filtros»."""
        self.account_filter = AccountComboBox()
        self.category_filter = CategoryComboBox()
        self.payee_filter = PayeeComboBox()
        self.tag_filter = TagComboBox()
        for combo, page_id in (
            (self.account_filter, PageId.ACCOUNTS),
            (self.category_filter, PageId.CATEGORIES),
            (self.payee_filter, PageId.PAYEES),
            (self.tag_filter, PageId.TAGS),
        ):
            combo.enable_manage_item()
            combo.manage_requested.connect(partial(self.navigate_requested.emit, page_id))
        self.type_filter = ComboBox()
        self.type_filter.addItems([_(label) for label in TYPE_FILTERS])
        self.search_input: QLineEdit = QLineEdit()
        self.search_input.setPlaceholderText(_("Buscar…"))
        self.search_input.setToolTip(
            _("Busca en la nota y en los nombres del beneficiario y las etiquetas")
        )
        self.search_input.setMinimumWidth(Layout.SEARCH_MIN_WIDTH)
        self.search_input.setClearButtonEnabled(True)
        self.clear_filters_button = secondary_button(_("Limpiar filtros"), self.clear_filters)
        # In lines, so a narrow window wraps them instead of squeezing every list.
        filters_row = QWidget()
        filters = FlowLayout(filters_row, h_spacing=Space.S, v_spacing=Space.S)
        for filter_combo in self._filter_combos():
            filter_combo.narrow_to_label()
            filters.addWidget(filter_combo)
        filters.add_growing(self.search_input)
        filters.addWidget(self.clear_filters_button)
        self.content_layout.addWidget(filters_row)

    def _add_list(
        self, services: Services, event_bus: EventBus, theme_manager: ThemeManager
    ) -> None:
        self.list_view = TransactionListView(services, event_bus, theme_manager, self, by_day=True)
        self.list_view.record_requested.connect(self.record_requested)
        self.content_layout.addWidget(self.list_view, stretch=1)
        # The list's parts, at hand as the page's own.
        view = self.list_view
        self.model, self.table, self.empty_state = view.model, view.table, view.empty_state
        self.summary_label, self.selection_bar = view.summary_label, view.selection_bar
        self.edit_button, self.delete_button = view.edit_button, view.delete_button
        self.row_actions, self.selected_items = view.row_actions, view.selected_items
        self.delete_selected = view.delete_selected

    def refresh(self) -> None:
        """Reloads the filter choices (keeping the selection) and then the movements."""
        self._load_filter_choices()
        self.reload()

    def _load_filter_choices(self) -> None:
        self.account_filter.set_accounts(
            self._services.accounts.list_accounts(include_archived=True), _("Cuenta")
        )
        categories = self._services.categories
        self.category_filter.set_categories(
            [
                (_("Gastos"), categories.category_tree(TransactionType.EXPENSE)),
                (_("Ingresos"), categories.category_tree(TransactionType.INCOME)),
            ],
            _("Categoría"),
        )
        self.payee_filter.set_payees(self._services.payees.list_payees(), _("Beneficiario"))
        self.tag_filter.set_tags(self._services.tags.list_tags(), _("Etiqueta"))

    def reload(self) -> None:
        """Lists the movements matching the current filters."""
        self.list_view.show_matching(self.current_filter(), self._caption())
        if self._has_filters():
            self.empty_state.set_message(
                _("Sin transacciones con estos filtros."), _("Limpiar filtros"), self.clear_filters
            )
        else:
            self.empty_state.set_message(
                _("Sin transacciones en este período."),
                _("Agregar transacción"),
                self.new_transaction_requested.emit,
            )
        self.clear_filters_button.setEnabled(self._has_filters())
        for combo in self._filter_combos():
            set_style_property(combo, "filter", "active" if combo.currentIndex() > 0 else "idle")

    def clear_filters(self) -> None:
        """Back to every movement of the period shown; the period itself is kept."""
        self._reset_filters()
        self.reload()

    def focus(self, focus: TransactionFocus) -> None:
        """Shows the period of ``focus`` with only its account, category, payee or tag
        filtered, as other pages ask for.

        Does not reload: the caller shows the page, which refreshes it.
        """
        self._load_filter_choices()
        self._reset_filters()
        self.period_selector.blockSignals(True)
        self.period_selector.set_period(focus.period)
        self.period_selector.blockSignals(False)
        for combo, item_id in (
            (self.account_filter, focus.account_id),
            (self.category_filter, focus.category_id),
            (self.payee_filter, focus.payee_id),
            (self.tag_filter, focus.tag_id),
        ):
            if item_id is not None:
                combo.blockSignals(True)
                combo.select(item_id)
                combo.blockSignals(False)

    def _filter_combos(self) -> tuple[ComboBox, ...]:
        return (
            self.account_filter,
            self.category_filter,
            self.payee_filter,
            self.tag_filter,
            self.type_filter,
        )

    def _reset_filters(self) -> None:
        inputs = (*self._filter_combos(), self.search_input)
        for widget in inputs:  # one reload at the end instead of one per filter
            widget.blockSignals(True)
        for combo in self._filter_combos():
            combo.setCurrentIndex(0)
        self.search_input.clear()
        for widget in inputs:
            widget.blockSignals(False)

    def export_shown(self) -> None:
        """Exports what the table shows: the period with its filters."""
        export_transactions(
            self.window(),
            self._services,
            self._services.transactions.list_transactions(self.current_filter()),
            export_filename(self.period_selector.period()),
            button=self.export_button,
        )

    def _caption(self) -> str:
        """What the list shows, leading its summary: the filters chosen and the
        period, such as "Ocio · Noviembre 2026"."""
        names = [
            combo.currentText().strip()
            for combo in self._filter_combos()
            if combo.currentIndex() > 0
        ]
        text = self.search_input.text().strip()
        if text:
            names.append(_("«{text}»").format(text=text))
        return " · ".join([*names, self.period_selector.period().label()])

    def _has_filters(self) -> bool:
        has_choice = any(combo.currentIndex() > 0 for combo in self._filter_combos())
        return has_choice or bool(self.search_input.text())

    def current_filter(self) -> TransactionFilter:
        period = self.period_selector.period()
        criteria = list(TYPE_FILTERS.values())[self.type_filter.currentIndex()]
        transaction_type, is_transfer, refund_linked = criteria
        return TransactionFilter(
            start=period.start,
            end=period.end,
            account_id=self.account_filter.current_id(),
            category_id=self.category_filter.current_id(),
            payee_id=self.payee_filter.current_id(),
            tag_id=self.tag_filter.current_id(),
            type=transaction_type,
            is_transfer=is_transfer,
            refund_linked=refund_linked,
            text=self.search_input.text().strip() or None,
        )
