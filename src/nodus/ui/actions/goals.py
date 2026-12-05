"""Archiving and deleting a goal, from its row in Metas or from its own page."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

from nodus.i18n import N_, _
from nodus.models.goal import Goal
from nodus.models.identity import saved_id
from nodus.services.container import Services
from nodus.ui.dialogs.confirm import delete_with_confirm
from nodus.ui.event_bus import EventBus

DELETE_TEXT = N_("Se elimina la meta «{name}». Las cuentas y sus movimientos no se tocan.")


def delete_goal(parent: QWidget, services: Services, event_bus: EventBus, goal: Goal) -> bool:
    """Deletes ``goal`` once the user confirms; True if it was deleted."""
    return delete_with_confirm(
        parent,
        _("Eliminar meta"),
        _(DELETE_TEXT).format(name=goal.name),
        lambda: services.goals.delete(saved_id(goal)),
        event_bus.goals_changed,
    )


def toggle_goal_archived(services: Services, event_bus: EventBus, goal: Goal) -> None:
    """Archives ``goal``, or brings it back if it was archived."""
    services.goals.set_archived(saved_id(goal), not goal.is_archived)
    event_bus.goals_changed.emit()
