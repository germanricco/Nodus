"""Dialogs to create, edit and merge categories."""

from __future__ import annotations

from PySide6.QtWidgets import QLineEdit, QWidget

from nodus.i18n import N_, _
from nodus.models.category import Category
from nodus.models.identity import saved_id
from nodus.models.transaction import TransactionType
from nodus.services.container import Services
from nodus.services.errors import Field
from nodus.ui.dialogs.color_choice import color_picker, remember_color
from nodus.ui.dialogs.form_dialog import SAVE_CHANGES, TYPE_NAME, FormDialog
from nodus.ui.dialogs.merge_dialog import MergeDialog, MergeItem
from nodus.ui.event_bus import EventBus, emit_together
from nodus.ui.text.labels import TRANSACTION_TYPE_LABELS, fixed_category_hint
from nodus.ui.undo import offer_undo
from nodus.ui.widgets.inputs.combo_box import ComboBox
from nodus.ui.widgets.style import hint_label

NO_PARENT_LABEL = N_("Ninguna (categoría principal)")


class CategoryDialog(FormDialog):
    """Creates a category, or renames and recolors ``category`` when given.

    Kind and parent are chosen only when creating: transactions already filed under a
    category depend on them, so they are locked while editing. A system category
    («Otros», «Reembolsos») also keeps its name, which Nodus relies on: only its color
    changes.
    """

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        category: Category | None = None,
        kind: TransactionType = TransactionType.EXPENSE,
        parent_id: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        if category:
            action = _(SAVE_CHANGES)
        else:
            action = _("Agregar subcategoría") if parent_id else _("Agregar categoría")
        super().__init__(
            _("Editar categoría") if category else _("Nueva categoría"), parent, action
        )
        self._services = services
        self._event_bus = event_bus
        self._category = category

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText(_("Ej.: Mascotas, Gimnasio, Alquiler"))
        self.kind_input = ComboBox()
        for transaction_type, label in TRANSACTION_TYPE_LABELS.items():
            self.kind_input.addItem(_(label), transaction_type)
        self.parent_input = ComboBox()
        self.color_input = color_picker(services)

        self.form.addRow(_("Nombre"), self.name_input)
        if category and category.is_fixed:
            self.name_input.setEnabled(False)
            fixed_hint = fixed_category_hint(category) + " " + _("Su nombre no cambia.")
            self.form.addRow("", hint_label(fixed_hint))
        self.form.addRow(_("Tipo"), self.kind_input)
        self.form.addRow(_("Dentro de"), self.parent_input)
        self.form.addRow(_("Color"), self.color_input)
        self.bind_field(self.name_input, Field.NAME)
        self.bind_field(self.parent_input, Field.PARENT_ID)

        self.kind_input.currentIndexChanged.connect(self._fill_parents)
        if category:
            self._load(category)
        else:
            self.kind_input.setCurrentIndex(self.kind_input.findData(kind))
            self._fill_parents()
            self.parent_input.setCurrentIndex(self.parent_input.findData(parent_id))

    def _fill_parents(self) -> None:
        """Lists the categories that can hold a subcategory of the selected kind."""
        self.parent_input.clear()
        self.parent_input.addItem(_(NO_PARENT_LABEL), None)
        for node in self._services.categories.category_tree(self.kind_input.currentData()):
            if not node.category.is_fixed:
                self.parent_input.addItem(node.category.name, node.category.id)

    def _load(self, category: Category) -> None:
        self.name_input.setText(category.name)
        self.kind_input.setCurrentIndex(self.kind_input.findData(category.kind))
        self._fill_parents()
        self.parent_input.setCurrentIndex(self.parent_input.findData(category.parent_id))
        self.color_input.set_color(category.color)
        self.kind_input.setEnabled(False)
        self.parent_input.setEnabled(False)

    def missing(self) -> dict[QWidget, str]:
        return self.required((self.name_input, _(TYPE_NAME)))

    def save(self) -> None:
        name = self.name_input.text()
        color = self.color_input.color()
        if self._category and self._category.is_fixed:
            self._services.categories.recolor(saved_id(self._category), color)
        elif self._category:
            self._services.categories.update(saved_id(self._category), name, color)
        else:
            self._services.categories.create(
                name, self.kind_input.currentData(), color, self.parent_input.currentData()
            )
        remember_color(self._services, color)
        self._event_bus.categories_changed.emit()


class MergeCategoryDialog(MergeDialog):
    """Moves the movements of ``categories`` to one category and deletes the rest, for
    duplicates such as «Comida» and «Supermercado». A copy of the data is made first, as
    when deleting.

    One category joins another of its kind; several join the one the user keeps.
    """

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        categories: list[Category],
        parent: QWidget | None = None,
    ) -> None:
        service = services.categories
        others = [(c.name, saved_id(c)) for c in service.merge_targets(saved_id(categories[0]))]
        sources = [
            MergeItem(c.name, saved_id(c), service.transaction_count(saved_id(c)))
            for c in categories
        ]
        several_title = _("Unir {count} categorías").format(count=len(categories))
        super().__init__(sources, _("Categoría"), several_title, others, parent)
        self._services = services
        self._event_bus = event_bus

    def merge(self, source_ids: list[int], target_id: int) -> None:
        self._services.categories.merge_many(source_ids, target_id)
        bus = self._event_bus
        signals = (
            bus.categories_changed,
            bus.transactions_changed,
            bus.payees_changed,
            bus.budgets_changed,
        )
        emit_together(*signals)
        offer_undo(self, self._services, *signals)
