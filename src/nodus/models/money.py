"""Exact monetary amounts.

Amounts are kept as an integer number of cents, because floats accumulate rounding errors
that are unacceptable in financial balances. A currency without cents (the Chilean peso)
still counts in hundredths, always whole units, so every amount is stored the same way.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from nodus.models.currency import Currency
from nodus.models.language_format import current_format, grouped, with_symbol

CENTS_PER_UNIT = 100
# The largest amount accepted, in units: far above any personal balance, and small enough
# that SQLite's 64-bit SUM of 900.000 amounts this large still does not overflow.
MAX_UNITS = 10**11
MAX_CENTS = MAX_UNITS * CENTS_PER_UNIT
_CENT = Decimal("0.01")
_UNIT = Decimal("1")


class CurrencyMismatchError(ValueError):
    """Raised when operating on amounts of different currencies without converting first."""


@dataclass(frozen=True, slots=True)
class Money:
    """An immutable amount of money in a single currency."""

    cents: int
    currency: Currency

    def __post_init__(self) -> None:
        # bool is a subclass of int, but True cents is always a bug.
        if not isinstance(self.cents, int) or isinstance(self.cents, bool):
            raise TypeError(f"Money cents must be an int, got {type(self.cents).__name__}")

    @classmethod
    def zero(cls, currency: Currency) -> Money:
        return cls(0, currency)

    @classmethod
    def from_decimal(cls, value: Decimal | str | int, currency: Currency) -> Money:
        """Builds an amount from units (e.g. "1234.56"), rounding half to even to the
        currency's smallest unit: the cent, or the whole unit for the Chilean peso.

        Floats are rejected: by the time a value is a float, precision may already be lost.
        """
        if isinstance(value, float):
            raise TypeError("Use Decimal or str for money, never float")
        step = _CENT if currency.decimals else _UNIT
        units = Decimal(value).quantize(step, rounding=ROUND_HALF_EVEN)
        return cls(int(units * CENTS_PER_UNIT), currency)

    def to_decimal(self) -> Decimal:
        return Decimal(self.cents) / CENTS_PER_UNIT

    @property
    def is_zero(self) -> bool:
        return self.cents == 0

    @property
    def is_negative(self) -> bool:
        return self.cents < 0

    @property
    def is_storable(self) -> bool:
        """Whether the amount is within ``MAX_UNITS``, either way."""
        return abs(self.cents) <= MAX_CENTS

    @property
    def is_whole_for_currency(self) -> bool:
        """Whether the amount has no cents its currency lacks: a Chilean peso amount is
        always whole units."""
        return self.currency.decimals > 0 or self.cents % CENTS_PER_UNIT == 0

    @property
    def smallest_step(self) -> int:
        """The cents in the currency's smallest unit: 1, or 100 without cents."""
        return 1 if self.currency.decimals else CENTS_PER_UNIT

    def __add__(self, other: Money) -> Money:
        self._require_same_currency(other)
        return Money(self.cents + other.cents, self.currency)

    def __sub__(self, other: Money) -> Money:
        self._require_same_currency(other)
        return Money(self.cents - other.cents, self.currency)

    def __neg__(self) -> Money:
        return Money(-self.cents, self.currency)

    def share_of(self, whole: Money) -> float | None:
        """This amount's part of ``whole``: 0.25 for a quarter. None when ``whole`` is
        not above zero, where a share means nothing."""
        self._require_same_currency(whole)
        return self.cents / whole.cents if whole.cents > 0 else None

    def __lt__(self, other: Money) -> bool:
        self._require_same_currency(other)
        return self.cents < other.cents

    def format(self) -> str:
        """As the language writes it: "$ 1.234,56" and "-US$ 10,00" in Spanish, "$1,234.56"
        and "-US$10.00" in English."""
        return f"{self._sign}{with_symbol(self.currency.symbol, self._unsigned_number())}"

    def format_masked(self) -> str:
        """ "$ ••••": only the currency, for an amount the user chose to hide."""
        return with_symbol(self.currency.symbol, "••••")

    def format_number(self) -> str:
        """The number alone, without symbol: "1.234,56", "-10,00" (or "1,234.56")."""
        return f"{self._sign}{self._unsigned_number()}"

    def format_plain(self) -> str:
        """The number without thousands separators: "-1234,56" (or "-1234.56").
        Spreadsheets read it as a number, while "1.234,56" may be taken as text."""
        units, cents = divmod(abs(self.cents), CENTS_PER_UNIT)
        return f"{self._sign}{units}{self._decimal_part(cents)}"

    @property
    def _sign(self) -> str:
        return "-" if self.is_negative else ""

    def _unsigned_number(self) -> str:
        units, cents = divmod(abs(self.cents), CENTS_PER_UNIT)
        return f"{grouped(units)}{self._decimal_part(cents)}"

    def _decimal_part(self, cents: int) -> str:
        """ ",56" (or ".56"), or nothing for a currency without cents."""
        return f"{current_format().decimal}{cents:02d}" if self.currency.decimals else ""

    def __str__(self) -> str:
        return self.format()

    def _require_same_currency(self, other: Money) -> None:
        if self.currency is not other.currency:
            raise CurrencyMismatchError(
                f"Cannot combine {self.currency.value} and {other.currency.value}"
                " without converting"
            )
