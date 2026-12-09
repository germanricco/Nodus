"""A change of what an area shows, faded in: the new state appears through a picture of
the old one that fades away."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QWidget

from nodus.ui.theme.design import Easing, Motion, motion_ms
from nodus.ui.widgets.style import unit_animation


class CrossFadeLayer(QWidget):
    """A picture of what ``area`` showed in ``region``, painted over it ever more faintly
    until it is gone, and then deleted.

    It paints a picture instead of fading the live widgets: an opacity effect over a
    whole page would nest with the shadows of its cards, and repaint them on every frame.
    The mouse goes through it, to the state that is already there underneath."""

    def __init__(self, area: QWidget, region: QRect, picture: QPixmap) -> None:
        super().__init__(area)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(region)
        self._picture = picture
        self._opacity = 1.0
        self._fade = unit_animation(self, Easing.SETTLE, self._set_progress)
        self._fade.setDuration(motion_ms(Motion.FAST))
        self._fade.finished.connect(self.dispose)
        self.show()
        self.raise_()
        self._fade.start()

    def _set_progress(self, value: float) -> None:
        self._opacity = 1.0 - float(value)
        self.update()

    def dispose(self) -> None:
        """Gone at once, deleted once Qt is done with it."""
        self._fade.stop()
        self.hide()
        self.deleteLater()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawPixmap(QPoint(0, 0), self._picture)


def cross_fade(area: QWidget, change: Callable[[], object], region: QRect | None = None) -> None:
    """Runs ``change`` and fades its result in over ``region`` of ``area`` (all of it by
    default). Nothing to fade when motion is reduced or ``area`` is not on screen: then
    the change is all there is.

    The picture is taken with any layer still fading, so changes one after another flow
    into each other instead of jumping; the new layer replaces the old."""
    if motion_ms(Motion.FAST) == 0 or not area.isVisible():
        change()
        return
    region = region or area.rect()
    picture = area.grab(region)
    for old in area.findChildren(CrossFadeLayer, options=Qt.FindChildOption.FindDirectChildrenOnly):
        old.dispose()
    change()
    CrossFadeLayer(area, region, picture)
