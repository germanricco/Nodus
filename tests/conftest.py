"""Shared test setup."""

import gc
import os
import sys
from datetime import date, datetime, time

import pytest
import time_machine
from pytestqt.qtbot import QtBot

# Render Qt widgets without a visible window, so tests run headless and in CI.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["WINDIR"], "Fonts"))

from factories import RELEASE_TEST_KEY, TODAY, ars, data_since, eur, services_for, usd  # noqa: E402
from qt_cleanup import flush_deleted  # noqa: E402
from translations import compile_catalogs  # noqa: E402

from nodus import i18n  # noqa: E402
from nodus.config.paths import AppPaths
from nodus.database.database import Database  # noqa: E402
from nodus.models.account import Account, AccountType  # noqa: E402
from nodus.models.currency import Currency  # noqa: E402
from nodus.services.container import Services  # noqa: E402
from nodus.services.external import release_signature  # noqa: E402
from nodus.services.external.release_signature import public_key_text  # noqa: E402
from nodus.ui.theme.design import set_reduced_motion  # noqa: E402


def pytest_configure(config):
    """Compiles the catalogs the tests in English read, once: in the main process, not
    in each of the processes that run the tests in parallel, which would write the same
    files at once."""
    if not hasattr(config, "workerinput"):
        compile_catalogs(only_if_stale=True)


@pytest.fixture(autouse=True)
def spanish_system(monkeypatch):
    """The tests speak Spanish, whatever the computer that runs them speaks (the CI's is
    in English): Nodus opening new data takes the system's language. Whatever a test
    installs, the next one starts in Spanish."""
    monkeypatch.setattr("nodus.app.system_language", lambda: i18n.Language.SPANISH)
    yield
    i18n.install(i18n.Language.SPANISH)


@pytest.fixture
def english():
    """Nodus in English for one test, then back to Spanish, the language of the rest."""
    i18n.install(i18n.Language.ENGLISH)
    yield
    i18n.install(i18n.Language.SPANISH)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item):
    """Frees the windows a test leaves behind. pytest-qt closes them and asks for their
    deletion but only processes events, so they stayed alive: the stylesheet each test
    applies then restyled every one of them, and the suite slowed down test after test.

    Whatever outlives the test is then frozen, out of every later collection: Python
    wrappers of deleted widgets stay alive across tests, and the full collections the
    tests run (``collected_like_the_app``) walked them all, each one slower than the last.
    A collection first, so the test's garbage is freed rather than frozen."""
    result = yield
    flush_deleted()
    gc.collect()
    gc.freeze()
    return result


@pytest.fixture(autouse=True)
def collected_like_the_app(monkeypatch):
    """Python collects right after a widget is built, as it may in the app. A button or
    a model nobody kept a reference to was collected in Nodus and vanished from its
    dialog, while the tests, which seldom collect, still saw it; every widget a test
    registers with ``qtbot.addWidget``, which they do right after building it, now goes
    through a collection first."""
    add_widget = QtBot.addWidget

    def collected_then_added(bot, widget, *args, **kwargs):
        gc.collect()
        return add_widget(bot, widget, *args, **kwargs)

    monkeypatch.setattr(QtBot, "addWidget", collected_then_added)


@pytest.fixture(autouse=True)
def on_the_test_day():
    """The app reads the real clock while the test data sits on ``TODAY``: each test runs
    on that day, so a page that opens on the current month shows the data it was given.
    Noon keeps the same day in any time zone, and the clock keeps ticking for timers."""
    with time_machine.travel(datetime.combine(TODAY, time(12)), tick=True):
        yield


@pytest.fixture(autouse=True)
def trusts_the_test_key(monkeypatch):
    """Nodus takes as genuine the releases ``release_site`` signs with the tests' key, and
    no other: the real key's private half never leaves its owner's computer."""
    monkeypatch.setattr(release_signature, "RELEASE_KEYS", (public_key_text(RELEASE_TEST_KEY),))


@pytest.fixture(autouse=True)
def no_animations():
    """Charts and figures jump to their final state, so tests can check it right away.
    Tests of the transitions themselves turn motion back on (``animations``)."""
    set_reduced_motion(True)
    yield
    set_reduced_motion(False)


@pytest.fixture
def animations():
    """Transitions play at their normal length, for the tests of the transitions."""
    set_reduced_motion(False)


@pytest.fixture
def database(tmp_path):
    """A freshly migrated database in a temporary folder."""
    db = Database.open(AppPaths(tmp_path).database_path)
    yield db
    db.close()


@pytest.fixture
def services(database) -> Services:
    return services_for(database)


@pytest.fixture
def pesos(services) -> Account:
    """A peso bank account starting with $ 100.000."""
    return services.accounts.create("Banco", AccountType.BANK, Currency.ARS, ars("100000"))


@pytest.fixture
def dollars(services) -> Account:
    """A dollar savings account starting with US$ 500."""
    return services.accounts.create("Ahorro", AccountType.SAVINGS, Currency.USD, usd("500"))


@pytest.fixture
def euros(services) -> Account:
    """A euro account starting with € 0. Tests give the euro no rate, the one case a
    movement cannot be converted: a day before the first rate takes that first one."""
    return services.accounts.create("Viaje", AccountType.CASH, Currency.EUR, eur("0"))


@pytest.fixture
def savings(services, database) -> Account:
    """A dollar savings account with US$ 500, with data since January."""
    account = services.accounts.create("Ahorro", AccountType.SAVINGS, Currency.USD, usd("500"))
    data_since(database, date(2026, 1, 10))
    return account


@pytest.fixture
def investment(services) -> Account:
    """An investment account in pesos that started with $ 1.000.000."""
    return services.accounts.create(
        "MP Inversiones", AccountType.INVESTMENT, Currency.ARS, ars("1000000")
    )


@pytest.fixture
def as_on_windows(monkeypatch):
    """Runs the test as on Windows, whose release file is the setup program (the
    update tests; on Linux it is the AppImage)."""
    monkeypatch.setattr(sys, "platform", "win32")
