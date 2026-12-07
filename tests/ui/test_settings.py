import dataclasses
import sys
from datetime import date
from decimal import Decimal

import pytest
from factories import FakeRegistry, ars, eur, expense_draft, in_view
from menus import run_action
from PySide6.QtWidgets import QLabel, QPushButton

from nodus.i18n import Language
from nodus.models.account import AccountType
from nodus.models.currency import FOREIGN_CURRENCIES, Currency
from nodus.services.errors import BackupError
from nodus.services.external.startup_service import StartupService
from nodus.ui import browser
from nodus.ui.dialogs import confirm as confirm_dialog
from nodus.ui.dialogs import export, external_backup, restore_copy
from nodus.ui.pages.settings import data_card, general_card
from nodus.ui.pages.settings.general_card import LANGUAGES, THEME_MODES
from nodus.ui.pages.settings.rates_card import RateRow
from nodus.ui.pages.settings.settings_page import SettingsPage
from nodus.ui.theme.design import Motion, motion_ms, set_reduced_motion
from nodus.ui.theme.theme import ThemeMode


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager) -> SettingsPage:
    settings = SettingsPage(services, event_bus, theme_manager)
    qtbot.addWidget(settings)
    in_view(settings, event_bus, theme_manager)
    settings.refresh()
    return settings


def rate_rows(page) -> list[RateRow]:
    return [row for row in page.findChildren(RateRow) if row.isVisibleTo(page)]


def test_choosing_theme_applies_and_saves_it(services, theme_manager, page):
    page.general.theme_input.set_index(THEME_MODES.index(ThemeMode.DARK))

    assert theme_manager.mode is ThemeMode.DARK
    assert services.settings.theme_preference() == "dark"


def test_saving_rate_adds_it_to_history(qtbot, services, event_bus, page):
    page.rates.rate_value_input.line_edit.setText("1.215,50")

    with qtbot.waitSignal(event_bus.exchange_rates_changed):
        page.rates.save_rate_button.click()

    assert services.exchange_rates.rate_on(date.today()).rate == Decimal("1215.50")
    assert [row.rate.rate for row in rate_rows(page)] == [Decimal("1215.50")]
    assert page.rates.current_rate_label.text() == "US$\xa01 = $\xa01.215,50"
    assert page.rates.rate_value_input.line_edit.text() == ""


def test_the_history_shows_the_last_rates_and_the_rest_on_asking(services, event_bus, page):
    for day in range(1, 6):
        services.exchange_rates.set_rate(date(2026, 11, day), Decimal(1000 + day))
    event_bus.exchange_rates_changed.emit()
    page.refresh()

    assert [row.rate.rate for row in rate_rows(page)] == [
        Decimal(1005),
        Decimal(1004),
        Decimal(1003),
    ]
    assert page.rates.see_all_button.isVisibleTo(page)

    page.rates.see_all_button.click()
    assert len(rate_rows(page)) == 5
    assert page.rates.see_all_button.text() == "Ver menos"

    page.rates.see_all_button.click()
    assert len(rate_rows(page)) == 3


def test_a_short_history_has_nothing_more_to_show(services, page):
    services.exchange_rates.set_rate(date(2026, 11, 1), Decimal(1000))
    page.refresh()

    assert len(rate_rows(page)) == 1
    assert not page.rates.see_all_button.isVisibleTo(page)


def test_invalid_rate_shows_error(services, page):
    page.rates.rate_value_input.line_edit.setText("0")

    page.rates.save_rate_button.click()

    assert page.rates.rate_error_label.text() == "La cotización debe ser mayor que cero."
    assert services.exchange_rates.history() == []


def test_delete_rate_after_confirmation(monkeypatch, services, page):
    services.exchange_rates.set_rate(date(2026, 11, 1), Decimal("1200"))
    page.refresh()
    monkeypatch.setattr(confirm_dialog, "confirm", lambda *_args: True)

    run_action(rate_rows(page)[0].row_actions(), "Eliminar")

    assert services.exchange_rates.history() == []


def test_shows_data_file(services, page):
    assert page.data.data_path_label.text() == str(services.settings.data_file)


def test_about_card_turns_update_check_off(services, page):
    assert page.about.check_updates_input.isChecked()

    page.about.check_updates_input.click()

    assert not services.settings.check_updates()


def test_backup_now_creates_a_copy_and_shows_it(monkeypatch, services, page):
    told = []
    monkeypatch.setattr(data_card, "show_toast", lambda _w, text: told.append(text))

    page.data.backup_now_button.click()

    assert services.backups.last_backup() == date.today()
    assert page.data.backup_row.detail.text() == f"Última: {date.today():%d/%m/%Y}"
    assert told == ["Copia guardada."]


def test_backup_now_mends_the_failed_daily_backup(qtbot, services, event_bus, page):
    services.backups.last_error = "No se pudo hacer la copia del día."

    with qtbot.waitSignal(event_bus.backups_changed):
        page.data.backup_now_button.click()

    assert services.backups.last_error is None
    assert page.data.backup_row.detail.text() == f"Última: {date.today():%d/%m/%Y}"


