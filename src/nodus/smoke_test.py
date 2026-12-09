"""``Nodus.exe --smoke-test``: the built program opens whole, or says what it lacks.

A piece PyInstaller leaves out (a Qt plugin, the changelog, a migration, a module
imported late) fails only in the built program, never in the tests, and the user
found it. The release workflow runs this on the program and on the installed copy
before publishing. It opens Nodus over a data folder of its own, asks nothing of the
internet or of Windows (the start-with-Windows entry is not touched), shows every page
and exits with 0, or 1 after logging each problem.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import tempfile
import threading
from pathlib import Path
from types import TracebackType
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from PySide6.QtGui import QFont, QFontInfo, QImageReader
from PySide6.QtWidgets import QApplication

from nodus import __version__
from nodus.config.paths import AppPaths
from nodus.i18n import SOURCE_LANGUAGE, Language, has_catalog
from nodus.services.app.changelog import changelog_files, load_changelog
from nodus.services.external.release_signature import public_key_text, signature_of, verified
from nodus.ui.navigation import PageId
from nodus.ui.qt_language import has_qt_texts
from nodus.ui.shell.main_window import MainWindow
from nodus.ui.theme.design import FONT_FAMILY

FLAG = "--smoke-test"

logger = logging.getLogger(__name__)


def changelog_problems() -> list[str]:
    """The changelogs the built program lacks: the news are read in Nodus's language."""
    return [
        f"the {language.value} changelog is missing"
        for language, files in changelog_files().items()
        if not any(file.is_file() for file in files)
    ]


def stylesheet_problems(stylesheet: str) -> list[str]:
    """The images the stylesheet names by path that are not there, such as the arrow of
    a drop-down field: Qt only warns on the console, which the built program has not."""
    paths = dict.fromkeys(re.findall(r"url\(([^;}\n]+)\)", stylesheet))
    return [f"the stylesheet image {path} is missing" for path in paths if not Path(path).is_file()]


def language_problems() -> list[str]:
    """The files a language needs that the built program lacks: Nodus's catalog for
    each language but Spanish, and Qt's own texts where Qt does not speak it already."""
    problems = []
    for language in Language:
        if not has_catalog(language):
            problems.append(f"the {language.value} catalog of Nodus's texts is missing")
        if not has_qt_texts(language):
            problems.append(f"Qt's {language.value} texts are missing")
    return problems


def signature_problems() -> list[str]:
    """Whether the built program can check a release's signature: without the library
    or its compiled part, it would refuse every update from then on."""
    try:
        key = Ed25519PrivateKey.generate()
        verified(b"{}", signature_of(b"{}", key), (public_key_text(key),))
    except Exception as error:  # noqa: BLE001 - whatever it lacks, it is told
        return [f"updates cannot be checked: {error!r}"]
    return []


def window_problems(window: MainWindow) -> list[str]:
    """What the built program may lack, each told in one line; none when it is whole."""
    problems = []
    if not window.isVisible():
        problems.append("the window did not open")
    if b"svg" not in QImageReader.supportedImageFormats():
        problems.append("Qt's SVG plugin is missing: the icons do not show")
    if QFontInfo(QFont(FONT_FAMILY)).family() != FONT_FAMILY:
        problems.append(f"the {FONT_FAMILY} font is missing: text takes another font's room")
    app = QApplication.instance()
    assert isinstance(app, QApplication)  # the smoke test runs inside the GUI app
    problems.extend(stylesheet_problems(app.styleSheet()))
    problems.extend(language_problems())
    if not any(entry.version == __version__ for entry in load_changelog(SOURCE_LANGUAGE)):
        problems.append(f"the changelog has no section for {__version__}")
    problems.extend(changelog_problems())
    problems.extend(signature_problems())
    for page_id in PageId:
        try:
            window.show_page(page_id)
        except Exception as error:  # noqa: BLE001 - every page is tried, each told
            logger.error("Page %s did not open", page_id.name, exc_info=error)
            problems.append(f"page {page_id.name} did not open: {error!r}")
    return problems


class SmokeTest:
    """One run of ``--smoke-test``: its data folder, the errors raised meanwhile and the
    exit code.

    The data folder is ``NODUS_DATA_DIR`` when set, so the workflow can print the log
    afterwards; otherwise a temporary one, removed at the end.
    """

    def __init__(self) -> None:
        override = os.environ.get(AppPaths.DATA_DIR_ENV_VAR)
        self._temporary: tempfile.TemporaryDirectory[str] | None = None
        if override:
            folder = override
        else:
            self._temporary = tempfile.TemporaryDirectory(
                prefix="nodus-smoke-test-", ignore_cleanup_errors=True
            )
            folder = self._temporary.name
        self.paths = AppPaths(Path(folder))
        self.problems: list[str] = []
        self._previous: tuple[Any, Any] | None = None

    def install(self) -> None:
        """Records the errors nothing caught, instead of showing them in a dialog that
        nobody would close."""
        self._previous = (sys.excepthook, threading.excepthook)
        sys.excepthook = self._on_error
        threading.excepthook = lambda args: self._on_error(
            args.exc_type, args.exc_value, args.exc_traceback
        )

    def _on_error(
        self,
        kind: type[BaseException],
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        logger.error("Unexpected error", exc_info=error)  # its traceback is ``trace``
        self.problems.append(f"unexpected {kind.__name__}: {error}")

    def finish(self, app: QApplication, window: MainWindow) -> None:
        """Checks the open window and ends the run with its exit code."""
        self.problems.extend(window_problems(window))
        for problem in self.problems:
            logger.error("Smoke test: %s", problem)
        logger.info("Smoke test %s", "failed" if self.problems else "passed")
        app.exit(1 if self.problems else 0)

    def close(self) -> None:
        """Puts the error hooks back and removes the temporary data folder."""
        if self._previous is not None:
            sys.excepthook, threading.excepthook = self._previous
            self._previous = None
        if self._temporary is not None:
            self._temporary.cleanup()
