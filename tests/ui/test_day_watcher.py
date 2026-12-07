"""Nodus left open past midnight: the screen moves to the new day by itself."""

from datetime import datetime, timedelta

from factories import TODAY, StoppedClock, ars, charge_draft, services_for
from PySide6.QtWidgets import QLabel

from nodus.ui.navigation import PageId
from nodus.ui.shell.day_watcher import DayWatcher
from nodus.ui.shell.main_window import MainWindow
from nodus.ui.text.labels import due_label

TOMORROW = TODAY + timedelta(days=1)


def test_it_tells_once_the_day_changes(qtbot):
    days = [TODAY]
    watcher = DayWatcher(lambda: days[-1])

    with qtbot.assertNotEmitted(watcher.changed):
        watcher.look()
    days.append(TOMORROW)
    with qtbot.waitSignal(watcher.changed):
        watcher.look()
    with qtbot.assertNotEmitted(watcher.changed):
        watcher.look()  # the same new day: told already


def test_a_clock_moved_back_is_a_new_day_too(qtbot):
    """Someone fixes a clock that ran ahead: the screen follows it."""
    days = [TOMORROW]
    watcher = DayWatcher(lambda: days[-1])
    days.append(TODAY)

    with qtbot.waitSignal(watcher.changed):
        watcher.look()


def test_the_page_in_view_moves_to_the_new_day(
    qtbot, database, services, event_bus, theme_manager, pesos
):
    clock = StoppedClock(datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=23))
    clocked = services_for(database, clock)
    clocked.recurring.create(charge_draft(clocked, pesos.id, ars("1000"), due=TOMORROW))
    window = MainWindow(clocked, event_bus, theme_manager)
    qtbot.addWidget(window)
    window.show()
    window.show_page(PageId.RECURRING)

    def shows(text: str) -> bool:
        return any(label.text() == text for label in window.current_page.findChildren(QLabel))

    assert shows(due_label(1))
    clock.move_to(datetime.combine(TOMORROW, datetime.min.time()) + timedelta(minutes=1))

    event_bus.day_changed.emit()

    qtbot.waitUntil(lambda: shows(due_label(0)))
