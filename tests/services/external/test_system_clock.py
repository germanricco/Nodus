"""Nodus decides by one clock, which the services get from where they are built."""

from datetime import date, datetime, timedelta

from factories import TODAY, StoppedClock, ars, expense_draft, services_for

from nodus.models.account import AccountType
from nodus.models.currency import Currency
from nodus.models.identity import saved_id
from nodus.services.external.clock import Clock
from nodus.services.external.update_service import RETRY_MARGIN, UpdateService

LATER = datetime(2026, 12, 1, 10, 0)


def test_the_clock_reads_the_system():
    clock = Clock()

    assert clock.today() == TODAY  # the suite runs on TODAY
    assert clock.now().date() == TODAY


def test_the_services_carry_the_clock_they_were_built_with(database):
    clock = StoppedClock(LATER)

    assert services_for(database, clock).clock is clock
    assert isinstance(services_for(database).clock, Clock)


def test_a_balance_is_the_one_on_the_clock_day(database):
    services = services_for(database, StoppedClock(LATER))
    account = services.accounts.create("Banco", AccountType.CASH, Currency.ARS, ars("0"))
    services.transactions.create(
        expense_draft(services, saved_id(account), ars("100"), date(2026, 11, 20))
    )

    assert services.accounts.balance(saved_id(account)) == ars("-100")
    assert services.accounts.balance_preview(saved_id(account), ars("-50")).after == ars("-150")


def test_a_movement_after_the_clock_day_is_still_to_come(database):
    services = services_for(database, StoppedClock(datetime(2026, 11, 10, 12)))
    account = services.accounts.create("Banco", AccountType.CASH, Currency.ARS, ars("0"))
    services.transactions.create(
        expense_draft(services, saved_id(account), ars("100"), date(2026, 11, 20))
    )

    assert services.accounts.balance(saved_id(account)) == ars("0")


def test_the_copy_before_deleting_is_named_by_the_clock(database):
    services = services_for(database, StoppedClock(LATER))
    account = services.accounts.create("Banco", AccountType.CASH, Currency.ARS, ars("0"))

    services.accounts.delete(saved_id(account))

    names = [path.name for path in services.backups.backups_dir.iterdir()]
    assert "nodus-antes-de-borrar-2026-12-01-100000.db" in names


class RateLimitError(OSError):
    def __init__(self, headers: dict[str, str]) -> None:
        super().__init__("HTTP Error 403: rate limit exceeded")
        self.headers = headers


def test_a_limited_check_waits_from_the_clock_time():
    now = datetime(2030, 1, 1, 8, 0).astimezone()

    def fetch(_url):
        reset = now + timedelta(minutes=10)
        raise RateLimitError({"X-RateLimit-Reset": str(int(reset.timestamp()))})

    check = UpdateService("0.2.0", fetch, clock=StoppedClock(now)).check()

    assert check.retry_in == timedelta(minutes=10) + RETRY_MARGIN
