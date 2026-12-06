"""The day and time Nodus decides by."""

from __future__ import annotations

from datetime import date, datetime


class Clock:
    """The system's day and time. Every part of Nodus asks this clock instead of the
    system, so the day is the same everywhere and a test can stop it on a day."""

    def today(self) -> date:
        return date.today()

    def now(self) -> datetime:
        return datetime.now()
