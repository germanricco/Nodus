"""Dialogs to create, edit and merge tags."""

from __future__ import annotations

from PySide6.QtCore import SignalInstance
from PySide6.QtWidgets import QLineEdit, QWidget

from nodus.i18n import _, ngettext
from nodus.models.identity import saved_id
from nodus.models.tag import Tag
from nodus.services.container import Services
from nodus.services.errors import Field
from nodus.ui.dialogs.color_choice import color_picker, remember_color
from nodus.ui.dialogs.form_dialog import SAVE_CHANGES, TYPE_NAME, FormDialog
from nodus.ui.dialogs.merge_dialog import MergeDialog, MergeItem
from nodus.ui.event_bus import EventBus
from nodus.ui.undo import offer_undo


def tag_changes(event_bus: EventBus) -> tuple[SignalInstance, SignalInstance]:
    """What a change to the tags changes: the tags, and the movements that show them."""
    return event_bus.tags_changed, event_bus.transactions_changed


def announce_tag_change(event_bus: EventBus) -> None:
    """Announces ``tag_changes``."""
    for change in tag_changes(event_bus):
        change.emit()


class TagDialog(FormDialog):
    """Creates a tag, or renames and recolors ``tag`` when given."""

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        tag: Tag | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            _("Editar etiqueta") if tag else _("Nueva etiqueta"),
            parent,
            _(SAVE_CHANGES) if tag else _("Agregar etiqueta"),
        )
        self._services = services
        self._event_bus = event_bus
        self._tag = tag

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText(_("Ej.: Vacaciones 2026, Trabajo, Mudanza"))
        self.color_input = color_picker(services)
        self.form.addRow(_("Nombre"), self.name_input)
        self.form.addRow(_("Color"), self.color_input)
        self.bind_field(self.name_input, Field.NAME)

        if tag:
            self.name_input.setText(tag.name)
            self.color_input.set_color(tag.color)
        else:
            self.color_input.set_color(services.tags.next_color())

    def missing(self) -> dict[QWidget, str]:
        return self.required((self.name_input, _(TYPE_NAME)))

    def save(self) -> None:
        name, color = self.name_input.text(), self.color_input.color()
        if self._tag:
            self._services.tags.update(saved_id(self._tag), name, color)
        else:
            self._services.tags.create(name, color)
        remember_color(self._services, color)
        announce_tag_change(self._event_bus)


class MergeTagDialog(MergeDialog):
    """Gives one tag to the transactions of ``tags`` and deletes the rest, for duplicates
    such as "Viaje" and "Vacaciones".

    One tag joins another of the list; several join the one the user keeps.
    """

    def __init__(
        self,
        services: Services,
        event_bus: EventBus,
        tags: list[Tag],
        parent: QWidget | None = None,
    ) -> None:
        chosen = {saved_id(tag) for tag in tags}
        others = [
            (t.name, saved_id(t)) for t in services.tags.list_tags() if saved_id(t) not in chosen
        ]
        sources = [
            MergeItem(tag.name, saved_id(tag), services.tags.transaction_count(saved_id(tag)))
            for tag in tags
        ]
        several_title = ngettext(
            "Unir {count} etiqueta", "Unir {count} etiquetas", len(tags)
        ).format(count=len(tags))
        super().__init__(sources, _("Etiqueta"), several_title, others, parent)
        self._services = services
        self._event_bus = event_bus

    def merge(self, source_ids: list[int], target_id: int) -> None:
        self._services.tags.merge_many(source_ids, target_id)
        announce_tag_change(self._event_bus)
        bus = self._event_bus
        offer_undo(self, self._services, bus.tags_changed, bus.transactions_changed)
