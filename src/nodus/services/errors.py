"""Errors raised by services and the validations shared between them.

Error messages are in Spanish because the UI shows them to the user as they are.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import date
from enum import StrEnum
from typing import Protocol, TypeVar

from nodus.i18n import N_, _
from nodus.models.amount_parsing import too_large_text, without_cents_text
from nodus.models.money import Money
from nodus.models.names import normalize_name
from nodus.models.period import FIRST_DAY, LAST_DAY

T = TypeVar("T")

OUT_OF_CALENDAR_TEXT = N_("La fecha tiene que estar entre {first} y {last}.")
NO_LETTERS_TEXT = N_("El nombre debe tener letras o números.")


def out_of_calendar_text() -> str:
    """«La fecha tiene que estar entre 1900 y 2100.»"""
    return _(OUT_OF_CALENDAR_TEXT).format(first=FIRST_DAY.year, last=LAST_DAY.year)


class Named(Protocol):
    """A record with an id and a name: a payee, a tag, a group."""

    @property
    def id(self) -> int | None: ...

    @property
    def name(self) -> str: ...


class Field(StrEnum):
    """The piece of data a ``ValidationError`` is about, as the drafts call it. Services
    raise with these and forms bind their widgets to them (``FormDialog.bind_field``), so
    a message always lands under its field: one name, written once."""

    ACCOUNT_ID = "account_id"
    AMOUNT = "amount"
    AMOUNT_IN = "amount_in"
    AMOUNT_OUT = "amount_out"
    CATEGORY_ID = "category_id"
    DAY = "day"
    FROM_ACCOUNT_ID = "from_account_id"
    GROUP_NAME = "group_name"
    INITIAL_BALANCE = "initial_balance"
    LIMIT = "limit"
    NAME = "name"
    OCCURRED_ON = "occurred_on"
    PARENT_ID = "parent_id"
    SHARES = "shares"
    TARGET = "target"
    TARGET_DATE = "target_date"
    TO_ACCOUNT_ID = "to_account_id"
    VALUE = "value"


class ValidationError(Exception):
    """The requested operation breaks a business rule. The message explains which.

    ``field`` names the piece of data at fault, as the draft calls it (``"amount"``,
    ``"to_account_id"``, ``"name"``…), so a form can show the message under that field;
    None when the rule involves no single one.
    """

    def __init__(self, message: str, field: Field | None = None) -> None:
        super().__init__(message)
        self.field = field


class NotFoundError(ValidationError):
    """The referenced record does not exist (for instance, it was deleted meanwhile)."""


class BackupError(Exception):
    """A copy of the data could not be written (a full disk, a locked folder…).

    Wraps the file or database error so callers above the services need not know
    which storage engine is underneath.
    """


class UpdateError(Exception):
    """A new version could not be downloaded or started.

    The message is written for the user; ``detail`` keeps the system's own text, for
    whoever needs to report the problem.
    """

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail


def require_found(value: T | None, message: str) -> T:
    """Returns ``value``, or raises ``NotFoundError`` with ``message`` if it is None."""
    if value is None:
        raise NotFoundError(message)
    return value


def clean_name(name: str) -> str:
    """Trims a user-typed name and rejects it if nothing is left."""
    cleaned = name.strip()
    if not cleaned:
        raise ValidationError(_("El nombre no puede estar vacío."), field=Field.NAME)
    return cleaned


def require_storable(amount: Money, field: Field | None = None) -> None:
    """Rejects an amount beyond ``MAX_UNITS``, which saved would break the balances, and
    one with cents in a currency without them, which no screen could show as it is."""
    if not amount.is_storable:
        raise ValidationError(too_large_text(), field=field)
    if not amount.is_whole_for_currency:
        raise ValidationError(without_cents_text(amount.currency), field=field)


def require_in_calendar(day: date, field: Field | None = None) -> None:
    """Rejects a day outside ``FIRST_DAY``–``LAST_DAY``, from which later dates (the next
    charge, the last installment) could not be computed."""
    if not FIRST_DAY <= day <= LAST_DAY:
        raise ValidationError(out_of_calendar_text(), field=field)


def require_unique_name(name: str, others: Iterable[str], message: str) -> None:
    """Rejects ``name`` when one of ``others`` is the same name once case, accents and signs
    are set aside (``normalize_name``): «Banco» and «banco», or «Comida» and «Cómida»,
    would be two records nobody could tell apart. The name is kept as typed."""
    normalized = normalize_name(name)
    if any(normalize_name(other) == normalized for other in others):
        raise ValidationError(message, field=Field.NAME)


def require_free_name(
    own_id: int | None,
    normalized: str,
    find: Callable[[str], Named | None],
    message: Callable[[str], str],
) -> None:
    """Rejects a name with no letters or numbers, or one that another record already has:
    ``find`` looks it up by its ``normalize_name`` form, and ``message`` says so with the
    other record's name. The record called ``own_id`` may keep its own name."""
    if not normalized:
        raise ValidationError(_(NO_LETTERS_TEXT), field=Field.NAME)
    existing = find(normalized)
    if existing is not None and existing.id != own_id:
        raise ValidationError(message(existing.name), field=Field.NAME)