def test_failed_backup_now_warns_the_user(services, page, monkeypatch):
    def broken(_today):
        raise BackupError("disco lleno")

    errors = []
    monkeypatch.setattr(services.backups, "create", broken)
    monkeypatch.setattr(
        data_card,
        "user_error",
        lambda _parent, _title, what, how, detail: errors.append((what, detail)),
    )

    page.data.backup_now_button.click()

    assert errors == [("No se pudo hacer la copia.", "disco lleno")]


def test_failed_daily_backup_is_shown(services, page):
    services.backups.last_error = "No se pudo hacer la copia del día: disco lleno"

    page.refresh()

    assert "disco lleno" in page.data.backup_row.detail.text()


def test_restore_replaces_data_and_announces_it(
    monkeypatch, qtbot, services, event_bus, page, pesos
):
    backup = services.backups.create(date(2026, 11, 1))
    services.accounts.delete(pesos.id)
    monkeypatch.setattr(restore_copy.QFileDialog, "getOpenFileName", lambda *_a: (str(backup), ""))
    monkeypatch.setattr(restore_copy, "confirm", lambda *_a, **_k: True)
    told = []
    monkeypatch.setattr(restore_copy, "show_toast", lambda _w, text: told.append(text))

    with qtbot.waitSignal(event_bus.accounts_changed):
        page.data.restore_button.click()

    assert [a.name for a in services.accounts.list_accounts()] == ["Banco"]
    assert told == ["Copia restaurada."]


def test_restore_of_an_invalid_file_warns_and_keeps_data(
    monkeypatch, tmp_path, services, page, pesos
):
    bogus = tmp_path / "bogus.db"
    bogus.write_bytes(b"no soy una base")
    warnings = []
    monkeypatch.setattr(restore_copy.QFileDialog, "getOpenFileName", lambda *_a: (str(bogus), ""))
    monkeypatch.setattr(restore_copy, "confirm", lambda *_a, **_k: True)
    monkeypatch.setattr(restore_copy, "user_error", lambda *a: warnings.append(a[2]))

    page.data.restore_button.click()

    assert warnings == ["El archivo no es una copia válida de Nodus."]
    assert [a.name for a in services.accounts.list_accounts()] == ["Banco"]


def test_restore_cancelled_in_the_file_dialog_does_nothing(monkeypatch, services, page, pesos):
    monkeypatch.setattr(restore_copy.QFileDialog, "getOpenFileName", lambda *_a: ("", ""))

    page.data.restore_button.click()

    assert [a.name for a in services.accounts.list_accounts()] == ["Banco"]


def test_export_all_writes_every_transaction(monkeypatch, tmp_path, services, page, pesos):
    services.transactions.create(expense_draft(services, pesos.id, ars("10"), date(2020, 1, 1)))
    services.transactions.create(expense_draft(services, pesos.id, ars("20"), date(2026, 11, 1)))
    target = tmp_path / "todo.csv"
    monkeypatch.setattr(export.QFileDialog, "getSaveFileName", lambda *_a: (str(target), ""))

    page.data.export_all_button.click()

    assert target.read_text(encoding="utf-8-sig").count("\n") == 3


class TestOtherCurrencies:
    def test_with_only_the_dollar_there_is_no_currency_to_choose(self, page):
        assert not page.rates.rate_currency_row.isVisibleTo(page)
        assert page.rates.rate_currency() is Currency.USD

    def test_euro_rates_are_kept_apart_from_the_dollar(self, qtbot, services, event_bus, page):
        services.accounts.create("Europa", AccountType.CASH, Currency.EUR, eur("100"))
        services.exchange_rates.set_rate(date(2026, 11, 1), Decimal("1200"))
        page.refresh()
        assert page.rates.rate_currency_row.isVisibleTo(page)
        clp_segment = page.rates.rate_currency_input.buttons[FOREIGN_CURRENCIES.index(Currency.CLP)]
        assert not clp_segment.isVisibleTo(page)

        page.rates.rate_currency_input.set_index(FOREIGN_CURRENCIES.index(Currency.EUR))
        assert rate_rows(page) == []
        assert page.rates.rate_unit_label.text() == "€\xa01 ="
        assert page.rates.rate_value_input.line_edit.placeholderText() == "Pesos por euro"
        page.rates.rate_value_input.line_edit.setText("1.738,25")
        with qtbot.waitSignal(event_bus.exchange_rates_changed):
            page.rates.save_rate_button.click()

        assert services.exchange_rates.rate_on(date.today(), Currency.EUR).rate == Decimal(
            "1738.25"
        )
        assert page.rates.current_rate_label.text() == "€\xa01 = $\xa01.738,25"
        assert [row.rate.rate for row in rate_rows(page)] == [Decimal("1738.25")]


