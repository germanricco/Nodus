"""What a click on each kind of notice does (``NOTICES``), against a stand-in for the
window that writes down what it was asked."""

from datetime import date, datetime

import pytest
from factories import StoppedClock, services_for
from PySide6.QtWidgets import QWidget

from nodus.models.period import Month
from nodus.services.app.notification_service import Notice, NoticeKind
from nodus.services.external.update_service import Release
from nodus.ui.navigation import DetailId, PageId
from nodus.ui.shell import notices
from nodus.ui.shell.notices import NOTICES, NoticeAction

# Not the day the tests run on, so a notice that follows the system's day shows.
CLOCK_DAY = date(2027, 3, 15)
RELEASE = Release("9.0.0", "https://example.com/v9")


class FakeHost:
    """What ``NOTICES`` may use of the window, with every request written down."""

    def __init__(self, services, event_bus, release=None) -> None:
        self.services = services
        self.event_bus = event_bus
        self.release = release
        self.asked: list[tuple] = []
        self._widget = QWidget()

    def window(self) -> QWidget:
        return self._widget

    def show_page(self, page_id):
        self.asked.append(("page", page_id))

    def show_detail(self, detail_id, item_id):
        self.asked.append(("detail", detail_id, item_id))

    def show_budgets(self, month):
        self.asked.append(("budgets", month))

    def start_update(self, release):
        self.asked.append(("update", release))


@pytest.fixture
def host(qtbot, database, event_bus):
    clock = StoppedClock(datetime.combine(CLOCK_DAY, datetime.min.time()))
    return FakeHost(services_for(database, clock), event_bus)


def notice(kind, item_id=None) -> Notice:
    return Notice(kind, "título", "detalle", item_id=item_id)


def dismissal(kind: NoticeKind) -> NoticeAction:
    """What putting away a notice of ``kind`` does, which the test knows it has."""
    dismiss = NOTICES[kind].dismiss
    assert dismiss is not None
    return dismiss


def test_update_installs_the_version_found(host):
    host.release = RELEASE

    NOTICES[NoticeKind.UPDATE].open(host, notice(NoticeKind.UPDATE))

    assert host.asked == [("update", RELEASE)]


def test_update_without_a_version_found_does_nothing(host):
    NOTICES[NoticeKind.UPDATE].open(host, notice(NoticeKind.UPDATE))

    assert host.asked == []


def test_forgetting_a_version_stops_announcing_it(host):
    notifications = host.services.notifications
    notifications.set_release(RELEASE)

    dismissal(NoticeKind.UPDATE)(host, notice(NoticeKind.UPDATE))

    kinds = [shown.kind for shown in notifications.notices(CLOCK_DAY)]
    assert NoticeKind.UPDATE not in kinds


@pytest.mark.parametrize("kind", [NoticeKind.STALE_RATE, NoticeKind.BACKUP_FAILED])
def test_rates_and_failed_copies_lead_to_ajustes(host, kind):
    NOTICES[kind].open(host, notice(kind))

    assert host.asked == [("page", PageId.SETTINGS)]


def test_the_copy_reminder_saves_a_copy_over_the_window(host, monkeypatch):
    parents = []
    monkeypatch.setattr(notices, "save_copy_outside", lambda parent, *_: parents.append(parent))

    NOTICES[NoticeKind.BACKUP_REMINDER].open(host, notice(NoticeKind.BACKUP_REMINDER))

    assert parents == [host.window()]


def test_putting_off_the_copy_reminder_counts_from_the_clocks_day(host, monkeypatch):
    days: list[date] = []
    monkeypatch.setattr(host.services.backups, "put_off_reminder", days.append)

    dismissal(NoticeKind.BACKUP_REMINDER)(host, notice(NoticeKind.BACKUP_REMINDER))

    assert days == [CLOCK_DAY]


def test_charges_are_marked_seen_on_their_page(qtbot, host):
    with qtbot.waitSignal(host.event_bus.recurring_changed):
        NOTICES[NoticeKind.CHARGES_DUE].open(host, notice(NoticeKind.CHARGES_DUE))

    assert host.asked == [("page", PageId.RECURRING)]


def test_a_budget_over_opens_the_clocks_month(host):
    NOTICES[NoticeKind.BUDGET_OVER].open(host, notice(NoticeKind.BUDGET_OVER))

    assert host.asked == [("budgets", Month.of(CLOCK_DAY))]


def test_a_goal_reached_opens_the_goal_and_is_seen(host, monkeypatch):
    seen: list[int] = []
    monkeypatch.setattr(host.services.goals, "mark_seen", seen.append)

    NOTICES[NoticeKind.GOAL_REACHED].open(host, notice(NoticeKind.GOAL_REACHED, item_id=7))

    assert host.asked == [("detail", DetailId.GOAL, 7)]
    assert seen == [7]


def test_putting_a_goal_away_only_marks_it_seen(host, monkeypatch):
    seen: list[int] = []
    monkeypatch.setattr(host.services.goals, "mark_seen", seen.append)

    dismissal(NoticeKind.GOAL_REACHED)(host, notice(NoticeKind.GOAL_REACHED, item_id=7))

    assert seen == [7]
    assert host.asked == []
