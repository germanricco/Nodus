"""The id of a stored record.

A record gets its id when the database saves it, so the models declare ``id: int | None``:
a new one has none yet. Code that works with records read back from the database needs the
id as an ``int``; ``saved_id`` gives it, and fails loudly on a record that was never saved
instead of letting a None reach a query or a dictionary key.
"""

from __future__ import annotations

from typing import Protocol


class Identified(Protocol):
    """A record the database gives an id to when it saves it."""

    @property
    def id(self) -> int | None: ...


def saved_id(record: Identified) -> int:
    """``record.id``, which a record read from the database always has."""
    if record.id is None:
        raise ValueError(f"{type(record).__name__} has not been saved: it has no id yet")
    return record.id
