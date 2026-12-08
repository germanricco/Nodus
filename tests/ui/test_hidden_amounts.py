"""With the eye closed no screen shows an amount: not a figure, a list, a chart nor the
bell. Percents, bars and exchange rates stay, they say nothing of how much there is."""

import re
from collections.abc import Iterator

from places import every_place, settle
from PySide6.QtCore import QModelIndex, Qt
from PySide6.QtWidgets import QAbstractButton, QAbstractItemView, QLabel, QWidget

from nodus.models.currency import Currency
from nodus.models.transaction_filter import TransactionFilter
from nodus.ui.pages.analysis.analysis_page import AnalysisPage
from nodus.ui.shell.main_window import MainWindow
from nodus.ui.widgets.charts.chart_base import BarColumnsChart
from nodus.ui.widgets.charts.line_chart import LineChart

SYMBOLS = "|".join(re.escape(c.symbol) for c in sorted(Currency, key=lambda c: -len(c.symbol)))
AMOUNT = re.compile(rf"(?:{SYMBOLS})\s?[-+]?\d")
# «US$ 1 = $ 1.215,50» and «… → $ 1.580,00», or «US$ 1 =» before the field to type one: a
# rate, public and not the user's money.
RATE = re.compile(
    rf"(?:{SYMBOLS})\s1\s=(?:\s(?:{SYMBOLS})\s[\d.,]+(?:\s→\s(?:{SYMBOLS})\s[\d.,]+)?)?"
)
SAMPLE = 123_456_789.0  # a value for a chart's axis and tooltip formatters


def amounts_in(text: str) -> bool:
    return bool(AMOUNT.search(RATE.sub("", text)))


def close_the_eye(window: MainWindow) -> None:
    window.toggle_amounts_hidden()
    assert window.services.settings.amounts_hidden()
    settle()


def places(window: MainWindow) -> Iterator[tuple[str, MainWindow]]:
    """Every page and detail, and each tab of Analysis."""
    for name, shown in every_place(window):
        page = shown.current_page
        if isinstance(page, AnalysisPage):
            for index in range(len(page.views)):
                page.tabs.set_index(index)
                settle()
                yield f"{name}/{index}", shown
        else:
            yield name, shown


def model_texts(view: QAbstractItemView) -> Iterator[str]:
    model = view.model()
    if model is None:
        return
    for row in range(model.rowCount()):
        for column in range(model.columnCount()):
            index = model.index(row, column, QModelIndex())
            for role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
                value = model.data(index, role)
                if isinstance(value, str):
                    yield value


def page_texts(page: QWidget) -> Iterator[str]:
    """What can be read on the page: labels, buttons and their tooltips, and the rows of
    its tables."""
    for widget in page.findChildren(QWidget):
        if not widget.isVisible():
            continue
        if isinstance(widget, (QLabel, QAbstractButton)):
            yield widget.text()
        if widget.toolTip():
            yield widget.toolTip()
        if isinstance(widget, QAbstractItemView):
            yield from model_texts(widget)


def chart_texts(page: QWidget) -> Iterator[str]:
    """What a chart would write: its axis (and the average, written the same way) and
    its tooltips."""
    for chart in page.findChildren(BarColumnsChart):
        if chart.isVisible():
            yield chart.axis_text(SAMPLE)
            for column in chart.columns():
                yield from column.tooltip_lines
    for line_chart in page.findChildren(LineChart):
        if line_chart.isVisible():
            yield line_chart.axis_text(SAMPLE)
            yield line_chart.value_text(SAMPLE)


def notes(window: MainWindow) -> list[str]:
    """The notes of the movements: the user's own words, shown as written, even when they
    name an amount (a dollar charge paid in pesos keeps its dollars in the note)."""
    transactions = window.services.transactions.list_transactions(TransactionFilter())
    return sorted({t.note for t in transactions if t.note}, key=len, reverse=True)


def shown_amounts(window: MainWindow, texts) -> dict[str, str]:
    """The first amount each screen shows, with the screen."""
    found: dict[str, str] = {}
    written = notes(window)
    for name, shown in places(window):
        for text in texts(shown.current_page):
            for note in written:
                text = text.replace(note, "")
            if amounts_in(text):
                found[name] = text
                break
    return found


def test_no_screen_shows_an_amount_with_the_eye_closed(full: MainWindow):
    close_the_eye(full)
    assert shown_amounts(full, page_texts) == {}


def test_charts_show_no_amount_with_the_eye_closed(full: MainWindow):
    close_the_eye(full)
    assert shown_amounts(full, chart_texts) == {}


def test_the_bell_hides_amounts(full: MainWindow):
    services = full.services
    open_notices = services.notifications.notices(services.clock.today())
    assert any(amounts_in(n.detail) for n in open_notices), "the demo has a charge due"
    close_the_eye(full)
    notices = services.notifications.notices(services.clock.today())
    assert [n.detail for n in notices if amounts_in(n.title + n.detail)] == []
