"""What a screen reader and a hand need on every page: a name for every button that
shows only an icon, a different name for buttons that act on different things, and
targets of at least 24×24 px (WCAG 2.2, 2.4.6 and 2.5.8)."""

from collections import Counter

from places import every_place, settle
from PySide6.QtWidgets import QAbstractButton, QCheckBox, QWidget

from nodus.models.transaction import TransactionType
from nodus.ui.navigation import PageId
from nodus.ui.shell.main_window import MainWindow

TARGET = 24


def describe(widget: QWidget) -> str:
    return f"{type(widget).__name__}#{widget.objectName()} {widget.toolTip()!r}"


def unnamed(root: QWidget) -> list[str]:
    return [
        describe(button)
        for button in root.findChildren(QAbstractButton)
        if button.isVisible() and not button.text() and not button.accessibleName()
    ]


def repeated(window: MainWindow) -> list[str]:
    """Names that more than one visible button on the page answers to: a screen reader
    could not tell which one it is on."""
    names = Counter(
        button.accessibleName() or button.text()
        for button in window.current_page.findChildren(QAbstractButton)
        if button.isVisible() and (button.accessibleName() or button.text())
    )
    return [name for name, count in names.items() if count > 1]


def small(root: QWidget) -> list[str]:
    """Targets under 24 px; a check box counts its box with its text, all of it clicks."""
    found = []
    for widget in root.findChildren(QAbstractButton):
        if not widget.isVisible():
            continue
        size = widget.size()
        if size.width() < TARGET or size.height() < TARGET:
            found.append(f"{describe(widget)} {size.width()}×{size.height()}")
    return found


def first_places(full: MainWindow, check) -> dict[str, str]:
    """Each problem once, with the first page it shows on."""
    found: dict[str, str] = {}
    for name, window in every_place(full):
        for problem in check(window):
            found.setdefault(problem, name)
    return found


def test_every_icon_button_has_a_name(full):
    assert first_places(full, unnamed) == {}


def test_no_two_buttons_on_a_page_share_a_name(full):
    assert first_places(full, repeated) == {}


def test_every_target_is_at_least_24_px(full):
    assert first_places(full, small) == {}


def test_a_check_box_is_a_target_too():
    assert issubclass(QCheckBox, QAbstractButton)


def test_a_short_window_scrolls_the_help_instead_of_squeezing_its_topics(window):
    """A button's minimum target must not become the least it can be squeezed to."""
    window.resize(1000, 520)
    window.show_help()
    settle()

    squeezed = [
        button.text()
        for button in window.help_panel.findChildren(QAbstractButton)
        if button.isVisible() and button.height() < button.sizeHint().height()
    ]
    assert squeezed == []


def test_subcategories_named_alike_under_different_parents_have_their_own_names(full):
    """«Varios» under «Hogar» and under «Viajes» are two categories: their menu and box
    say which one, so a screen reader tells them apart."""
    categories = full.services.categories
    for parent_name in ("Hogar", "Viajes"):
        parent = categories.create(parent_name, TransactionType.EXPENSE, "#000000")
        categories.create("Varios", TransactionType.EXPENSE, "#000000", parent_id=parent.id)
    full.show_page(PageId.CATEGORIES)
    settle()
    assert repeated(full) == []
