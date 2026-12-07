"""The bell: the notices, their count, and what a click on one does."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QDialog, QWidget

from nodus.services.app.notification_service import Notice
from nodus.ui.dialogs.news_dialog import NewsDialog
from nodus.ui.shell.notices import NOTICES, NoticeHost
from nodus.ui.shell.notification_panel import NotificationPanel


class NotificationCenter(QObject):
    """The notices of the bell, in ``panel`` below ``anchor``. The count (``set_count``)
    shows only what the user has not opened yet. What a notice does when clicked or put
    away is its row in ``NOTICES``, done through ``host``: the window."""

    def __init__(
        self,
        host: NoticeHost,
        set_count: Callable[[int], None],
        anchor: QWidget,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._host = host
        self._set_count = set_count
        self._anchor = anchor
        self.panel = NotificationPanel(host.window())
        self.panel.action_requested.connect(self._act)
        self.panel.dismiss_requested.connect(self._dismiss)
        self.panel.news_requested.connect(self._show_release_news)

    def notices(self) -> list[Notice]:
        services = self._host.services
        return services.notifications.notices(services.clock.today())

    def refresh(self) -> None:
        """Updates the count on the bell, and the panel if it is open."""
        notices = self.notices()
        self._set_count(sum(1 for notice in notices if not notice.seen))
        if self.panel.isVisible():
            self.panel.set_notices(notices)

    def open(self) -> None:
        self.panel.set_notices(self.notices())
        self.panel.open_below(self._anchor)

    def _act(self, notice: Notice) -> None:
        """Opening a notice marks it seen and leads where its problem shows (``NOTICES``);
        the bell is refreshed once, after both."""
        self._host.services.notifications.mark_seen(notice)
        NOTICES[notice.kind].open(self._host, notice)
        self.refresh()

    def _dismiss(self, notice: Notice) -> None:
        """Puts the notice away as its kind does; a kind that cannot be is left alone."""
        dismiss = NOTICES[notice.kind].dismiss
        if dismiss is not None:
            dismiss(self._host, notice)
            self.refresh()

    def _show_release_news(self, _notice: Notice) -> None:
        release = self._host.release
        if release is None:
            return
        dialog = NewsDialog.for_release(release, parent=self._host.window())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._host.start_update(release)
