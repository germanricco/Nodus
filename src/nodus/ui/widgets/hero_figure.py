"""The figure a page is about, large and without a box, above the boxes of the rest."""

from __future__ import annotations

import re

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from nodus.models.language_format import current_format
from nodus.ui.theme.design import Space, TextRole, role_font
from nodus.ui.theme.theme_manager import active_theme

# Tones of a MoneyLabel that color the figure: its cents keep that color, so a red
# balance does not end in grey.
COLORED_TONES = ("negative", "positive")


def split_cents(text: str) -> tuple[str, str] | None:
    """ "$ 905.126,00" → ("$ 905.126", ",00"): the units and the cents of an amount, in
    the language's format. None when ``text`` does not end in cents: hidden ("$ ••••"),
    shortened ("$ 8,8 M") or not an amount at all."""
    decimal = re.escape(current_format().decimal)
    match = re.fullmatch(rf"(.*\d)({decimal}\d\d)", text)
    return (match.group(1), match.group(2)) if match else None


class CentsPainter(QObject):
    """Paints a hero figure with its cents smaller, so the whole units read first, and
    grey unless the figure is colored.

    It paints over the label instead of giving it rich text: the label's text stays the
    plain amount that a screen reader, a search or a test reads. The label still sizes
    itself for the whole figure at full size, a little more room than it paints.
    """

    def __init__(self, label: QLabel) -> None:
        super().__init__(label)
        self._label = label
        label.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() != QEvent.Type.Paint:
            return False
        parts = split_cents(self._label.text())
        if parts is None:
            return False  # nothing to split: the label paints itself
        self._paint(*parts)
        return True

    def cents_color(self) -> QColor:
        """The figure's own color when it is colored, the muted text color otherwise."""
        if self._label.property("tone") in COLORED_TONES:
            return self._units_color()
        return QColor(active_theme().text_muted)

    def painted_width(self) -> float:
        """How wide the figure is painted, cents included."""
        parts = split_cents(self._label.text())
        if parts is None:
            return QFontMetricsF(self._label.font()).horizontalAdvance(self._label.text())
        units, cents = parts
        return QFontMetricsF(self._label.font()).horizontalAdvance(units) + QFontMetricsF(
            self._cents_font()
        ).horizontalAdvance(cents)

    def _units_color(self) -> QColor:
        return self._label.palette().color(self._label.foregroundRole())

    @staticmethod
    def _cents_font() -> QFont:
        """The cents at the size of a figure tile's value."""
        return role_font(TextRole.FIGURE)

    def _paint(self, units: str, cents: str) -> None:
        """Both parts on one baseline, centered as the label centers its text."""
        label = self._label
        rect = label.contentsRect().adjusted(
            label.margin(), label.margin(), -label.margin(), -label.margin()
        )
        metrics = QFontMetricsF(label.font())
        width = self.painted_width()
        alignment = label.alignment()
        x = float(rect.left())
        if alignment & Qt.AlignmentFlag.AlignRight:
            x = rect.right() + 1 - width
        elif alignment & Qt.AlignmentFlag.AlignHCenter:
            x = rect.left() + (rect.width() - width) / 2
        baseline = rect.top() + (rect.height() - metrics.height()) / 2 + metrics.ascent()
        painter = QPainter(label)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setFont(label.font())
        painter.setPen(self._units_color())
        painter.drawText(QPointF(x, baseline), units)
        painter.setFont(self._cents_font())
        painter.setPen(self.cents_color())
        painter.drawText(QPointF(x + metrics.horizontalAdvance(units), baseline), cents)
        painter.end()


def make_hero_value(value: QLabel) -> CentsPainter:
    """Styles ``value`` as the figure a page is about: ``DISPLAY`` size, left-aligned,
    its cents smaller. Returns what paints them."""
    value.setObjectName("StatValueHero")
    value.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    return CentsPainter(value)


class HeroFigure(QWidget):
    """The answer to a page's question (an account's balance, what a goal has saved): its
    caption, the value in ``DISPLAY`` and an optional ``note`` under it.

    It stands alone, like the net worth, so the boxes of the other figures stay all the
    same size. A page has at most one.
    """

    def __init__(self, caption: str, value: QLabel, note: QWidget | None = None) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Space.XXS)
        caption_label = QLabel(caption.upper())
        caption_label.setObjectName("StatCaption")
        self.value = value
        self.cents = make_hero_value(value)
        layout.addWidget(caption_label)
        layout.addWidget(value)
        if note is not None:
            layout.addWidget(note, alignment=Qt.AlignmentFlag.AlignLeft)
