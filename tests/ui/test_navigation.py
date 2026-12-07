"""Where a click leads: the periods that show a record's movements."""

from datetime import date

from nodus.models.period import Month, Period
from nodus.ui.navigation import history_period

TODAY = date(2027, 3, 15)


def test_a_history_reaches_today_when_its_movements_end_before():
    period = history_period(date(2026, 11, 2), date(2027, 1, 20), TODAY)

    assert period == Period.of_months(Month(2026, 11), Month(2027, 3))


def test_a_history_reaches_the_last_movement_when_it_is_scheduled_later():
    period = history_period(date(2026, 11, 2), date(2027, 6, 1), TODAY)

    assert period == Period.of_months(Month(2026, 11), Month(2027, 6))
