from decimal import Decimal

import pytest

from nodus.models.currency import Currency
from nodus.models.money import CurrencyMismatchError, Money

ARS = Currency.ARS
USD = Currency.USD


class TestConstruction:
    @pytest.mark.parametrize(
        ("value", "expected_cents"),
        [("1234.56", 123456), (Decimal("0.1"), 10), (7, 700), ("-3.5", -350), ("0", 0)],
    )
    def test_from_decimal(self, value, expected_cents):
        assert Money.from_decimal(value, ARS).cents == expected_cents

    @pytest.mark.parametrize(
        ("value", "expected_cents"), [("0.125", 12), ("0.135", 14), ("-0.125", -12)]
    )
    def test_from_decimal_rounds_half_to_even(self, value, expected_cents):
        assert Money.from_decimal(value, ARS).cents == expected_cents

    def test_rejects_float(self):
        with pytest.raises(TypeError):
            Money.from_decimal(0.1, ARS)  # type: ignore[arg-type]  # the wrong type on purpose

    @pytest.mark.parametrize("cents", [1.5, "100", True])
    def test_rejects_non_int_cents(self, cents):
        with pytest.raises(TypeError):
            Money(cents, ARS)

    def test_zero(self):
        assert Money.zero(USD) == Money(0, USD)
        assert Money.zero(USD).is_zero

    def test_to_decimal_round_trips(self):
        assert Money.from_decimal("1234.56", ARS).to_decimal() == Decimal("1234.56")

    def test_is_immutable(self):
        money = Money(100, ARS)
        with pytest.raises(AttributeError):
            money.cents = 200  # type: ignore[misc]  # writing it on purpose, to see it fail


class TestArithmetic:
    def test_add(self):
        assert Money(150, ARS) + Money(250, ARS) == Money(400, ARS)

    def test_subtract(self):
        assert Money(150, ARS) - Money(250, ARS) == Money(-100, ARS)

    def test_negate(self):
        assert -Money(150, USD) == Money(-150, USD)
        assert (-Money(150, USD)).is_negative

    def test_compare(self):
        assert Money(100, ARS) < Money(200, ARS)
        assert max(Money(300, ARS), Money(200, ARS)) == Money(300, ARS)

    def test_equality_includes_currency(self):
        assert Money(100, ARS) != Money(100, USD)

    @pytest.mark.parametrize(
        "operation",
        [lambda a, b: a + b, lambda a, b: a - b, lambda a, b: a < b],
        ids=["add", "subtract", "compare"],
    )
    def test_mixing_currencies_fails(self, operation):
        with pytest.raises(CurrencyMismatchError):
            operation(Money(100, ARS), Money(100, USD))


class TestFormat:
    @pytest.mark.parametrize(
        ("money", "expected"),
        [
            (Money(123456, ARS), "$\xa01.234,56"),
            (Money(1000, USD), "US$\xa010,00"),
            (Money(-5, ARS), "-$\xa00,05"),
            (Money(0, ARS), "$\xa00,00"),
            (Money(123456789012, USD), "US$\xa01.234.567.890,12"),
        ],
    )
    def test_format(self, money, expected):
        assert money.format() == expected
        assert str(money) == expected


class TestCurrencyWithoutCents:
    """The Chilean peso has no cents: amounts round to whole units and show none."""

    def test_rounds_to_whole_units(self):
        assert Money.from_decimal("1234.5", Currency.CLP).cents == 123400  # half to even
        assert Money.from_decimal("1235.5", Currency.CLP).cents == 123600

    def test_formats_without_decimals(self):
        money = Money.from_decimal("-1234567", Currency.CLP)

        assert money.format() == "-CLP$\xa01.234.567"
        assert money.format_plain() == "-1234567"

    def test_euro_keeps_its_cents(self):
        assert Money.from_decimal("10.5", Currency.EUR).format() == "€\xa010,50"


def test_in_english_amounts_have_a_decimal_point_and_no_space(english):
    assert Money(123_456, Currency.ARS).format() == "$1,234.56"
    assert Money(-1_000, Currency.USD).format() == "-US$10.00"
    assert Money(-123_456, Currency.ARS).format_number() == "-1,234.56"
    assert Money(-123_456, Currency.ARS).format_plain() == "-1234.56"
    assert Money(1_500_000, Currency.CLP).format() == "CLP$15,000"


class TestShare:
    def test_is_the_part_over_the_whole(self):
        assert Money(2_500, ARS).share_of(Money(10_000, ARS)) == 0.25

    @pytest.mark.parametrize("whole", [0, -100], ids=["zero", "negative"])
    def test_of_a_whole_not_above_zero_is_none(self, whole):
        assert Money(100, ARS).share_of(Money(whole, ARS)) is None

    def test_needs_the_same_currency(self):
        with pytest.raises(CurrencyMismatchError):
            Money(100, ARS).share_of(Money(100, USD))
