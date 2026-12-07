"""Noticing that the day changed while Nodus is open."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

LOOK_EVERY = timedelta(minutes=1)


class DayWatcher(QObject):
    """Says (``changed``) when ``today`` gives another day than it gave last: Nodus
    starts with Windows and may stay open for days, and what is due, overdue or in the
    current month moves with the day.

    It looks once a minute instead of waiting for midnight, so a computer asleep at
    midnight, or a clock moved by hand, is noticed all the same."""

    changed = Signal()

    def __init__(self, today: Callable[[], date], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._today = today
        self._day = today()
        self._timer = QTimer(self)
        self._timer.setInterval(int(LOOK_EVERY.total_seconds() * 1000))
        self._timer.timeout.connect(self.look)
        self._timer.start()

    def look(self) -> None:
        """Compares the day with the one seen last, and says so when it moved."""
        day = self._today()
        if day != self._day:
            self._day = day
            self.changed.emit()
