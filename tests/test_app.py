"""Starting Nodus: what fails before the window is logged and told, never a silent exit."""

import os
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from factories import ars, services_for
from PySide6.QtWidgets import QDialog

from nodus import app
from nodus.app import NEWER_DATA, OPEN_FAILED, UPDATE_FAILED, NodusApp
from nodus.config.paths import AppPaths
from nodus.database.database import (
    Database,
    DatabaseError,
    MigrationError,
    latest_schema_version,
)
from nodus.i18n import Language, current_language
from nodus.links import DOWNLOAD_URL
from nodus.models.account import AccountType
from nodus.models.currency import Currency
from nodus.services.external.process import restart_command
from nodus.ui import error_reporter
from nodus.ui.dialogs import user_error as user_error_module
from nodus.ui.dialogs.recovery_dialog import DAMAGED
from nodus.ui.dialogs.user_error import UnexpectedErrorDialog, UserErrorDialog
from nodus.ui.qt_language import QtLanguage
from nodus.ui.restart import RESTART_EXIT_CODE
from nodus.ui.shell.single_instance import SingleInstance


@pytest.fixture
def launched() -> list[list[str]]:
    return []


@pytest.fixture
def paths(tmp_path) -> AppPaths:
    return AppPaths(tmp_path / "Nodus")


def nodus_over(qapp, paths: AppPaths, launch) -> NodusApp:
    """A ``NodusApp`` over ``paths``, on the tests' QApplication: there can be one.
    ``launch`` receives what it would start."""
    no_qt_texts = cast(QtLanguage, SimpleNamespace(apply=lambda language: None))
    return NodusApp(["nodus"], launch, paths=paths, qt_app=qapp, qt_language=no_qt_texts)


@pytest.fixture
def nodus_app(qapp, paths, launched) -> NodusApp:
    """What it launches lands in ``launched`` instead of starting."""
    return nodus_over(qapp, paths, launched.append)


def log_text(paths: AppPaths) -> str:
    return (paths.logs_dir / "nodus.log").read_text(encoding="utf-8")


def test_data_that_cannot_be_opened_is_told_and_logged(nodus_app, paths, monkeypatch):
    errors = []

    def locked(path):
        raise DatabaseError(f"{path}: database is locked")

    monkeypatch.setattr(app.Database, "open", locked)
    monkeypatch.setattr(app, "user_error", lambda *args: errors.append(args))

    assert nodus_app.run() == 1
    assert errors[0][2] == OPEN_FAILED
    text = log_text(paths)
    assert "The data could not be opened" in text
    assert "database is locked" in text
    assert str(paths.data_dir) not in text
    assert text.rstrip().endswith("Closed")


def test_a_failure_before_the_window_shows_the_error_dialog(nodus_app, paths, monkeypatch):
    shown = []

    def broken(*_args):
        raise RuntimeError("could not start")

    def record(dialog):
        shown.append(dialog)
        return 0

    monkeypatch.setattr(app.Services, "create", broken)
    monkeypatch.setattr(error_reporter.UnexpectedErrorDialog, "exec", record)

    assert nodus_app.run() == 1
    assert len(shown) == 1
    assert "RuntimeError: could not start" in log_text(paths)


def test_the_log_starts_with_the_version_and_follows_the_data_folder(nodus_app, paths, monkeypatch):
    monkeypatch.setattr(app.Database, "open", lambda path: (_ for _ in ()).throw(DatabaseError()))
    monkeypatch.setattr(app, "user_error", lambda *args: None)
    nodus_app.run()

    first_line = log_text(paths).splitlines()[0]
    assert "Starting: Nodus " in first_line


