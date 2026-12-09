"""Small pill with how much a figure moved: "↗ 12 %" in green or "↘ 9 %" in red, and the
note under a hero figure that pairs it with what it compares with."""

from __future__ import annotations

from enum import Enum

from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from nodus.i18n import _
from nodus.models.language_format import format_decimal, format_percent
from nodus.models.money import Money
from nodus.ui.text.formatting import sign, signed
from nodus.ui.theme.design import Space
from nodus.ui.widgets.style import hint_label, set_style_property


def format_change(change: float, unit: str = "%") -> str:
    """ "↗ 12 %", "↘ 9,5 %" or "→ 0 %", with one decimal only below 10. ``unit`` "pp"
    shows a change of a rate in percentage points."""
    number = _percent_number(change)
    return f"{_arrow(change)} " + (
        format_percent(number) if unit == "%" else f"{number}\N{NO-BREAK SPACE}{unit}"
    )


def _arrow(change: float) -> str:
    return "↗" if change > 0 else "↘" if change < 0 else "→"


def format_signed_percent(change: float) -> str:
    """ "+1,2 %" or "-0,4 %": a part of a change, written as the badge writes it."""
    return f"{sign(change < 0)}{format_percent(_percent_number(change))}"


def _percent_number(change: float) -> str:
    percent = abs(change) * 100
    return format_decimal(percent, 1 if percent < 10 else 0, drop_zero=True)


class Tone(Enum):
    """How a pill reads: well, a warning, badly, or just information. The values are the
    stylesheet's ``tone`` of ``ChangeBadge``."""

    GOOD = "good"
    WARNING = "warning"
    BAD = "bad"
    NEUTRAL = "neutral"


class ChangeBadge(QLabel):
    """Shows a relative change, green when it is good news and red when it is not.

    ``higher_is_better`` is False for expenses, where going up is bad. Without a change to
    show (nothing to compare with) it shows ``none_text``, or hides if that is empty.
    """

    def __init__(
        self,
        higher_is_better: bool = True,
        none_text: str = "",
        unit: str = "%",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ChangeBadge")
        self._higher_is_better = higher_is_better
        self._none_text = none_text
        self._unit = unit

    def set_higher_is_better(self, higher_is_better: bool) -> None:
        """For a badge whose figure changes meaning, as income versus expenses."""
        self._higher_is_better = higher_is_better

    def set_change(self, change: float | None, detail: str = "") -> None:
        """``detail`` is added after the percentage, e.g. "+$ 118.400"."""
        if change is None:
            self.setText(self._none_text)
            self.setVisible(bool(self._none_text))
            self._set_tone(None)
            return
        self.setText(format_change(change, self._unit) + (f" · {detail}" if detail else ""))
        self.setVisible(True)
        self._set_tone_for(change)

    def set_amount_change(self, change: Money, hidden: bool) -> None:
        """An amount instead of a percentage: "↗ +US$ 50,00"; hidden, "↗ +US$ ••••"."""
        self.setText(f"{_arrow(change.cents)} {signed(change, hidden)}")
        self.setVisible(True)
        self._set_tone_for(change.cents)

    def _set_tone_for(self, change: float) -> None:
        good = change > 0 if self._higher_is_better else change < 0
        self._set_tone(Tone.NEUTRAL if change == 0 else Tone.GOOD if good else Tone.BAD)

    def _set_tone(self, tone: Tone | None) -> None:
        """Colors the pill; without a tone it is a plain "—", without the pill or its
        padding (the stylesheet's "empty")."""
        name = tone.value if tone else "empty"
        if self.property("tone") == name:
            return
        set_style_property(self, "tone", name)
        # Re-polishing recolors the label but keeps the padding it had, and "empty" has
        # none. A new stylesheet of its own (a comment, one per tone) makes Qt recompute it.
        self.setStyleSheet(f"/* {tone} */")  # qss-refresh


def status_pill(text: str, tone: Tone) -> QLabel:
    """A small pill colored by ``tone``, as the change badges."""
    label = QLabel(text)
    label.setObjectName("ChangeBadge")
    set_style_property(label, "tone", tone.value)
    return label


class ChangeNote(QWidget):
    """How much a hero figure moved, right under it: the pill and, beside it in muted
    text, what it compares with ("este mes", "vs. inicio del período"). The net worth,
    an account and a goal show their change this one way."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(Space.S)
        self.badge = ChangeBadge()
        self.caption = hint_label(wrap=False)
        layout.addWidget(self.badge)
        layout.addWidget(self.caption)

    def set_change(self, change: float | None, detail: str, caption: str) -> None:
        """A relative change, as ``ChangeBadge.set_change``; hidden without one."""
        self.setVisible(change is not None)
        if change is not None:
            self.badge.set_change(change, detail)
            self.caption.setText(caption)

    def set_money_change(self, change: Money | None, hidden: bool) -> None:
        """This month's change of an amount; without a change it says so, with no pill,
        and with nothing to compare it is hidden."""
        self.setVisible(change is not None)
        if change is None:
            return
        self.badge.setVisible(not change.is_zero)
        if change.is_zero:
            self.caption.setText(_("Sin cambios este mes"))
            return
        self.badge.set_amount_change(change, hidden)
        self.caption.setText(_("este mes"))
