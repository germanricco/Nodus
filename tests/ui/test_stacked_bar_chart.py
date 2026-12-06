"""The stacked bars of the analysis trends."""

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt

from nodus.ui.theme.theme import LIGHT
from nodus.ui.widgets.charts.stacked_bar_chart import StackedBar, StackedBarChart, StackSegment

# The chart is 400 x 260 and its bars sit between TOP (18) and 260 - BOTTOM (22).
WIDTH, HEIGHT = 400, 260


def bar(label: str, *pieces: tuple[int, float]) -> StackedBar:
    segments = tuple(StackSegment(key, f"#00{key:02d}00", value) for key, value in pieces)
    return StackedBar(label, segments, label, ())


def make_chart(qtbot) -> StackedBarChart:
    chart = StackedBarChart(LIGHT, lambda cents: f"$ {cents / 100:.0f}")
    qtbot.addWidget(chart)
    chart.resize(WIDTH, HEIGHT)
    chart.show()
    qtbot.waitExposed(chart)
    return chart


def test_pieces_stack_from_the_baseline(qtbot):
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 300), (2, 100)), bar("Nov", (1, 200))])

    first, second = (rect for _segment, rect in chart.pieces_of(0))

    baseline = HEIGHT - StackedBarChart.BOTTOM  # nothing negative
    assert first.bottom() == pytest.approx(baseline)
    assert second.bottom() == pytest.approx(first.top())
    assert second.top() == pytest.approx(StackedBarChart.TOP)  # the tallest bar fills the room


def test_negative_bars_hang_below_the_baseline(qtbot):
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 300)), bar("Nov", (1, -100))])

    ((_segment, up),) = chart.pieces_of(0)
    ((_segment, rect),) = chart.pieces_of(1)

    assert rect.top() == pytest.approx(up.bottom())  # both start at the baseline
    assert rect.height() == pytest.approx(up.height() / 3)
    # The chart reaches down to its lowest guide, a round step past the bar.
    assert rect.bottom() <= HEIGHT - StackedBarChart.BOTTOM


def test_average_line_widens_the_scale(qtbot):
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 100))], average=200)

    ((_segment, rect),) = chart.pieces_of(0)

    # The line, twice the bar's height over the baseline, reaches the top of the room.
    assert rect.bottom() - 2 * rect.height() == pytest.approx(StackedBarChart.TOP)
    chart.grab()


def test_the_average_label_sits_over_a_bar_that_stays_under_the_line(qtbot):
    """No bar rises through it: the last month went over, so it moves to the one before."""
    chart = make_chart(qtbot)
    chart.set_bars([bar("Sep", (1, 100)), bar("Oct", (1, 150)), bar("Nov", (1, 300))], average=200)

    assert chart.average_label_right() == pytest.approx(chart.slots()[1].right())


def test_the_average_label_ends_at_the_edge_when_the_last_bar_is_under_it(qtbot):
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 300)), bar("Nov", (1, 100))], average=200)

    assert chart.average_label_right() == pytest.approx(chart.slots()[1].right())


def test_pieces_resize_by_category_and_new_months_grow(qtbot):
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 100), (2, 50))])

    chart.set_bars([bar("Oct", (2, 150), (3, 40))])
    assert chart.values_at(0.5) == [[100, 20]]  # 2 goes 50 → 150, 3 grows from 0

    chart.set_bars([bar("Oct", (1, 10)), bar("Nov", (1, 20))])
    assert chart.values_at(0.5) == [[5], [10]]


def test_months_keep_their_pieces_when_the_period_moves(qtbot):
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 100)), bar("Nov", (1, 40))])

    chart.set_bars([bar("Nov", (1, 40)), bar("Dic", (1, 80))])

    assert chart.values_at(0) == [[40], [0]]


def test_click_reports_the_month_and_category(qtbot):
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 300), (2, 100)), bar("Nov", (1, 200))])
    baseline = chart.pieces_of(0)[0][1].bottom()
    oct_x = WIDTH / 4

    assert chart.segment_at(QPointF(oct_x, baseline - 5)) == (0, 1)
    assert chart.segment_at(QPointF(oct_x, StackedBarChart.TOP + 5)) == (0, 2)
    with qtbot.waitSignal(chart.clicked) as clicked:
        qtbot.mouseClick(chart, Qt.MouseButton.LeftButton, pos=QPoint(int(oct_x), 5))
    assert clicked.args == [0, None]  # above the bar: the whole month

    qtbot.mouseMove(chart, QPoint(int(WIDTH * 0.75), 100))
    assert chart.hover_index == 1
    chart.grab()


def test_a_month_that_opens_something_shows_the_hand(qtbot):
    """A month with bars, on a chart whose click a page listens to, shows the hand and
    takes the click; an empty month, or a chart nobody listens to, does neither."""
    chart = make_chart(qtbot)
    chart.set_bars([bar("Oct", (1, 300)), bar("Nov")])
    oct_point, nov_point = QPoint(WIDTH // 4, 100), QPoint(WIDTH * 3 // 4, 100)

    qtbot.mouseMove(chart, oct_point)
    assert chart.cursor().shape() != Qt.CursorShape.PointingHandCursor  # nobody listens

    opened = []
    chart.clicked.connect(lambda index, _key: opened.append(index))
    qtbot.mouseMove(chart, nov_point)
    assert chart.cursor().shape() != Qt.CursorShape.PointingHandCursor  # empty month
    qtbot.mouseMove(chart, oct_point)
    assert chart.cursor().shape() == Qt.CursorShape.PointingHandCursor

    qtbot.mouseClick(chart, Qt.MouseButton.LeftButton, pos=nov_point)
    qtbot.mouseClick(chart, Qt.MouseButton.LeftButton, pos=oct_point)
    assert opened == [0]