class Opened:
    """What a run got to open, in place of the window and its event loop."""

    def __init__(self, nodus: NodusApp, qapp, monkeypatch) -> None:
        self.services = None
        self.accounts: list[str] = []  # read while the data is open
        self.dialogs: list[UserErrorDialog] = []
        self.answer = QDialog.DialogCode.Accepted
        self.window: MainWindowStandIn | None = None

        def open_window(services):
            self.services = services
            self.accounts = [account.name for account in services.accounts.list_accounts()]
            self.window = MainWindowStandIn()
            return self.window

        def answer(dialog):
            self.dialogs.append(dialog)
            return self.answer

        monkeypatch.setattr(nodus, "_open_window", open_window)
        monkeypatch.setattr(qapp, "exec", lambda: 0)
        monkeypatch.setattr(user_error_module.UserErrorDialog, "exec", answer)


class MainWindowStandIn:
    def __init__(self) -> None:
        self.brought_forward = 0

    def bring_to_front(self) -> None:
        self.brought_forward += 1


@pytest.fixture
def opened(nodus_app, qapp, monkeypatch) -> Opened:
    return Opened(nodus_app, qapp, monkeypatch)


def save_copy(paths: AppPaths, name: str, account: str) -> Path:
    """A copy in the backups folder holding one account called ``account``."""
    paths.backups_dir.mkdir(parents=True, exist_ok=True)
    database = Database.open(paths.backups_dir / name)
    services_for(database).accounts.create(account, AccountType.CASH, Currency.ARS, ars("0"))
    database.close()
    return paths.backups_dir / name


def damage(paths: AppPaths) -> bytes:
    paths.database_path.write_bytes(b"not a database" * 300)
    return paths.database_path.read_bytes()


def test_damaged_data_comes_back_from_the_newest_copy(nodus_app, paths, opened):
    paths.ensure_data_dir()
    old = save_copy(paths, "nodus-2026-11-15.db", "Vieja")
    os.utime(old, (1_000_000, 1_000_000))
    save_copy(paths, "nodus-2026-11-16.db", "Nueva")
    damaged_bytes = damage(paths)

    assert nodus_app.run() == 0
    assert opened.dialogs[0].what_label.text() == DAMAGED
    assert opened.accounts == ["Nueva"]
    aside = list(paths.data_dir.glob("nodus-dañado-*.db"))
    assert len(aside) == 1
    assert aside[0].read_bytes() == damaged_bytes


def test_declining_the_copy_leaves_the_damaged_data_untouched(nodus_app, paths, opened):
    paths.ensure_data_dir()
    save_copy(paths, "nodus-2026-11-16.db", "Nueva")
    damaged_bytes = damage(paths)
    opened.answer = QDialog.DialogCode.Rejected

    assert nodus_app.run() == 1
    assert paths.database_path.read_bytes() == damaged_bytes
    assert opened.services is None


def test_damaged_data_without_copies_says_where_to_put_one(nodus_app, paths, opened):
    paths.ensure_data_dir()
    damage(paths)

    assert nodus_app.run() == 1
    assert str(paths.backups_dir) in opened.dialogs[0].how_label.text()


def test_data_from_a_newer_nodus_offers_the_download(nodus_app, paths, opened, monkeypatch):
    paths.ensure_data_dir()
    Database.open(paths.database_path).close()
    raw = sqlite3.connect(paths.database_path)
    raw.execute(f"PRAGMA user_version = {latest_schema_version() + 1}")
    raw.close()
    before = paths.database_path.read_bytes()
    urls: list[str] = []
    monkeypatch.setattr(app, "open_url", urls.append)

    assert nodus_app.run() == 1
    assert opened.dialogs[0].what_label.text() == NEWER_DATA
    assert urls == [DOWNLOAD_URL]
    assert paths.database_path.read_bytes() == before


def test_a_failed_update_of_the_data_offers_the_report(nodus_app, opened, monkeypatch):
    def broken(path):
        raise MigrationError("migration 13 failed")

    monkeypatch.setattr(app.Database, "open", broken)

    assert nodus_app.run() == 1
    assert isinstance(opened.dialogs[0], UnexpectedErrorDialog)
    assert opened.dialogs[0].what_label.text() == UPDATE_FAILED


