"""The four changes of the window's layout have a brief transition: a new page, Ayuda
opening or closing and the selection bar fade in over a picture of what was there; the
sidebar's width moves. The new state is there from the first moment, under a layer the
mouse goes through, and «Reducir animaciones» drops the transition altogether."""

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtWidgets import QLabel, QWidget

from nodus.ui.navigation import DetailId, PageId
from nodus.ui.pages.categories_page import CategoryRow
from nodus.ui.shell.sidebar import Sidebar
from nodus.ui.theme.design import Motion
from nodus.ui.widgets.cross_fade import CrossFadeLayer


def layers(area: QWidget) -> list[CrossFadeLayer]:
    """The fading layers shown over ``area``."""
    return [layer for layer in area.findChildren(CrossFadeLayer) if layer.isVisible()]


def ink_left(sidebar: Sidebar, part: QWidget) -> int:
    """The first column of ``part`` (in the sidebar) where something is drawn."""
    image = sidebar.grab().toImage()
    background = image.pixelColor(1, image.height() // 2).lightness()
    area = QRect(part.mapTo(sidebar, QPoint(0, 0)), part.size())
    return next(
        x
        for x in range(area.left(), area.right())
        if any(
            abs(image.pixelColor(x, y).lightness() - background) > 40
            for y in range(area.top() + 4, area.bottom() - 4)
        )
    )


def stack(window) -> QWidget:
    return window.current_page.parentWidget()


def body(window) -> QWidget:
    """What holds the sidebar, the page and Ayuda."""
    return window.centralWidget()


def choose(page, *names: str) -> None:
    rows = [row for row in page.findChildren(CategoryRow) if row.isVisibleTo(page)]
    for name in names:
        row = next(r for r in rows if r.category.name == name)
        row.check_box.setChecked(True)


@pytest.fixture
def categories(window):
    window.show_page(PageId.CATEGORIES)
    return window.current_page


class TestPageChange:
    def test_the_new_page_shows_through_a_fading_picture_of_the_old(
        self, qtbot, window, animations
    ):
        window.show_page(PageId.TRANSACTIONS)

        assert window.current_page_id is PageId.TRANSACTIONS  # there already
        [layer] = layers(stack(window))
        assert layer.geometry() == stack(window).rect()
        assert layer.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        qtbot.waitUntil(lambda: not layers(stack(window)), timeout=Motion.FAST * 10)

    def test_a_records_page_fades_in_too(self, window, pesos, animations):
        window.show_detail(DetailId.ACCOUNT, pesos.id)

        assert len(layers(stack(window))) == 1

    def test_changes_one_after_another_leave_a_single_layer(self, window, animations):
        window.show_page(PageId.TRANSACTIONS)
        window.show_page(PageId.CATEGORIES)
        window.show_page(PageId.BUDGETS)

        assert len(layers(stack(window))) == 1

    def test_the_page_already_shown_does_not_fade(self, window, animations):
        window.show_page(window.current_page_id)

        assert layers(stack(window)) == []


class TestSidebar:
    def test_it_folds_at_once_and_its_width_follows(self, qtbot, window, animations):
        sidebar = window.sidebar

        sidebar.toggle_collapsed()

        assert sidebar.is_collapsed
        qtbot.wait(Motion.LAYOUT // 3)
        assert Sidebar.COLLAPSED_WIDTH < sidebar.width() < Sidebar.WIDTH
        qtbot.waitUntil(lambda: sidebar.width() == Sidebar.COLLAPSED_WIDTH)

    def test_it_unfolds_the_same_way(self, qtbot, window, animations):
        sidebar = window.sidebar
        sidebar.set_collapsed(True, animated=False)

        sidebar.toggle_collapsed()

        assert not sidebar.is_collapsed
        qtbot.waitUntil(lambda: sidebar.width() == Sidebar.WIDTH)

    @pytest.mark.parametrize("page_id", [PageId.ACCOUNTS, PageId.SETTINGS])
    def test_icons_and_logo_stay_put_while_it_folds(self, qtbot, window, page_id):
        """They sit where the folded sidebar centers them, folded or not: only the
        names come and go, so nothing jumps at the end of the fold."""
        sidebar = window.sidebar
        places = []
        for collapsed in (False, True):
            sidebar.set_collapsed(collapsed, animated=False)
            qtbot.wait(1)
            places.append(
                (ink_left(sidebar, sidebar.nav_button(page_id)), ink_left(sidebar, sidebar.logo))
            )

        assert places[0] == places[1]

    @pytest.mark.parametrize("width", [180, 120, 80])
    def test_while_it_narrows_the_texts_are_cut_where_they_stand(self, qtbot, window, width):
        """Halfway through the fold the names are still there, cut by the edge like a
        curtain: none is pushed over its icon or the logo."""
        sidebar = window.sidebar
        sidebar.setFixedWidth(width)
        qtbot.wait(1)

        logo, name = sidebar.logo.findChildren(QLabel)
        assert name.geometry().left() > logo.geometry().right()
        footer = sidebar.findChild(QLabel, "SidebarFooter")
        assert footer.geometry().right() < sidebar.collapse_button.geometry().left()

    def test_the_window_opens_with_the_sidebar_as_it_was_left(
        self, qtbot, services, event_bus, theme_manager, animations
    ):
        from nodus.ui.shell.main_window import MainWindow

        services.settings.set_tour_offered(True)
        services.settings.set_sidebar_collapsed(True)
        window = MainWindow(services, event_bus, theme_manager)
        qtbot.addWidget(window)
        window.show()

        assert window.sidebar.width() == Sidebar.COLLAPSED_WIDTH


class TestHelp:
    def test_opening_and_closing_fade_the_page_and_ayuda_not_the_sidebar(
        self, qtbot, window, animations
    ):
        window.toggle_help()

        [layer] = layers(body(window))
        assert window.help_panel.isVisible()
        assert layer.geometry().left() >= window.sidebar.geometry().right()
        assert layer.geometry().right() == body(window).rect().right()

        window.toggle_help()

        assert not window.help_panel.isVisible()
        assert len(layers(body(window))) == 1


class TestSelectionBar:
    def test_the_bar_fades_in_over_the_header_only_when_it_comes(
        self, qtbot, categories, animations
    ):
        header = categories.header
        choose(categories, "Ocio")
        assert layers(header) == []

        choose(categories, "Ropa")
        assert categories.selection_bar.isVisibleTo(categories)
        assert len(layers(header)) == 1

        qtbot.waitUntil(lambda: not layers(header), timeout=Motion.FAST * 10)
        choose(categories, "Salud")
        assert layers(header) == []  # only the count changed


def test_with_less_motion_every_change_is_immediate(window, categories):
    """``no_animations`` stands for «Reducir animaciones»: ``motion_ms`` gives 0."""
    window.show_page(PageId.TRANSACTIONS)
    window.toggle_help()
    window.toggle_help()
    window.sidebar.toggle_collapsed()
    window.show_page(PageId.CATEGORIES)
    choose(categories, "Ocio", "Ropa")

    assert window.findChildren(CrossFadeLayer) == []
    assert window.sidebar.width() == Sidebar.COLLAPSED_WIDTH
