"""Combo boxes to pick an account, a category, a payee or a tag.

As filters, they can end with an «Editar» row that leads to the page managing the list.
"""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPalette, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QApplication,
    QStyleOptionViewItem,
    QWidget,
)

from nodus.i18n import N_, _
from nodus.models.account import Account
from nodus.models.identity import saved_id
from nodus.models.payee import Payee
from nodus.models.tag import Tag
from nodus.services.classification.category_service import CategoryNode
from nodus.ui.theme.design import Layout, Line, Popup, TextRole, role_font
from nodus.ui.widgets.inputs.color import color_icon
from nodus.ui.widgets.inputs.combo_box import ComboBox, ListPopupDelegate, paint_divider
from nodus.ui.widgets.style import set_style_property

# Item data: a section heading ("Gastos") instead of a choice, and how deep a choice is.
HEADING_ROLE = Qt.ItemDataRole.UserRole + 1
DEPTH_ROLE = Qt.ItemDataRole.UserRole + 2
# The closing «Editar» row: an action, not a choice.
MANAGE_ROLE = Qt.ItemDataRole.UserRole + 3
MANAGE_LABEL = N_("Editar")

_Index = QModelIndex | QPersistentModelIndex


class _SectionDelegate(ListPopupDelegate):
    """Draws the list of a selector: headings as small gray titles followed by a line, and
    subcategories shifted in with their color dot, so the tree reads at a glance. The
    «Editar» row goes under a line, in the accent color, so it reads as an action.

    Headings and «Editar» start where the options' text does: at the list's item padding
    (``Popup.LIST_ITEM_PADDING``), which the stylesheet gives the options.
    """

    INDENT = Layout.LIST_INDENT
    SIDE = Popup.LIST_ITEM_PADDING[1]
    # Above every heading but the first row, and above «Editar» with the line in its
    # middle: the room a separator takes, so every break in a list is the same.
    HEADING_GAP = Popup.DIVIDER_HEIGHT
    MANAGE_GAP = Popup.DIVIDER_HEIGHT

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: _Index) -> None:
        if index.data(HEADING_ROLE):
            self._paint_heading(painter, option, index)
            return
        if index.data(MANAGE_ROLE):
            self._paint_manage(painter, option, index)
            return
        depth = index.data(DEPTH_ROLE) or 0
        if depth:
            option = QStyleOptionViewItem(option)
            option.rect = option.rect.adjusted(depth * self.INDENT, 0, 0, 0)
        super().paint(painter, option, index)

    def sizeHint(self, option: QStyleOptionViewItem, index: _Index) -> QSize:  # noqa: N802
        size = super().sizeHint(option, index)
        size.setWidth(size.width() + (index.data(DEPTH_ROLE) or 0) * self.INDENT)
        if index.data(HEADING_ROLE) and index.row() > 0:
            size.setHeight(size.height() + self.HEADING_GAP)
        elif index.data(MANAGE_ROLE):
            size.setHeight(size.height() + self.MANAGE_GAP)
        return size

    def _paint_heading(
        self, painter: QPainter, option: QStyleOptionViewItem, index: _Index
    ) -> None:
        painter.save()
        font = role_font(TextRole.LABEL)
        painter.setFont(font)
        color = option.palette.color(QPalette.ColorRole.PlaceholderText)
        painter.setPen(color)
        top = self.HEADING_GAP if index.row() > 0 else 0
        rect = option.rect.adjusted(self.SIDE, top, -self.SIDE, 0)
        text = index.data(Qt.ItemDataRole.DisplayRole)
        painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        line_start = rect.left() + painter.fontMetrics().horizontalAdvance(text) + 8
        color.setAlpha(Line.SOFT_ALPHA)
        painter.setPen(color)
        middle = rect.center().y()
        painter.drawLine(line_start, middle, rect.right(), middle)
        painter.restore()

    def _paint_manage(self, painter: QPainter, option: QStyleOptionViewItem, index: _Index) -> None:
        paint_divider(painter, option, option.rect.top() + self.MANAGE_GAP // 2)
        painter.save()
        font = QFont(option.font)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        # The application palette: the list's own Highlight is the soft selection color.
        painter.setPen(QApplication.palette().color(QPalette.ColorRole.Highlight))
        rect = option.rect.adjusted(self.SIDE, self.MANAGE_GAP, -self.SIDE, 0)
        text = index.data(Qt.ItemDataRole.DisplayRole)
        painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


class _SelectorComboBox(ComboBox):
    """A combo box whose items carry an id, with an optional first item meaning "any".

    With ``enable_manage_item``, the list ends with an «Editar» row. Clicking it closes the
    list and emits ``manage_requested`` without changing the selection.
    """

    manage_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._has_manage_item = False
        self._starts_empty = False
        self.setMinimumContentsLength(Layout.LIST_MIN_CHARACTERS)
        self.setSizeAdjustPolicy(ComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setItemDelegate(_SectionDelegate(self))
        self.view().pressed.connect(self._on_item_pressed)

    def set_placeholder(self, text: str) -> None:
        """Starts empty, showing ``text`` in gray, until something is chosen: for a form
        where no choice is likely enough to stand there unasked."""
        self.setPlaceholderText(text)
        self._starts_empty = True
        self.currentIndexChanged.connect(self._mark_empty)
        self.setCurrentIndex(-1)
        self._mark_empty()

    def _mark_empty(self) -> None:
        """The placeholder in gray (``[empty="true"]``), so it never reads as a choice."""
        set_style_property(self, "empty", self.currentIndex() < 0)

    def enable_manage_item(self) -> None:
        """Ends the list with «Editar» from the next time it is filled."""
        self._has_manage_item = True

    def showPopup(self) -> None:  # noqa: N802
        """Opens the list as wide as its longest name, so no name is cut off: the name
        with its padding, the deepest indent, the frame's padding and the scroll bar."""
        view = self.view()
        frame = 2 * Popup.PADDING + view.verticalScrollBar().sizeHint().width()
        view.setMinimumWidth(view.sizeHintForColumn(0) + _SectionDelegate.INDENT + frame)
        super().showPopup()

    def current_id(self) -> int | None:
        """The selected item's id; None for the "any" item or an empty list."""
        selected: int | None = self.currentData()
        return selected

    def select(self, item_id: int | None) -> None:
        """Selects the item with ``item_id``. Without it, the list shows its placeholder
        if it has one (``set_placeholder``), or else its first selectable item."""
        fallback = -1 if self._starts_empty else self._first_selectable()
        index = next(
            (
                i for i in range(self.count())
                if item_id is not None and self.itemData(i) == item_id and self._is_choice(i)
            ),
            fallback,
        )  # fmt: skip
        self.setCurrentIndex(index)

    def _start(self, all_label: str | None) -> int | None:
        """Clears the items, adds the "any" item if wanted, and returns the previous id."""
        previous = self.current_id()
        self.clear()
        if all_label:
            self.addItem(all_label, None)
        return previous

    def _fill(self, items: Iterable[tuple[str, int]], all_label: str | None) -> None:
        """Replaces the list with ``items`` (name, id), keeping the selection."""
        self.blockSignals(True)
        previous = self._start(all_label)
        for name, item_id in items:
            self.addItem(name, item_id)
        self._finish(previous)

    def _finish(self, previous: int | None) -> None:
        """Closes a refill started with ``_start``: adds «Editar» if enabled, lets signals
        through again and restores the selection."""
        if self._has_manage_item:
            self.addItem(_(MANAGE_LABEL), None)
            item = self._item(self.count() - 1)
            # Enabled to take the click, but not selectable, so it never becomes the filter.
            item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            item.setData(True, MANAGE_ROLE)
        self.blockSignals(False)
        self.select(previous)

    def _add_heading(self, text: str) -> None:
        """A title that separates sections; it cannot be chosen."""
        self.addItem(text.upper(), None)
        item = self._item(self.count() - 1)
        item.setEnabled(False)
        item.setData(True, HEADING_ROLE)

    def _item(self, index: int) -> QStandardItem:
        """The row at ``index``, in the item model every combo box keeps."""
        model = self.model()
        assert isinstance(model, QStandardItemModel)
        item = model.item(index)
        assert item is not None
        return item

    def _first_selectable(self) -> int:
        return next((i for i in range(self.count()) if self._is_choice(i)), -1)

    def _is_choice(self, index: int) -> bool:
        """Whether the row at ``index`` can be selected: not a heading nor «Editar»."""
        item = self._item(index)
        return item.isEnabled() and not item.data(MANAGE_ROLE)

    def _on_item_pressed(self, index: QModelIndex) -> None:
        if index.data(MANAGE_ROLE):
            self.hidePopup()
            self.manage_requested.emit()


class AccountComboBox(_SelectorComboBox):
    """Lists accounts by name; remembers the selection when the list is reloaded."""

    def set_accounts(self, accounts: list[Account], all_label: str | None = None) -> None:
        self._accounts = {saved_id(account): account for account in accounts}
        self._fill(((account.name, saved_id(account)) for account in accounts), all_label)

    def offer(self, account_id: int | None) -> None:
        """Selects ``account_id`` (the last one used), or the only account when there is
        just one: the choice is certain. Otherwise the list waits to be chosen."""
        self.select(account_id)
        if self.current_id() is None and self.count() == 1:
            self.setCurrentIndex(0)

    def current_account(self) -> Account | None:
        account_id = self.current_id()
        return None if account_id is None else self._accounts[account_id]


class PayeeComboBox(_SelectorComboBox):
    """Lists payees by name; remembers the selection when the list is reloaded."""

    def set_payees(self, payees: list[Payee], all_label: str | None = None) -> None:
        self._fill(((payee.name, saved_id(payee)) for payee in payees), all_label)


class TagComboBox(_SelectorComboBox):
    """Lists tags by name with their color; remembers the selection when reloaded."""

    def set_tags(self, tags: list[Tag], all_label: str | None = None) -> None:
        self._fill(((tag.name, saved_id(tag)) for tag in tags), all_label)
        colors = {tag.id: tag.color for tag in tags}
        for index in range(self.count()):
            tag_id = self.itemData(index)
            if tag_id is not None:
                self.setItemIcon(index, color_icon(colors[tag_id]))


class CategoryComboBox(_SelectorComboBox):
    """Lists categories as a tree: color dot, parents, then their indented subcategories.

    ``sections`` pairs an optional heading with the tree under it, so one list can show
    expense and income categories apart.
    """

    def set_categories(
        self,
        sections: list[tuple[str | None, list[CategoryNode]]],
        all_label: str | None = None,
    ) -> None:
        self.blockSignals(True)
        previous = self._start(all_label)
        for heading, nodes in sections:
            if heading:
                self._add_heading(heading)
            for node in nodes:
                self.addItem(color_icon(node.category.color), node.category.name, node.category.id)
                for child in node.children:
                    self.addItem(color_icon(child.color), child.name, child.id)
                    self.setItemData(self.count() - 1, 1, DEPTH_ROLE)
        self._finish(previous)
