"""Where the window is: each page built once, when first shown, and the way back."""

import pytest

from nodus.ui.navigation import DetailId, PageId
from nodus.ui.pages.base.page import Page
from nodus.ui.shell.navigator import Navigator


@pytest.fixture
def asked():
    """What the pages asked of the window, by the name of their signal."""
    return []


@pytest.fixture
def navigator(qtbot, services, event_bus, theme_manager, asked):
    requests = {
        name: (lambda *args, name=name: asked.append(name))
        for name in ("new_transaction_requested", "tour_requested", "help_requested")
    }
    navigator = Navigator(services, event_bus, theme_manager, requests)
    qtbot.addWidget(navigator.stack)
    return navigator


def test_a_page_is_built_once_when_first_asked_for(navigator):
    assert navigator.stack.findChildren(Page) == []

    accounts = navigator.page(PageId.ACCOUNTS)

    assert navigator.page(PageId.ACCOUNTS) is accounts
    assert navigator.stack.findChildren(Page) == [accounts]


def test_showing_a_page_says_which_one(qtbot, navigator):
    with qtbot.waitSignal(navigator.shown) as shown:
        navigator.show_page(PageId.TAGS)

    assert shown.args == [PageId.TAGS]
    assert navigator.current_page is navigator.page(PageId.TAGS)
    assert navigator.current_page_id is PageId.TAGS


def test_a_detail_counts_as_its_list(qtbot, navigator, pesos):
    with qtbot.waitSignal(navigator.shown) as shown:
        navigator.show_detail(DetailId.ACCOUNT, pesos.id)

    assert shown.args == [PageId.ACCOUNTS]
    assert navigator.current_page is navigator.detail(DetailId.ACCOUNT)
    assert navigator.current_page_id is PageId.ACCOUNTS


def test_back_and_forward(navigator):
    navigator.show_page(PageId.ACCOUNTS)
    navigator.show_page(PageId.TAGS)

    navigator.go_back()
    assert navigator.current_page_id is PageId.ACCOUNTS

    navigator.go_forward()
    assert navigator.current_page_id is PageId.TAGS


def test_a_page_asks_the_window_through_its_requests(navigator, asked):
    navigator.page(PageId.SETTINGS).help_requested.emit()

    assert asked == ["help_requested"]


def test_a_page_leads_to_another_by_itself(navigator):
    navigator.page(PageId.TRANSACTIONS).navigate_requested.emit(PageId.ACCOUNTS)

    assert navigator.current_page_id is PageId.ACCOUNTS


def test_finding_on_a_page_without_a_search_goes_to_transactions(navigator):
    navigator.show_page(PageId.DASHBOARD)

    navigator.focus_search()

    assert navigator.current_page_id is PageId.TRANSACTIONS
