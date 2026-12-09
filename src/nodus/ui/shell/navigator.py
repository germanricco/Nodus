"""Which page the window shows, how each one is built, and the way back."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QStackedWidget

from nodus.models.period import Month
from nodus.services.container import Services
from nodus.ui.event_bus import EventBus
from nodus.ui.navigation import DetailId, PageId, RecordLink, TransactionFocus
from nodus.ui.pages.base.detail_page import DetailPage
from nodus.ui.pages.base.page import Page
from nodus.ui.pages.budgets_page import BudgetsPage
from nodus.ui.pages.transactions_page import TransactionsPage
from nodus.ui.shell.history import NavigationHistory, Place
from nodus.ui.shell.page_registry import DETAIL_OF_LIST, DETAIL_TYPES, PAGE_TYPES
from nodus.ui.shortcuts import SEARCH, with_keys
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.cross_fade import cross_fade


class Navigator(QObject):
    """The pages of the window, in ``stack``: each one built, wired and filled the first
    time it is shown, so opening the window pays for Inicio only.

    What a page asks to see (another page, a record, the movements of a month) it gets
    here. What it asks of the window instead (a new transaction, the tour, Ayuda) goes
    to ``requests``, by the name of its signal. ``shown`` says which page of the sidebar
    is in view: a detail counts as its list."""

    shown = Signal(object)  # PageId

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        theme_manager: ThemeManager,
        requests: dict[str, Callable[..., object]],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._services = services
        self._event_bus = event_bus
        self._theme_manager = theme_manager
        self._requests = requests
        self.stack = QStackedWidget()
        self.stack.setObjectName("PageStack")
        self._pages: dict[PageId, Page] = {}
        self._details: dict[DetailId, DetailPage] = {}
        self._history = NavigationHistory()

    @property
    def current_page(self) -> Page:
        page = self.stack.currentWidget()
        assert isinstance(page, Page)  # the stack holds only pages
        return page

    @property
    def current_page_id(self) -> PageId:
        """The sidebar's page of what is shown; a detail counts as its list."""
        shown = self.stack.currentWidget()
        for page_id, page in self._pages.items():
            if page is shown:
                return page_id
        return next(d.list_page for d, page in self._details.items() if page is shown)

    def refresh_current(self) -> None:
        """Refreshes the page in view, when it is shown (``Page.request_refresh``)."""
        page = self.stack.currentWidget()
        if isinstance(page, Page):
            page.request_refresh()

    def page(self, page_id: PageId) -> Page:
        """The page ``page_id``, built, wired and filled the first time it is asked for."""
        if page_id not in self._pages:
            page = self._build_page(page_id)
            self._pages[page_id] = page
            self.stack.addWidget(page)
            page.refresh()
        return self._pages[page_id]

    def _build_page(self, page_id: PageId) -> Page:
        """A new page ``page_id`` (``PAGE_TYPES``) with its requests connected."""
        page = PAGE_TYPES[page_id](self._services, self._event_bus, self._theme_manager)
        search = page.search_input
        if search is not None:
            what = search.toolTip() or search.placeholderText().rstrip("…")
            search.setToolTip(with_keys(what, SEARCH.label))
        detail = DETAIL_OF_LIST.get(page_id)
        requested = getattr(page, "detail_requested", None)  # a list page's
        if detail is not None and requested is not None:
            requested.connect(partial(self.show_detail, detail))
        self._connect_requests(page)
        return page

    def _connect_requests(self, page: Page) -> None:
        """Connects what a page may ask for, by the name of its signal: every page that
        has one asks for the same thing."""
        slots: dict[str, Callable[..., object]] = {
            "navigate_requested": self.show_page,
            "transactions_requested": self.show_transactions,
            "budgets_requested": self.show_budgets,
            "record_requested": self.open_record,
            **self._requests,
        }
        for name, slot in slots.items():
            signal = getattr(page, name, None)
            if signal is not None:
                signal.connect(slot)

    def open_record(self, link: RecordLink) -> None:
        """The page of the record a click led to."""
        self.show_detail(link.detail, link.item_id)

    def show_page(self, page_id: PageId) -> None:
        built = page_id in self._pages
        page = self.page(page_id)
        if built:  # a page just built was filled already
            page.refresh()
        if page is not self.stack.currentWidget():
            cross_fade(self.stack, partial(self.stack.setCurrentWidget, page))
        self._history.visit(Place(page_id))
        self.shown.emit(page_id)

    def detail(self, detail_id: DetailId) -> DetailPage:
        """The detail page ``detail_id``, built and wired the first time it is asked for."""
        if detail_id not in self._details:
            services, bus, theme = self._services, self._event_bus, self._theme_manager
            detail = DETAIL_TYPES[detail_id](services, bus, theme)
            detail.back_requested.connect(partial(self.show_page, detail_id.list_page))
            self._connect_requests(detail)
            self._details[detail_id] = detail
            self.stack.addWidget(detail)
        return self._details[detail_id]

    def show_detail(self, detail_id: DetailId, item_id: int) -> None:
        """Opens the page about one item, with its list page selected in the sidebar."""
        page = self.detail(detail_id)

        def change() -> None:  # the item too: the page may be in view already
            page.show_item(item_id)
            self.stack.setCurrentWidget(page)

        cross_fade(self.stack, change)
        self._history.visit(Place(detail_id, item_id))
        self.shown.emit(detail_id.list_page)
        page.setFocus()

    def go_back(self) -> None:
        """The page shown before this one (Alt+←)."""
        self._go_to(self._history.back())

    def go_forward(self) -> None:
        """The page gone back from (Alt+→)."""
        self._go_to(self._history.forward())

    def _go_to(self, place: Place | None) -> None:
        if place is None:
            return
        with self._history.moving():
            if isinstance(place.page, DetailId) and place.item_id is not None:
                self.show_detail(place.page, place.item_id)
            elif isinstance(place.page, PageId):
                self.show_page(place.page)

    def focus_search(self) -> None:
        """Ctrl+F: the search of the page, or of Transacciones where the page has none,
        ready to type in."""
        search = self.current_page.search_input
        if search is None or not search.isVisibleTo(self.current_page):
            self.show_page(PageId.TRANSACTIONS)
            search = self.current_page.search_input
        if search is not None:
            search.setFocus(Qt.FocusReason.ShortcutFocusReason)
            search.selectAll()

    def show_transactions(self, focus: TransactionFocus) -> None:
        """Opens the transactions page on what ``focus`` asks for."""
        page = self.page(PageId.TRANSACTIONS)
        assert isinstance(page, TransactionsPage)
        page.focus(focus)
        self.show_page(PageId.TRANSACTIONS)

    def show_budgets(self, month: Month) -> None:
        """Opens the budgets page on ``month``."""
        page = self.page(PageId.BUDGETS)
        assert isinstance(page, BudgetsPage)
        page.show_month(month)
        self.show_page(PageId.BUDGETS)
