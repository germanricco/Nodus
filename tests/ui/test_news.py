import dataclasses
from datetime import date

import pytest
from factories import manifest_answer, release_site
from menus import run_action, texts
from PySide6.QtWidgets import QDialog, QPushButton

from nodus.links import DONATE_URL, feedback_url
from nodus.services.app.changelog import ChangelogEntry
from nodus.services.app.news_service import NewsService
from nodus.services.container import Services
from nodus.services.external.update_service import Release, UpdateService
from nodus.ui import browser
from nodus.ui.dialogs.news_dialog import NewsDialog, entries_markdown
from nodus.ui.navigation import PageId
from nodus.ui.pages.settings.settings_page import SettingsPage
from nodus.ui.shell.main_window import MainWindow

ENTRIES = [
    ChangelogEntry("1.1.0", date(2026, 11, 7), "- Euros y pesos chilenos."),
    ChangelogEntry("1.0.1", date(2026, 11, 6), "- «Editar» en los filtros."),
]
RELEASE = Release("9.0.0", "https://example.com/v9", "- Algo nuevo.")


@pytest.fixture
def opened(monkeypatch) -> list[NewsDialog]:
    """The news dialogs that would have opened, without blocking the test."""
    dialogs: list[NewsDialog] = []
    monkeypatch.setattr(NewsDialog, "exec", lambda dialog: dialogs.append(dialog))
    return dialogs


def with_news(services, last_seen: str | None) -> Services:
    if last_seen is not None:
        services.settings.set_last_seen_version(last_seen)
    news = NewsService(services.settings, "1.1.0", False, lambda: ENTRIES)
    return dataclasses.replace(services, news=news)


def test_entries_are_written_under_their_version_and_date():
    markdown = entries_markdown(ENTRIES)

    assert markdown.index("### Nodus 1.1.0 · 07/11/2026") < markdown.index("### Nodus 1.0.1")
    assert "- Euros y pesos chilenos." in markdown


def test_installed_news_only_close(qtbot):
    dialog = NewsDialog.for_entries(ENTRIES)
    qtbot.addWidget(dialog)

    assert dialog.windowTitle() == "Novedades de Nodus"
    assert dialog.update_button is None
    assert "Euros y pesos chilenos" in dialog.text.toPlainText()


def test_release_news_update_accepts_the_dialog(qtbot):
    dialog = NewsDialog.for_release(RELEASE)
    qtbot.addWidget(dialog)

    assert dialog.update_button is not None
    dialog.update_button.click()

    assert dialog.result() == QDialog.DialogCode.Accepted


def test_window_shows_unseen_news_once(qtbot, services, event_bus, theme_manager, opened):
    window = MainWindow(with_news(services, "1.0.1"), event_bus, theme_manager)
    qtbot.addWidget(window)

    window.show_unseen_news()
    window.show_unseen_news()

    assert len(opened) == 1
    assert "Euros" in opened[0].text.toPlainText()
    assert "Editar" not in opened[0].text.toPlainText()


def test_window_shows_nothing_when_already_seen(qtbot, services, event_bus, theme_manager, opened):
    window = MainWindow(with_news(services, "1.1.0"), event_bus, theme_manager)
    qtbot.addWidget(window)

    window.show_unseen_news()

    assert opened == []


def test_update_notice_tells_what_the_release_brings(
    qtbot, services, event_bus, theme_manager, opened
):
    answer = manifest_answer("9.0.0", "Nodus 9.0.0\n\n- Algo.")
    updates = UpdateService("0.2.0", release_site(answer))
    window = MainWindow(dataclasses.replace(services, updates=updates), event_bus, theme_manager)
    qtbot.addWidget(window)
    window.show()
    window.check_for_updates()
    qtbot.waitUntil(lambda: window.top_bar.notification_count.isVisible())
    window.open_notifications()

    run_action(window.notification_panel.rows[0].row_actions(), "Qué trae")

    assert opened[0].windowTitle() == "Qué trae Nodus 9.0.0"
    assert opened[0].text.toPlainText().strip() == "Algo."
    assert opened[0].update_button is not None


def test_update_notice_without_notes_has_no_news_button(qtbot, services, event_bus, theme_manager):
    updates = UpdateService("0.2.0", release_site(manifest_answer("9.0.0")))
    window = MainWindow(dataclasses.replace(services, updates=updates), event_bus, theme_manager)
    qtbot.addWidget(window)
    window.show()
    window.check_for_updates()
    qtbot.waitUntil(lambda: window.top_bar.notification_count.isVisible())
    window.open_notifications()

    assert "Qué trae" not in texts(window.notification_panel.rows[0].row_actions())


def test_settings_opens_every_version(qtbot, services, event_bus, theme_manager, opened):
    page = SettingsPage(with_news(services, None), event_bus, theme_manager)
    qtbot.addWidget(page)

    page.about.show_news()

    text = opened[0].text.toPlainText()
    assert "Euros" in text and "Editar" in text


def test_feedback_and_support_open_their_pages(window, monkeypatch):
    urls = []
    monkeypatch.setattr(
        browser.QDesktopServices, "openUrl", lambda url: urls.append(url.toString())
    )

    window.top_bar.feedback_button.click()
    page = window.page(PageId.SETTINGS)
    buttons = {b.text(): b for b in page.findChildren(QPushButton)}
    buttons["Enviar comentarios"].click()
    buttons["Invitar un cafecito"].click()

    assert urls == [feedback_url(), feedback_url(), DONATE_URL]