def test_opening_nodus_again_brings_the_open_one_forward(nodus_app, paths, opened, qtbot):
    paths.ensure_data_dir()
    first = SingleInstance(paths.data_dir)
    assert first.acquire()
    try:
        with qtbot.waitSignal(first.show_requested, timeout=2000):
            assert nodus_app.run() == 0
    finally:
        first.release()
    assert opened.services is None
    assert not (paths.logs_dir / "nodus.log").exists()


def test_the_open_one_comes_forward_when_asked(nodus_app, opened, paths, qapp, qtbot, monkeypatch):
    monkeypatch.setattr(qapp, "exec", lambda: ask_again(paths, opened, qtbot))

    assert nodus_app.run() == 0
    assert opened.window is not None
    assert opened.window.brought_forward == 1


def ask_again(paths: AppPaths, opened: Opened, qtbot) -> int:
    """Opens Nodus a second time while the first is running, as the user would."""
    SingleInstance(paths.data_dir).ask_first_to_show()
    qtbot.waitUntil(lambda: cast(MainWindowStandIn, opened.window).brought_forward == 1)
    return 0


def saved_language(paths: AppPaths):
    database = Database.open(paths.database_path)
    try:
        return services_for(database).settings.language()
    finally:
        database.close()


def test_new_data_speaks_the_system_language_and_keeps_it(nodus_app, paths, opened, monkeypatch):
    """A first start on an English Windows opens in English, with its categories in
    English, and saves the choice so it never changes by itself."""
    monkeypatch.setattr(app, "system_language", lambda: Language.ENGLISH)
    names: list[str] = []

    def open_window(services):
        names.extend(c.name for c in services.categories.list_categories())
        return MainWindowStandIn()

    monkeypatch.setattr(nodus_app, "_open_window", open_window)

    assert nodus_app.run() == 0
    assert current_language() is Language.ENGLISH
    assert "Groceries" in names
    assert saved_language(paths) is Language.ENGLISH


def test_data_from_before_languages_stays_in_spanish(nodus_app, paths, opened, monkeypatch):
    """Whoever used Nodus before it spoke English keeps it in Spanish, whatever the
    system speaks."""
    paths.ensure_data_dir()
    Database.open(paths.database_path).close()
    monkeypatch.setattr(app, "system_language", lambda: Language.ENGLISH)

    assert nodus_app.run() == 0
    assert current_language() is Language.SPANISH
    assert saved_language(paths) is Language.SPANISH


def test_asking_for_a_restart_opens_nodus_again_once_the_data_is_free(
    qapp, paths, launched, monkeypatch
):
    """The new Nodus starts only after this one let go of the data, or it would find
    another Nodus open and just bring it forward."""
    data_dir = paths.data_dir
    free_when_launched: list[bool] = []

    def launch(command: list[str]) -> None:
        other = SingleInstance(data_dir)
        free_when_launched.append(other.acquire())
        other.release()
        launched.append(command)

    nodus_app = nodus_over(qapp, paths, launch)
    monkeypatch.setattr(nodus_app, "_open_and_run", lambda reporter, instance: RESTART_EXIT_CODE)

    assert nodus_app.run() == 0
    assert launched == [restart_command(["nodus"])]
    assert free_when_launched == [True]


def test_the_restart_command_reopens_from_the_code_with_the_same_arguments():
    assert restart_command(["nodus", "--flag"])[1:] == ["-m", "nodus", "--flag"]


def test_the_appimage_reopens_the_appimage_not_the_folder_it_runs_from(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "executable", "/tmp/.mount_NodusX/usr/bin/nodus")
    monkeypatch.setenv("APPIMAGE", "/home/ana/Nodus.AppImage")

    assert restart_command(["nodus", "--flag"]) == ["/home/ana/Nodus.AppImage", "--flag"]
