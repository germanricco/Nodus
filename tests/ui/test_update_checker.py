"""The update checks: one at a time, in the background, and again later on their own."""

import threading
from datetime import timedelta

from nodus.services.external.update_service import RETRY_AFTER_FAILURE, UpdateCheck
from nodus.ui.shell.update_checker import UpdateChecker

NOW_AGAIN = UpdateCheck(retry_in=timedelta(0))  # failed: look again right away


def checker_over(answers, enabled=lambda: True) -> tuple[UpdateChecker, list]:
    """A checker whose checks get ``answers`` in turn (an ``UpdateCheck``, or an error to
    raise); the last one repeats. Returns it with the list of checks it made."""
    made: list[int] = []

    def check():
        made.append(len(made))
        answer = answers[min(len(made), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return UpdateChecker(check, enabled), made


def test_each_check_says_what_it_found(qtbot):
    found = UpdateCheck()
    checker, made = checker_over([found])

    with qtbot.waitSignal(checker.finished) as finished:
        checker.check()

    assert finished.args == [found]
    assert made == [0]


def test_a_check_that_breaks_says_it_failed_and_when_to_try_again(qtbot):
    checker, _made = checker_over([RuntimeError("nadie lo esperaba")])

    with qtbot.waitSignal(checker.finished) as finished:
        checker.check()

    assert finished.args == [UpdateCheck(retry_in=RETRY_AFTER_FAILURE)]


def test_one_check_at_a_time(qtbot):
    release = threading.Event()
    made = []

    def slow_check():
        made.append(1)
        release.wait(5)
        return UpdateCheck()

    checker = UpdateChecker(slow_check, lambda: True)
    with qtbot.waitSignal(checker.finished):
        checker.check()
        checker.check()  # while the first is still out
        release.set()

    assert made == [1]


def test_turned_off_it_does_not_look(qtbot):
    checker, made = checker_over([UpdateCheck()], enabled=lambda: False)

    with qtbot.assertNotEmitted(checker.finished, wait=100):
        checker.check()

    assert made == []


def test_it_looks_again_when_the_check_says(qtbot):
    checker, made = checker_over([NOW_AGAIN, UpdateCheck()])

    checker.check()

    qtbot.waitUntil(lambda: len(made) == 2)
