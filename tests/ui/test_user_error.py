"""Errors say what happened and what to do; the system's text waits behind «Ver detalle»."""

from datetime import datetime
from pathlib import Path
from typing import cast

import pytest
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialog, QWidget

from nodus.database.data_check import ProblemRow
from nodus.i18n import Language, _, install
from nodus.services.backups.data_check import RULES, DataProblem
from nodus.services.backups.recovery import RecoveryCopy
from nodus.ui.dialogs import export
from nodus.ui.dialogs.data_check_dialog import DataCheckDialog
from nodus.ui.dialogs.recovery_dialog import DAMAGED, RESTORE, recovery_text
from nodus.ui.dialogs.user_error import UnexpectedErrorDialog, UserErrorDialog


def test_detail_is_folded_until_asked_for_and_can_be_copied(qtbot):
    dialog = UserErrorDialog("Exportar", "No se pudo guardar.", "Revisa la carpeta.", "acceso")
    qtbot.addWidget(dialog)
    dialog.show()

    assert dialog.detail.isVisible()
    assert not dialog.detail.text.isVisible()
    dialog.detail.toggle_button.click()
    assert dialog.detail.text.isVisible()
    assert dialog.detail.toggle_button.text() == "Ocultar detalle"
    dialog.detail.copy_button.click()
    assert QGuiApplication.clipboard().text() == "acceso"
    assert dialog.detail.copy_button.text() == "Copiado"


def test_without_detail_there_is_no_link(qtbot):
    dialog = UserErrorDialog("Exportar", "No se pudo guardar.", "Revisa la carpeta.")
    qtbot.addWidget(dialog)
    dialog.show()

    assert not dialog.detail.isVisible()
    assert dialog.close_button.isDefault()


def test_failed_export_says_what_to_do(services, monkeypatch, tmp_path):
    def broken(_transactions, _path):
        raise PermissionError("[Errno 13] Permission denied")

    errors = []
    monkeypatch.setattr(services.export, "write_csv", broken)
    monkeypatch.setattr(
        export.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "x.csv"), "")
    )
    monkeypatch.setattr(export, "user_error", lambda *args: errors.append(args[2:]))

    assert export.export_transactions(cast(QWidget, None), services, [], "x.csv") is None
    what, how, detail = errors[0]
    assert what == "No se pudo guardar el archivo."
    assert "Excel" in how
    assert "Permission denied" in detail


def test_an_error_with_a_way_out_makes_it_the_main_button(qtbot):
    dialog = UserErrorDialog("Nodus", "Está dañado.", "Restaura.", action="Restaurar la copia")
    qtbot.addWidget(dialog)

    assert dialog.action_button.isDefault()
    assert not dialog.close_button.isDefault()
    assert dialog.close_button.objectName() == "SecondaryButton"
    dialog.close_button.click()
    assert dialog.result() == QDialog.DialogCode.Rejected
    dialog.action_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted


def _recovery_dialog() -> UserErrorDialog:
    copy = RecoveryCopy(Path("nodus-2026-11-16.db"), datetime(2026, 11, 16, 9, 30))
    return UserErrorDialog(
        "Nodus", _(DAMAGED), recovery_text(copy), "file is not a database", action=_(RESTORE)
    )


def _data_check_dialog() -> UserErrorDialog:
    rows = [ProblemRow("payees", 1, "Kiosco"), ProblemRow("payees", 2, "Almacén")]
    return DataCheckDialog([DataProblem(RULES["stale_names"], rows)])


def _unexpected_dialog() -> UserErrorDialog:
    try:
        raise ValueError("boom")
    except ValueError as error:
        return UnexpectedErrorDialog(error, Path("logs"))


@pytest.mark.parametrize("language", [Language.SPANISH, Language.ENGLISH], ids=["es", "en"])
@pytest.mark.parametrize(
    "build",
    [_recovery_dialog, _data_check_dialog, _unexpected_dialog],
    ids=["recovery", "data-check", "unexpected"],
)
def test_each_text_is_as_tall_as_its_lines(qtbot, theme_manager, language, build):
    """With the theme's fonts, every wrapped text gets the height of its lines at the
    width it has: no line cut off at the bottom and no empty line left under it."""
    install(language)
    dialog = build()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: _fits(dialog))

    for label in (dialog.what_label, dialog.how_label):
        assert label.height() == label.heightForWidth(label.width()), label.text()


def _fits(dialog: UserErrorDialog) -> bool:
    """The dialog is as tall as its contents need at its width."""
    layout = dialog.layout()
    assert layout is not None
    return dialog.height() == layout.totalHeightForWidth(dialog.width())


def test_folding_the_detail_back_gives_back_its_height(qtbot, theme_manager):
    dialog = UserErrorDialog("Exportar", "No se pudo guardar.", "Revisa la carpeta.", "acceso")
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.detail.toggle_button.click()
    qtbot.waitUntil(lambda: _fits(dialog) and dialog.detail.text.isVisible())
    unfolded = dialog.height()

    dialog.detail.toggle_button.click()

    qtbot.waitUntil(lambda: _fits(dialog) and dialog.height() < unfolded)
