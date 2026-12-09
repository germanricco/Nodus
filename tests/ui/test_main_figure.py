"""A page shows at most one hero figure, the answer to its question, and the boxes under
it are all alike. The hero reads at a glance, and how much it moved shows the same way
on every page."""

from datetime import date

import pytest
from demo_data import load_demo_data
from factories import ars, usd
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea

from nodus.ui.navigation import DetailId, PageId
from nodus.ui.pages.base.transaction_list_view import TransactionListView
from nodus.ui.theme.design import SEMIBOLD, Chart, Layout, TextRole
from nodus.ui.theme.theme_manager import active_theme
from nodus.ui.widgets.change_badge import ChangeNote
from nodus.ui.widgets.charts.line_chart import LineChart
from nodus.ui.widgets.charts.stacked_bar_chart import StackedBarChart
from nodus.ui.widgets.figure_row import FigureRow
from nodus.ui.widgets.figure_tile import FigureTile
from nodus.ui.widgets.hero_figure import HeroFigure, split_cents
from nodus.ui.widgets.money_label import MoneyLabel


def shown(page, kind) -> list:
    """The widgets of ``kind`` on view: a hidden tab of Análisis has its own."""
    return [w for w in page.findChildren(kind) if w.isVisibleTo(page)]


def test_every_box_has_the_same_size_of_figure_and_the_hero_a_larger_one(qtbot):
    tiles = [FigureTile(caption, QLabel("$ 1")) for caption in ("Entró", "Salió")]
    hero = HeroFigure("Saldo", QLabel("$ 1"))
    for widget in (*tiles, hero):
        qtbot.addWidget(widget)
    assert {tile.value.objectName() for tile in tiles} == {"StatValue"}
    assert hero.value.objectName() == "StatValueHero"


def test_every_page_has_at_most_one_hero_figure(window, event_bus, services):
    load_demo_data(services, date.today())
    event_bus.emit_all()
    visits = [(page_id,) for page_id in PageId] + [
        (DetailId.ACCOUNT, services.accounts.list_accounts()[0].id),
        (DetailId.CATEGORY, services.categories.list_categories()[0].id),
        (DetailId.GOAL, services.goals.list_goals()[0].id),
        (DetailId.PAYEE, services.payees.list_payees()[0].id),
    ]
    with_hero = []
    for visit in visits:
        if len(visit) == 1:
            window.show_page(visit[0])
        else:
            window.show_detail(*visit)
        heroes = shown(window.current_page, HeroFigure)
        assert len(heroes) <= 1, visit
        if heroes:
            with_hero.append(visit[0])
    # The pages whose question has one answer; Análisis shows peers, all in boxes.
    assert {
        PageId.RECURRING,
        DetailId.ACCOUNT,
        DetailId.CATEGORY,
        DetailId.GOAL,
        DetailId.PAYEE,
    } <= set(with_hero)
    assert PageId.ANALYSIS not in with_hero


def test_every_box_sits_in_a_row_that_wraps(window, event_bus, services):
    """No page lines its boxes up in a fixed row: in a narrow window they would all be
    squeezed side by side instead of going onto a second row."""
    load_demo_data(services, date.today())
    event_bus.emit_all()
    for page_id in PageId:
        window.show_page(page_id)
        for tile in window.current_page.findChildren(FigureTile):
            assert isinstance(tile.parentWidget(), FigureRow), (page_id, tile.caption)
    for detail in DetailId:
        page = window.detail(detail)
        for tile in page.findChildren(FigureTile):
            assert isinstance(tile.parentWidget(), FigureRow), (detail, tile.caption)


def test_in_a_short_window_a_record_page_scrolls_instead_of_squeezing(window, event_bus, services):
    """The page of an account, a category, a payee, a tag or a goal keeps the height of
    its chart and of its movements in the shortest window: the page scrolls, as the lists
    do, so nothing is squeezed out of shape."""
    load_demo_data(services, date.today())
    event_bus.emit_all()
    window.resize(window.minimumSize())
    housing = next(c for c in services.categories.list_categories() if c.name == "Vivienda")
    visits = [
        (DetailId.ACCOUNT, services.accounts.list_accounts()[0].id),
        (DetailId.CATEGORY, housing.id),
        (DetailId.PAYEE, services.payees.list_payees()[0].id),
        (DetailId.TAG, services.tags.list_tags()[0].id),
        (DetailId.GOAL, services.goals.list_goals()[0].id),
    ]
    for visit in visits:
        window.show_detail(*visit)
        QApplication.processEvents()
        page = window.current_page
        hero = shown(page, HeroFigure)[0]
        assert any(area.isAncestorOf(hero) for area in page.findChildren(QScrollArea)), visit
        for chart in shown(page, LineChart) + shown(page, StackedBarChart):
            assert chart.height() == Chart.DETAIL_HEIGHT, visit
        for movements in shown(page, TransactionListView):
            assert movements.height() >= Layout.DETAIL_LIST_MIN_HEIGHT, visit


def test_a_record_with_no_movements_shows_its_message_without_an_empty_card(window, pesos):
    window.resize(1280, 1000)
    window.show_detail(DetailId.ACCOUNT, pesos.id)
    QApplication.processEvents()
    page = window.current_page

    assert page.list_view.empty_state.isVisibleTo(page)
    assert page.list_view.height() < Layout.DETAIL_LIST_MIN_HEIGHT


