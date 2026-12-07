"""Ayuda beside the page: it folds the sidebar when the page would be cut, unless the
user moved the sidebar by hand while it is open."""

from nodus.ui.navigation import PageId


def narrow_with_ayuda(qtbot, window):
    """Inicio too wide for its window once Ayuda opens: the sidebar folds for it."""
    page = window.page(PageId.DASHBOARD)
    page.net_worth_card.setMinimumWidth(560)  # as wide as it gets with long figures
    window.resize(1100, 900)
    page.refresh()
    window.toggle_help()
    qtbot.waitUntil(lambda: window.sidebar.is_collapsed)


def test_a_sidebar_unfolded_by_hand_stays_unfolded_while_ayuda_is_open(qtbot, window, pesos):
    narrow_with_ayuda(qtbot, window)

    window.sidebar.collapse_button.click()  # unfolded by hand: the user's choice now
    window.resize(1120, 900)  # what would fold it again
    window.show_page(PageId.DASHBOARD)
    qtbot.wait(50)  # the room is made after the layout settles, on a zero timer

    assert not window.sidebar.is_collapsed


def test_closing_ayuda_gives_the_choice_back(qtbot, window, pesos):
    narrow_with_ayuda(qtbot, window)
    window.sidebar.collapse_button.click()
    window.toggle_help()

    window.toggle_help()  # open again: folding is automatic once more

    qtbot.waitUntil(lambda: window.sidebar.is_collapsed)
