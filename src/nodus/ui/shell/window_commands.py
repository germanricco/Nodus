"""What the window does from the keyboard: its shortcuts and the command palette."""

from __future__ import annotations

from functools import partial
from typing import Protocol

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QWidget

from nodus.i18n import _
from nodus.services.container import Services
from nodus.ui.dialogs.transaction_dialog import TransactionStart
from nodus.ui.navigation import PageId, RecordLink
from nodus.ui.shell.command_palette import (
    ACTION,
    Command,
    CommandPalette,
    page_commands,
    record_commands,
)
from nodus.ui.shortcuts import (
    BACK,
    COMMAND_PALETTE,
    FORWARD,
    HELP,
    HIDE_AMOUNTS,
    NEW_TRANSACTION,
    SEARCH,
    UNDO,
    page_keys,
)


class CommandHost(Protocol):
    """What the keys and the palette do in the window, and the window itself, which they
    belong to."""

    @property
    def services(self) -> Services: ...

    def window(self) -> QWidget: ...

    def show_page(self, page_id: PageId) -> None: ...

    def open_record(self, link: RecordLink) -> None: ...

    def open_new_transaction(self, start: TransactionStart | None = None) -> None: ...

    def focus_search(self) -> None: ...

    def toggle_amounts_hidden(self) -> None: ...

    def toggle_help(self) -> None: ...

    def show_help(self) -> None: ...

    def start_tour(self) -> object: ...

    def undo_last(self) -> None: ...

    def go_back(self) -> None: ...

    def go_forward(self) -> None: ...

    def open_palette(self) -> object: ...


def install_shortcuts(host: CommandHost) -> None:
    """Binds the window's keys (``nodus.ui.shortcuts``) to what they do."""
    window = host.window()
    for shortcut, action in (
        (HELP, host.toggle_help),
        (UNDO, host.undo_last),
        (NEW_TRANSACTION, host.open_new_transaction),
        (SEARCH, host.focus_search),
        (HIDE_AMOUNTS, host.toggle_amounts_hidden),
        (BACK, host.go_back),
        (FORWARD, host.go_forward),
        (COMMAND_PALETTE, host.open_palette),
    ):
        QShortcut(shortcut.sequence, window, action)
    for page_id, keys in page_keys().items():
        QShortcut(QKeySequence(keys), window, partial(host.show_page, page_id))


def open_palette(host: CommandHost) -> CommandPalette:
    """Ctrl+K: the palette over the window, with the ones chosen last first."""
    services = host.services
    window = host.window()

    def run(command: Command) -> None:
        services.settings.add_recent_command(command.key)
        command.run()

    palette = CommandPalette(
        [
            *page_commands(host.show_page),
            *_action_commands(host),
            *record_commands(services, host.open_record),
        ],
        services.settings.recent_commands(),
        run,
        window,
    )
    palette.open_over(window)
    return palette


def _action_commands(host: CommandHost) -> list[Command]:
    """What the window does, with the keys that also do it."""
    action = _(ACTION)
    return [
        Command("action:new", _("Agregar transacción"), action, host.open_new_transaction,
                NEW_TRANSACTION.label),
        Command("action:find", _("Buscar en Transacciones"), action, host.focus_search,
                SEARCH.label),
        Command("action:amounts", _("Ocultar o mostrar los montos"), action,
                host.toggle_amounts_hidden, HIDE_AMOUNTS.label),
        Command("action:help", _("Abrir la Ayuda"), action, host.show_help, HELP.label),
        Command("action:tour", _("Ver el recorrido"), action, host.start_tour),
        *_repeat_commands(host, action),
    ]  # fmt: skip


def _repeat_commands(host: CommandHost, section: str) -> list[Command]:
    """«Repetir el último gasto», with what it was, when there is one to repeat."""
    last = host.services.transactions.last_expense()
    if last is None:
        return []
    start = TransactionStart(copy_of=last)
    return [
        Command(
            "action:repeat",
            _("Repetir el último gasto"),
            section,
            lambda: host.open_new_transaction(start),
        )
    ]
