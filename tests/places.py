"""Every page and detail of the window, for the tests that check something on each one
(names and targets for a screen reader, amounts hidden by the eye)."""

from collections.abc import Iterator

from PySide6.QtWidgets import QApplication

from nodus.ui.navigation import DetailId, PageId
from nodus.ui.shell.main_window import MainWindow


def settle() -> None:
    for _ in range(5):
        QApplication.processEvents()


def every_place(window: MainWindow) -> Iterator[tuple[str, MainWindow]]:
    """Shows each page, then the first record of each detail, with its name."""
    for page_id in PageId:
        window.show_page(page_id)
        settle()
        yield page_id.name, window
    for detail in DetailId:
        window.show_detail(detail, 1)
        settle()
        yield detail.name, window
