"""The suite runs on a fixed day, so a test means the same thing in any month it runs."""

from datetime import date, datetime

from factories import TODAY


def test_the_app_and_the_test_data_share_the_same_day():
    assert date.today() == TODAY
    assert datetime.now().date() == TODAY
