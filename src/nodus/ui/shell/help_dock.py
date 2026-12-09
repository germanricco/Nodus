"""Ayuda beside the page, and the room it takes from the sidebar."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QRect, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QScrollArea

from nodus.ui.navigation import PageId
from nodus.ui.pages.base.page import Page
from nodus.ui.shell.help_panel import HelpPanel
from nodus.ui.shell.sidebar import Sidebar
from nodus.ui.text.help_texts import HelpTopic, topic_for_page
from nodus.ui.theme.theme_manager import ThemeManager
from nodus.ui.widgets.cross_fade import cross_fade


class HelpDock(QObject):
    """Ayuda (``HelpPanel``) at the right of the window, built the first time it opens.

    While it is open, the sidebar folds if the page shown would be cut: a page that
    never scrolls sideways and needs more width than it has. Closing Ayuda unfolds it
    again. A sidebar the user folds or unfolds while Ayuda is open stays as the user
    left it."""

    page_requested = Signal(object)  # PageId
    tour_requested = Signal()  # once Ayuda has made way for it
    closed = Signal()

    def __init__(
        self,
        theme_manager: ThemeManager,
        layout: QHBoxLayout,
        sidebar: Sidebar,
        current_page: Callable[[], Page],
        current_page_id: Callable[[], PageId],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme_manager = theme_manager
        self._layout = layout
        self._sidebar = sidebar
        self._current_page = current_page
        self._current_page_id = current_page_id
        self._panel: HelpPanel | None = None
        self._folded_for_help = False  # the sidebar folded to make room for Ayuda
        self._sidebar_by_hand = False  # folded or unfolded by the user while Ayuda is open
        sidebar.collapse_button.clicked.connect(self._sidebar_moved_by_hand)

    @property
    def panel(self) -> HelpPanel:
        """Ayuda, beside the page; built and wired the first time it is asked for."""
        if self._panel is None:
            panel = HelpPanel(self._theme_manager)
            panel.hide()
            panel.set_transition(self._fade_beside_sidebar)
            self._layout.addWidget(panel)
            panel.page_requested.connect(self.page_requested)
            panel.spotlight_changed.connect(self._sidebar.spotlight)
            panel.tour_requested.connect(self._make_way_for_tour)
            # First the window takes the focus back, then the sidebar unfolds.
            panel.closed.connect(self.closed)
            panel.closed.connect(self._unfold_after_help)
            self._panel = panel
        return self._panel

    def toggle(self) -> None:
        """Opens Ayuda, or closes it when open."""
        if self.panel.isVisible():
            self.panel.close_panel()
        else:
            self.show()

    def show(self, topic: HelpTopic | None = None) -> None:
        """Opens Ayuda on ``topic``, or on the topic of the page shown: the help about
        where the user is, with that page lit up in the sidebar."""
        panel = self.panel
        topic = topic or topic_for_page(self._current_page_id())

        def open_on_topic() -> None:
            panel.search_input.clear()
            if topic is None:
                panel.show_index()
            else:
                panel.show_topic(topic)
            panel.show()

        self._fade_beside_sidebar(open_on_topic)
        panel.setFocus()
        self.make_room_soon()

    def _fade_beside_sidebar(self, change: Callable[[], object]) -> None:
        """Fades in what ``change`` does to the page and Ayuda. The sidebar is left out:
        it does not change, or it moves on its own when Ayuda makes room."""
        body = self._layout.parentWidget()
        if body is None:
            change()
            return
        left = self._sidebar.geometry().right() + 1
        cross_fade(body, change, QRect(left, 0, body.width() - left, body.height()))

    def make_room_soon(self) -> None:
        """Once the page has taken the width left beside Ayuda: see ``_make_room``."""
        QTimer.singleShot(0, self, self._make_room)

    def _make_room(self) -> None:
        panel = self._panel
        if panel is None or not panel.isVisible() or self._sidebar.is_collapsed:
            return
        if self._sidebar_by_hand:  # the user's choice wins until Ayuda closes
            return
        self._layout.activate()  # the page takes its width now, not later
        if self._page_is_cut():
            self._sidebar.set_collapsed(True)
            self._folded_for_help = True

    def _page_is_cut(self) -> bool:
        return any(
            (content := area.widget()) is not None
            and area.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            and content.minimumSizeHint().width() > area.viewport().width()
            for area in self._current_page().findChildren(QScrollArea)
        )

    def _unfold_after_help(self) -> None:
        if self._folded_for_help:
            self._sidebar.set_collapsed(False)
        self._folded_for_help = self._sidebar_by_hand = False

    def _sidebar_moved_by_hand(self) -> None:
        self._folded_for_help = False
        if self._panel is not None and self._panel.isVisible():
            self._sidebar_by_hand = True

    def _make_way_for_tour(self) -> None:
        """The tour points at the whole window, so Ayuda makes way."""
        self.panel.close_panel()
        self.tour_requested.emit()
