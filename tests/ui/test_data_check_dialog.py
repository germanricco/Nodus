"""«Revisar datos» in Ajustes → Tus datos: a notice when all is in order, and a dialog with
what is wrong, where and how to fix it when not."""

from urllib.parse import parse_qs, urlsplit

import pytest
from factories import in_view

from nodus.links import feedback_form
from nodus.ui.dialogs import data_check_dialog
from nodus.ui.dialogs.data_check_dialog import DataCheckDialog
from nodus.ui.pages.settings import data_card
from nodus.ui.pages.settings.settings_page import SettingsPage


@pytest.fixture
def page(qtbot, services, event_bus, theme_manager) -> SettingsPage:
    settings = SettingsPage(services, event_bus, theme_manager)
    qtbot.addWidget(settings)
    in_view(settings, event_bus, theme_manager)
    settings.refresh()
    return settings


@pytest.fixture
def shown(monkeypatch):
    """The dialogs the check opens, kept instead of waiting for the user."""
    dialogs = []
    monkeypatch.setattr(DataCheckDialog, "exec", lambda dialog: dialogs.append(dialog))
    return dialogs


def break_a_payee(services, database, name: str = "Coto") -> None:
    payee = services.payees.create(name)
    database.connection.execute(
        "UPDATE payees SET normalized_name = 'otro ' || id WHERE id = ?", (payee.id,)
    )
    database.connection.commit()


def test_healthy_data_is_told_in_a_notice(monkeypatch, page, pesos, shown):
    told = []
    monkeypatch.setattr(data_card, "show_toast", lambda _w, text: told.append(text))

    page.data.check_button.click()

    assert told == ["Tus datos están en orden."]
    assert shown == []


def test_a_problem_opens_the_dialog_with_its_rule_and_row(services, database, page, shown):
    break_a_payee(services, database)

    page.data.check_button.click()

    [dialog] = shown
    assert dialog.what_label.text() == "Hay problemas en tus datos"
    listed = dialog.list_label.text()
    assert "Beneficiarios, etiquetas o grupos que no se encuentran al buscarlos" in listed
    assert "Coto" in listed
    assert "Edítalo y guárdalo de nuevo" in listed


def test_names_are_shown_as_text_not_markup(services, database, qtbot):
    break_a_payee(services, database, "<b>Coto</b>")
    dialog = DataCheckDialog(services.data_check.run())
    qtbot.addWidget(dialog)

    assert "&lt;b&gt;Coto&lt;/b&gt;" in dialog.list_label.text()


def test_many_rows_show_a_few_and_say_how_many_more(services, database, qtbot):
    for index in range(8):
        break_a_payee(services, database, f"Comercio {index}")
    dialog = DataCheckDialog(services.data_check.run())
    qtbot.addWidget(dialog)

    listed = dialog.list_label.text()
    assert "Comercio 4" in listed
    assert "Comercio 5" not in listed
    assert "y 3 más" in listed


def test_send_report_opens_the_form_with_the_rules_only(monkeypatch, services, database, qtbot):
    urls: list[str] = []
    monkeypatch.setattr(data_check_dialog, "open_url", urls.append)
    break_a_payee(services, database)
    dialog = DataCheckDialog(services.data_check.run())
    qtbot.addWidget(dialog)

    dialog.report_button.click()

    [url] = urls
    detail = parse_qs(urlsplit(url).query)[feedback_form().detail_field][0]
    assert "stale_names: 1" in detail
    assert "Coto" not in detail
