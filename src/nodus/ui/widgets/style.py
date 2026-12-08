"""Small helpers shared by widgets."""

from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QPoint,
    Qt,
    QTimer,
    QVariantAnimation,
    SignalInstance,
)
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from nodus.i18n import _
from nodus.models.money import Money
from nodus.ui.text.formatting import amount_text
from nodus.ui.theme.design import Dwell, Elevation, Line, Opacity, Popup, Space
from nodus.ui.theme.theme import Theme

# Figures line up at their right edge, centered in their row.
RIGHT_ALIGNED = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def set_style_property(widget: QWidget, name: str, value: object) -> None:
    """Sets a property the stylesheet selects on (e.g. ``QLabel[tone="negative"]``).

    Qt does not re-evaluate stylesheets when a property changes, so the widget is re-polished.
    """
    widget.setProperty(name, value)
    _repolish(widget)


def bring_into_view(widget: QWidget) -> None:
    """Scrolls the page so ``widget`` (a card) starts at the top, as far as the page
    scrolls, and lights its border up for a moment: a link to a card on the same page
    always shows where it led, even when the card was already in view."""
    area = next(
        (a for a in widget.window().findChildren(QScrollArea) if a.isAncestorOf(widget)), None
    )
    if area is not None:
        page = area.widget()
        assert page is not None  # the area holds the page it scrolls
        top = widget.mapTo(page, QPoint(0, 0)).y()
        area.verticalScrollBar().setValue(top)  # clamped to how far the page scrolls
    set_style_property(widget, "attention", True)
    QTimer.singleShot(
        Dwell.ATTENTION, widget, lambda: set_style_property(widget, "attention", False)
    )


def make_hoverable(widget: QWidget) -> None:
    """Lights up ``widget``'s background under the mouse, as the sidebar's items do, so a
    row that can be clicked or has a menu shows it responds (``[hoverable="true"]`` in the
    stylesheet). Only for such rows: a row that lights up but does nothing misleads."""
    widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_Hover)
    widget.setProperty("hoverable", True)


def set_style_name(widget: QWidget, name: str) -> None:
    """Gives ``widget`` the object name the stylesheet selects on (e.g. ``#ErrorLabel``)."""
    if widget.objectName() != name:
        widget.setObjectName(name)
        _repolish(widget)


def _repolish(widget: QWidget) -> None:
    """Qt does not re-evaluate stylesheets on its own when a selector's input changes."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def clear_layout(layout: QLayout) -> None:
    """Removes and deletes every widget in ``layout``, so it can be rebuilt from fresh data."""
    while layout.count():
        item = layout.takeAt(0)
        if item is None:
            break
        if (widget := item.widget()) is not None:
            # deleteLater waits for the event loop; hiding now keeps stale widgets out of sight.
            widget.hide()
            widget.deleteLater()
        elif (inner := item.layout()) is not None:
            clear_layout(inner)


def layout_widgets(layout: QLayout) -> list[QWidget]:
    """The widgets ``layout`` holds, in order, without its spacers and inner layouts."""
    items = (layout.itemAt(index) for index in range(layout.count()))
    return [widget for item in items if item and (widget := item.widget()) is not None]


def layout_of(widget: QWidget) -> QLayout:
    """The layout ``widget`` was built with, which a widget that sets one always has."""
    layout = widget.layout()
    if layout is None:
        raise ValueError(f"{type(widget).__name__} has no layout")
    return layout


def elevate(widget: QWidget, theme: Theme) -> None:
    """Raises ``widget`` over the page with the one soft shadow of ``Elevation``."""
    color = QColor(theme.shadow)
    color.setAlphaF(Opacity.SHADOW)
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(Elevation.BLUR)
    shadow.setOffset(0, Elevation.OFFSET)
    shadow.setColor(color)
    widget.setGraphicsEffect(shadow)


def separator() -> QFrame:
    """A thin line across, between rows or groups of a list."""
    line = QFrame()
    line.setObjectName("Separator")
    line.setFixedHeight(Line.THIN)
    return line


def form_section(title: str) -> QWidget:
    """A line across a form and a caption under it, «OPCIONAL», that starts a group of
    its fields; it takes a whole row of the form."""
    section = QWidget()
    layout = QVBoxLayout(section)
    layout.setContentsMargins(0, Space.XS, 0, 0)
    layout.setSpacing(Space.M)
    layout.addWidget(separator())
    caption = QLabel(title.upper())
    caption.setObjectName("FormSection")
    layout.addWidget(caption)
    return section


def muted_label(text: str) -> QLabel:
    """A label in the quieter color, for what accompanies the main text."""
    label = QLabel(text)
    set_style_property(label, "muted", True)
    return label


def hint_label(text: str = "", wrap: bool = True) -> QLabel:
    """A small line that explains a field or a figure next to it. A long one wraps, so it
    never widens its dialog; ``wrap`` off keeps on one line one that sits beside a figure."""
    label = QLabel(text)
    style_as_hint(label, wrap)
    return label


def style_as_hint(label: QLabel, wrap: bool = True) -> None:
    """Gives ``label`` the look of ``hint_label``, for a label class of its own."""
    label.setObjectName("FieldHint")
    label.setWordWrap(wrap)


def scrolling(widget: QWidget, horizontal: bool = True) -> QScrollArea:
    """``widget`` in a scroll area that follows its width; with ``horizontal`` off, the
    content is never wider than the area, so only a vertical bar ever shows."""
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    if not horizontal:
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(widget)
    return scroll


def name_after(button: QAbstractButton, action: str, subject: str = "") -> None:
    """Names ``button`` after what it does and, if given, what it does it to: «Más
    acciones: Banco». A screen reader then tells apart the same button on every row, or
    two that open different things."""
    name = _("{action}: {subject}").format(action=action, subject=subject) if subject else action
    button.setAccessibleName(name)
    if not button.text():  # an icon says nothing to the mouse either
        button.setToolTip(name)


def secondary_button(text: str, on_click: Callable[[], object] | SignalInstance) -> QPushButton:
    """A button for an action beside the main one, outlined rather than filled."""
    button = QPushButton(text)
    button.setObjectName("SecondaryButton")
    button.clicked.connect(on_click)
    return button


def amount_label(money: Money, hidden: bool) -> QLabel:
    """``money`` written out, aligned with the amounts above and below it; only its
    currency when amounts are hidden."""
    label = QLabel(amount_text(money, hidden))
    label.setAlignment(RIGHT_ALIGNED)
    return label


def unit_animation(
    parent: QObject, easing: QEasingCurve.Type, on_value: Callable[[float], object]
) -> QVariantAnimation:
    """An animation from 0 to 1 that calls ``on_value`` on every step; who starts it sets
    its duration, from the motion scale."""
    animation = QVariantAnimation(parent)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(easing)
    animation.valueChanged.connect(on_value)
    return animation


def show_below(popup: QWidget, anchor: QWidget, align_right: bool = False) -> None:
    """Shows ``popup`` just under ``anchor``, sized to its content, with its left edge on
    the anchor's or, with ``align_right``, its right edge."""
    popup.adjustSize()
    x = anchor.width() if align_right else 0
    corner = anchor.mapToGlobal(QPoint(x, anchor.height() + Popup.PANEL_OFFSET))
    popup.move(corner.x() - (popup.width() if align_right else 0), corner.y())
    popup.show()
