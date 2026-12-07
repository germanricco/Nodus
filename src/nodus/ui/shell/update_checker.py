"""Looking for a new version of Nodus, and installing it."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication, QWidget

from nodus.services.external.update_service import (
    RETRY_AFTER_FAILURE,
    Release,
    UpdateCheck,
    UpdateService,
)
from nodus.ui.background import BackgroundCall
from nodus.ui.browser import open_url
from nodus.ui.dialogs.update_dialog import UpdateDialog
from nodus.ui.restart import restart


class UpdateChecker(QObject):
    """Looks for a new version in the background, one check at a time, and again later on
    its own (``UpdateCheck.next_in``): soon after a failure, as when GitHub limits a
    connection shared by many, and every few hours while Nodus stays open.

    ``check`` asks for the latest version and ``enabled`` says whether the user wants it
    asked; ``finished`` says what each check found, or that it failed."""

    finished = Signal(object)  # UpdateCheck

    def __init__(
        self,
        check: Callable[[], UpdateCheck],
        enabled: Callable[[], bool],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._check = check
        self._enabled = enabled
        self._running = False

    def check(self) -> None:
        """Looks now, unless the user turned it off or a check is already out."""
        if not self._enabled() or self._running:
            return
        self._running = True
        call = BackgroundCall(self._check, parent=self)
        call.done.connect(self._done)
        # Something nobody expected went wrong (it is in the log): try again later too.
        call.failed.connect(lambda: self._done(UpdateCheck(retry_in=RETRY_AFTER_FAILURE)))
        call.start()

    def _done(self, check: UpdateCheck) -> None:
        self._running = False
        milliseconds = int(check.next_in.total_seconds() * 1000)
        QTimer.singleShot(milliseconds, self, self.check)
        self.finished.emit(check)


def start_update(release: Release, updates: UpdateService, parent: QWidget) -> None:
    """Downloads and installs ``release``, then closes Nodus for the installer, which
    opens it again, or restarts it over the new AppImage. Run from the source code, or
    without an installer attached, the release page opens instead."""
    if not updates.can_install(release):
        open_url(release.url)
        return
    dialog = UpdateDialog(updates, release, parent=parent)
    dialog.exec()
    if not dialog.installing:
        return
    if updates.reopens_by_itself:
        QApplication.quit()
    else:
        restart()