class TestStartWithWindows:
    def test_from_the_source_code_it_is_disabled_and_says_why(self, page):
        assert not page.general.startup_input.isEnabled()
        assert page.general.startup_input.toolTip() == "Disponible en la versión instalada"

    def test_ticking_it_registers_nodus(self, qtbot, services, event_bus, theme_manager):
        registry = FakeRegistry()
        installed = dataclasses.replace(
            services, startup=StartupService(registry, r"C:\Nodus\Nodus.exe")
        )
        settings = SettingsPage(installed, event_bus, theme_manager)
        qtbot.addWidget(settings)
        settings.refresh()
        assert (
            settings.general.startup_input.isEnabled()
            and not settings.general.startup_input.isChecked()
        )

        settings.general.startup_input.click()

        assert registry.value == r'"C:\Nodus\Nodus.exe"'
        settings.general.startup_input.click()
        assert registry.value is None

    def test_on_linux_it_speaks_of_signing_in(
        self, qtbot, monkeypatch, services, event_bus, theme_manager
    ):
        monkeypatch.setattr(sys, "platform", "linux")
        settings = SettingsPage(services, event_bus, theme_manager)
        qtbot.addWidget(settings)

        texts = [label.text() for label in settings.general.findChildren(QLabel)]

        assert "Abrir Nodus al iniciar sesión" in texts
        assert not any("Windows" in text for text in texts)


def test_reduce_motion_is_saved_and_applied_at_once(services, page):
    services.settings.set_reduce_motion(False)
    set_reduced_motion(False)
    page.refresh()
    assert not page.general.reduce_motion_input.isChecked()

    page.general.reduce_motion_input.click()

    assert services.settings.reduce_motion()
    assert motion_ms(Motion.SLOW) == 0

    page.general.reduce_motion_input.click()

    assert not services.settings.reduce_motion()
    assert motion_ms(Motion.SLOW) == Motion.SLOW


class TestCopyOutside:
    def test_says_there_is_none_yet(self, page):
        assert page.data.outside_row.detail.text().startswith("Nunca.")
        assert page.data.backup_reminder_input.isChecked()

    def test_saves_in_the_chosen_folder(self, monkeypatch, tmp_path, services, page):
        monkeypatch.setattr(
            external_backup.QFileDialog, "getExistingDirectory", lambda *_a: str(tmp_path)
        )
        told = []
        monkeypatch.setattr(external_backup, "show_toast", lambda _w, text: told.append(text))

        page.data.save_outside_button.click()

        assert (tmp_path / f"nodus-{date.today()}.db").is_file()
        assert told == [f"Copia guardada en {tmp_path}."]
        assert page.data.outside_row.detail.text() == f"Última: {date.today():%d/%m/%Y}"

    def test_offers_the_folder_of_the_last_time(self, monkeypatch, tmp_path, services, page):
        services.backups.export_to(tmp_path, date(2026, 10, 31))
        asked: list[tuple] = []

        def get_existing_directory(*a):
            asked.append(a)
            return ""

        monkeypatch.setattr(
            external_backup.QFileDialog, "getExistingDirectory", get_existing_directory
        )
        monkeypatch.setattr(external_backup.QMessageBox, "exec", lambda _box: 0)
        monkeypatch.setattr(
            external_backup.QMessageBox, "clickedButton", lambda box: box.defaultButton()
        )

        assert external_backup.choose_folder(page, services) == tmp_path
        assert asked == []

    def test_cancelled_saves_nothing(self, monkeypatch, services, page):
        monkeypatch.setattr(external_backup.QFileDialog, "getExistingDirectory", lambda *_a: "")

        page.data.save_outside_button.click()

        assert services.backups.last_external_backup() is None

    def test_reminder_can_be_turned_off(self, services, page):
        page.data.backup_reminder_input.click()

        assert services.settings.backup_reminder() is False


def test_the_log_folder_opens_next_to_the_data(page, services, monkeypatch):
    opened = []
    monkeypatch.setattr(browser.QDesktopServices, "openUrl", lambda url: opened.append(url))

    page.about.logs_button.click()

    assert opened[0].toLocalFile() == str(services.settings.logs_folder).replace("\\", "/")
    assert services.settings.logs_folder == services.settings.data_file.parent / "logs"
    assert services.settings.logs_folder.is_dir()


class TestLanguage:
    def choose_english(self, page, monkeypatch, restart_now: bool) -> list[bool]:
        restarts: list[bool] = []
        monkeypatch.setattr(general_card, "ask", lambda *args: restart_now)
        monkeypatch.setattr(general_card, "restart", lambda: restarts.append(True))
        page.general.language_input.set_index(LANGUAGES.index(Language.ENGLISH))
        return restarts

    def test_each_language_is_offered_by_its_own_name(self, page):
        buttons = page.general.language_input.findChildren(QPushButton)
        assert [button.text() for button in buttons] == ["Español", "English"]
        assert page.general.language_input.index() == LANGUAGES.index(Language.SPANISH)

    def test_choosing_one_saves_it_and_restarts_when_asked(self, services, page, monkeypatch):
        assert self.choose_english(page, monkeypatch, restart_now=True) == [True]
        assert services.settings.language() is Language.ENGLISH

    def test_later_keeps_it_saved_for_the_next_start(self, services, page, monkeypatch):
        assert self.choose_english(page, monkeypatch, restart_now=False) == []
        assert services.settings.language() is Language.ENGLISH
        page.general.refresh()
        assert page.general.language_input.index() == LANGUAGES.index(Language.ENGLISH)