class TestHeroFigureLooks:
    """The hero figure reads at a glance: semibold like every other figure, larger than
    the page title, its cents smaller so the whole units come first."""

    def test_it_is_semibold_and_larger_than_the_title(self):
        assert TextRole.DISPLAY.weight == SEMIBOLD
        assert TextRole.DISPLAY.size == 30
        assert TextRole.DISPLAY.size > TextRole.TITLE.size

    @pytest.mark.parametrize(
        ("text", "parts"),
        [
            ("$\xa0905.126,00", ("$\xa0905.126", ",00")),
            ("-$\xa0300,50", ("-$\xa0300", ",50")),
            ("≈ US$\xa01.000,25", ("≈ US$\xa01.000", ",25")),
            ("$\xa0••••", None),  # hidden: nothing to split
            ("$\xa08,8 M", None),  # shortened to fit
            ("Sin movimientos", None),
        ],
    )
    def test_the_cents_are_split_from_the_units(self, text, parts):
        assert split_cents(text) == parts

    def test_in_english_the_cents_follow_the_point(self, english):
        assert split_cents("$905,126.00") == ("$905,126", ".00")

    def test_smaller_cents_leave_the_text_whole(self, qtbot):
        """A screen reader, a search or a test read the label's text: only its painting
        changes."""
        value = QLabel("$\xa0905.126,00")
        hero = HeroFigure("Saldo", value)
        qtbot.addWidget(hero)
        hero.show()
        hero.value.repaint()

        assert hero.value.text() == "$\xa0905.126,00"
        assert hero.value.textFormat() != Qt.TextFormat.RichText

    def test_the_cents_are_painted_smaller_than_the_units(self, qtbot):
        """The same figure takes less width painted by the hero than as plain text."""
        hero = HeroFigure("Saldo", QLabel("$\xa0905.126,00"))
        qtbot.addWidget(hero)
        font = hero.value.font()
        font.setPointSize(TextRole.DISPLAY.size)  # as the stylesheet sizes it
        hero.value.setFont(font)
        hero.resize(600, 100)
        hero.show()
        plain = hero.value.fontMetrics().horizontalAdvance(hero.value.text())

        assert hero.cents.painted_width() < plain

    def test_neutral_cents_are_muted_and_colored_ones_keep_their_color(self, qtbot):
        neutral, negative = MoneyLabel(ars("100")), MoneyLabel(ars("-100"))
        heroes = [HeroFigure("Saldo", neutral), HeroFigure("Saldo", negative)]
        for hero in heroes:
            qtbot.addWidget(hero)

        muted = QColor(active_theme().text_muted)
        assert heroes[0].cents.cents_color() == muted
        assert heroes[1].cents.cents_color() != muted


class TestChangeNote:
    """How much a hero figure moved: a pill with arrow and sign right under it, and what it
    compares with beside it, the same on Inicio, an account and a goal."""

    @pytest.mark.parametrize(
        ("change", "badge", "tone"),
        [
            (usd("50"), "↗ +US$\xa050,00", "good"),
            (usd("-150"), "↘ -US$\xa0150,00", "bad"),
        ],
    )
    def test_a_money_change_is_a_pill_with_its_month(self, qtbot, change, badge, tone):
        note = ChangeNote()
        qtbot.addWidget(note)
        note.set_money_change(change, hidden=False)

        assert note.badge.text() == badge
        assert note.badge.property("tone") == tone
        assert not note.badge.isHidden()
        assert note.caption.text() == "este mes"

    def test_without_a_change_it_says_so_without_a_pill(self, qtbot):
        note = ChangeNote()
        qtbot.addWidget(note)
        note.set_money_change(usd("0"), hidden=False)

        assert note.badge.isHidden()
        assert note.caption.text() == "Sin cambios este mes"

    def test_with_nothing_to_compare_it_is_hidden(self, qtbot):
        note = ChangeNote()
        qtbot.addWidget(note)
        note.set_money_change(None, hidden=False)

        assert note.isHidden()

    def test_hidden_amounts_keep_the_arrow_and_the_sign(self, qtbot):
        note = ChangeNote()
        qtbot.addWidget(note)
        note.set_money_change(ars("-1500"), hidden=True)

        assert note.badge.text() == "↘ -$\xa0••••"

    def test_every_hero_with_a_change_shows_it_under_the_figure(self, window, event_bus, services):
        load_demo_data(services, date.today())
        event_bus.emit_all()
        window.resize(1280, 1000)
        visits = [
            (PageId.DASHBOARD,),
            (DetailId.ACCOUNT, services.accounts.list_accounts()[0].id),
            (DetailId.GOAL, services.goals.list_goals()[0].id),
        ]
        for visit in visits:
            if len(visit) == 1:
                window.show_page(visit[0])
            else:
                window.show_detail(*visit)
            QApplication.processEvents()
            page = window.current_page
            notes = shown(page, ChangeNote)
            assert len(notes) == 1, visit
            figure = next(
                label
                for label in page.findChildren(QLabel)
                if label.objectName() == "StatValueHero" and label.isVisibleTo(page)
            )
            figure_bottom = figure.mapTo(page, figure.rect().bottomLeft()).y()
            note_top = notes[0].mapTo(page, notes[0].rect().topLeft()).y()
            assert note_top >= figure_bottom, visit
            figure_left = figure.mapTo(page, figure.rect().topLeft()).x()
            assert notes[0].mapTo(page, notes[0].rect().topLeft()).x() == figure_left, visit
