"""Application-wide notifications about data changes."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Signal, SignalInstance

# What ``after_changes`` holds while ``emit_together`` is emitting, None otherwise.
_pending: list[Callable[[], None]] | None = None


def emit_together(*signals: SignalInstance) -> None:
    """Emits the signals of one change, each heard by all its listeners at once; whatever
    a listener sends to ``after_changes`` runs once, when the last one is out. Saving a
    movement with a new tag changes movements and tags, and the screen is rebuilt once,
    not once per signal. Nested, the outermost one runs them."""
    global _pending
    outermost = _pending is None
    if outermost:
        _pending = []
    try:
        for signal in signals:
            signal.emit()
    finally:
        if outermost:
            held, _pending = _pending, None
            for callback in held or []:
                callback()


def after_changes(callback: Callable[[], None]) -> None:
    """Runs ``callback`` now, or once at the end of the ``emit_together`` under way."""
    if _pending is None:
        callback()
    elif callback not in _pending:
        _pending.append(callback)


class EventBus(QObject):
    """Tells every screen when stored data changed, so each refreshes itself.

    Whoever saves a change (usually a dialog) emits the matching signal; pages and widgets
    that show that data connect to it. No screen needs to know which others exist.
    """

    accounts_changed = Signal()
    categories_changed = Signal()
    transactions_changed = Signal()
    exchange_rates_changed = Signal()
    recurring_changed = Signal()
    budgets_changed = Signal()
    payees_changed = Signal()
    tags_changed = Signal()
    goals_changed = Signal()
    backups_changed = Signal()
    amounts_hidden_changed = Signal(bool)
    day_changed = Signal()  # Nodus stayed open into another day
    # The currency totals are converted to (the net worth's) changed.
    net_worth_currency_changed = Signal()

    def data_signals(self) -> list[SignalInstance]:
        """Every signal about stored data, for a change that may touch any of it."""
        return [
            self.accounts_changed,
            self.categories_changed,
            self.transactions_changed,
            self.exchange_rates_changed,
            self.recurring_changed,
            self.budgets_changed,
            self.payees_changed,
            self.tags_changed,
            self.goals_changed,
            self.backups_changed,
        ]

    def emit_all(self) -> None:
        """Announces that everything may have changed, as after restoring a backup."""
        emit_together(*self.data_signals())
