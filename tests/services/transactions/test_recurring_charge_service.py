from datetime import date, timedelta
from decimal import Decimal

import pytest
from factories import TODAY, ars, category_id, charge_draft, table_rows, usd

from nodus.models.recurring_charge import Frequency
from nodus.models.transaction import TransactionType
from nodus.services.errors import ValidationError


def quiet(services, charge_id, day) -> bool:
    return services.recurring.is_quiet(services.recurring.get(charge_id), day)


def create(services, account_id, amount, due=TODAY, **overrides):
    return services.recurring.create(charge_draft(services, account_id, amount, due, **overrides))


def test_create_sets_the_anchor_day_from_the_due_date(services, pesos):
    charge = create(services, pesos.id, ars("15000"), date(2026, 12, 31))

    assert charge.anchor_day == 31
    assert services.recurring.get(charge.id).amount == ars("15000")


@pytest.mark.parametrize(
    ("name", "amount", "message"),
    [
        ("  ", ars("100"), "nombre"),
        ("Internet", ars("0"), "mayor que cero"),
    ],
)
def test_create_validates_like_an_expense(services, pesos, name, amount, message):
    with pytest.raises(ValidationError, match=message):
        create(services, pesos.id, amount, name=name)


def test_create_rejects_an_income_category(services, pesos):
    salary = category_id(services, "Sueldo", TransactionType.INCOME)
    with pytest.raises(ValidationError, match="categoría"):
        create(services, pesos.id, ars("100"), category_id=salary)


def test_update_keeps_the_anchor_day_unless_the_schedule_changes(services, pesos):
    charge = create(services, pesos.id, ars("100"), date(2027, 1, 31))
    services.recurring.skip(charge.id)  # now due on 28/02, still anchored to the 31st

    services.recurring.update(
        charge.id, charge_draft(services, pesos.id, ars("120"), date(2027, 2, 28), name="Fibra")
    )
    assert services.recurring.get(charge.id).anchor_day == 31

    services.recurring.update(
        charge.id, charge_draft(services, pesos.id, ars("120"), date(2027, 3, 10))
    )
    assert services.recurring.get(charge.id).anchor_day == 10


def test_pay_records_the_expense_and_advances_from_the_due_date(services, pesos):
    charge = create(services, pesos.id, ars("15000"), date(2026, 10, 31))

    paid = services.recurring.pay(charge.id, ars("16200"), TODAY, pesos.id)

    assert paid.amount == ars("16200")
    assert paid.occurred_on == TODAY
    assert paid.note == "Internet"
    assert paid.category_id == charge.category_id
    assert services.accounts.balance(pesos.id) == ars("83800")
    # Paid late, but the calendar keeps the 30/11 that follows 31/10.
    assert services.recurring.get(charge.id).next_due_on == date(2026, 11, 30)


def test_pay_from_another_account(services, pesos):
    other = services.accounts.create("Efectivo", pesos.type, pesos.currency, ars("1000"))
    charge = create(services, pesos.id, ars("100"))

    services.recurring.pay(charge.id, ars("100"), TODAY, other.id)

    assert services.accounts.balance(other.id) == ars("900")


def test_a_failed_payment_leaves_the_charge_as_it_was(services, pesos, dollars):
    charge = create(services, pesos.id, ars("100"))

    with pytest.raises(ValidationError):
        services.recurring.pay(charge.id, ars("100"), TODAY, dollars.id)

    assert services.recurring.get(charge.id).next_due_on == TODAY
    assert services.accounts.balance(dollars.id) == usd("500")


def test_skip_advances_without_recording(services, pesos):
    charge = create(services, pesos.id, ars("100"))

    services.recurring.skip(charge.id)

    assert services.recurring.get(charge.id).next_due_on == date(2026, 12, 5)
    assert services.accounts.balance(pesos.id) == ars("100000")


def test_paused_charges_cannot_be_paid_and_leave_the_totals(services, pesos):
    charge = create(services, pesos.id, ars("100"))
    services.recurring.set_active(charge.id, False)

    with pytest.raises(ValidationError, match="pausa"):
        services.recurring.pay(charge.id, ars("100"), TODAY, pesos.id)
    assert services.recurring.summary(TODAY).active == 0
    assert services.recurring.upcoming(TODAY) == []

    services.recurring.set_active(charge.id, True)
    assert services.recurring.summary(TODAY).active == 1


def test_summary_converts_dollar_charges_at_the_latest_rate(services, pesos, dollars):
    create(services, pesos.id, ars("12000"))
    create(services, dollars.id, usd("120"), frequency=Frequency.ANNUAL)

    without_rate = services.recurring.summary(TODAY)
    assert without_rate.monthly == ars("12000")
    assert without_rate.unconverted_monthly == (usd("10"),)

    services.exchange_rates.set_rate(date(2026, 11, 1), Decimal("1000"))
    summary = services.recurring.summary(TODAY)
    assert summary.monthly == ars("22000")
    assert summary.unconverted_monthly == ()
    assert summary.yearly == ars("264000")
    assert summary.active == 2


def test_upcoming_lists_overdue_first_and_stops_at_the_horizon(services, pesos):
    create(services, pesos.id, ars("1"), date(2026, 11, 25), name="Más tarde")
    create(services, pesos.id, ars("1"), date(2026, 11, 10), name="Pronto")
    create(services, pesos.id, ars("1"), date(2026, 11, 1), name="Vencido")

    names = [c.name for c in services.recurring.upcoming(TODAY)]

    assert names == ["Vencido", "Pronto"]


def test_deleting_a_category_moves_its_charges_to_otros(services, pesos):
    gym = services.categories.create("Gimnasio", TransactionType.EXPENSE, "#123456")
    charge = create(services, pesos.id, ars("100"), category_id=gym.id)

    services.categories.delete(gym.id)

    otros = category_id(services, "Otros", TransactionType.EXPENSE)
    assert services.recurring.get(charge.id).category_id == otros


def test_deleting_an_account_deletes_its_charges(services, pesos):
    charge = create(services, pesos.id, ars("100"))
    assert services.recurring.count_for_account(pesos.id) == 1

    services.accounts.delete(pesos.id)

    assert services.recurring.list_charges() == []
    with pytest.raises(ValidationError):
        services.recurring.get(charge.id)


class TestDollarChargesPaidInPesos:
    """A fixed amount in dollars, such as a subscription, charged to a peso account."""

    @pytest.fixture
    def subscription(self, services, pesos):
        return create(services, pesos.id, usd("100"), date(2026, 11, 20), name="Suscripción")

    def test_only_dollars_can_be_paid_from_another_currency(self, services, dollars):
        with pytest.raises(ValidationError, match="solo los cargos en dólares"):
            create(services, dollars.id, ars("100"))

    def test_first_estimate_uses_the_saved_rate(self, services, subscription):
        assert services.recurring.estimated_payment(subscription, TODAY) is None
        assert services.recurring.summary(TODAY).unconverted_monthly == (usd("100"),)

        services.exchange_rates.set_rate(date(2026, 11, 1), Decimal("1500"))

        assert services.recurring.estimated_payment(subscription, TODAY) == ars("150000")
        assert services.recurring.summary(TODAY).monthly == ars("150000")

    def test_paying_keeps_the_rate_for_the_next_estimate(self, services, pesos, subscription):
        services.exchange_rates.set_rate(date(2026, 11, 1), Decimal("1500"))

        paid = services.recurring.pay(subscription.id, ars("165000"), TODAY, pesos.id)

        assert (paid.amount, paid.note) == (ars("165000"), "Suscripción (US$\xa0100,00)")
        charge = services.recurring.get(subscription.id)
        assert charge.amount == usd("100")
        assert charge.last_paid_rate == Decimal("1650")
        assert charge.next_due_on == date(2026, 12, 20)
        assert services.recurring.estimated_payment(charge, TODAY) == ars("165000")
        assert services.recurring.summary(TODAY).monthly == ars("165000")

    def test_editing_keeps_the_rate_per_dollar(self, services, pesos, subscription):
        services.recurring.pay(subscription.id, ars("165000"), TODAY, pesos.id)

        services.recurring.update(
            subscription.id,
            charge_draft(services, pesos.id, usd("120"), date(2026, 12, 20), name="Suscripción"),
        )

        charge = services.recurring.get(subscription.id)
        assert services.recurring.estimated_payment(charge, TODAY) == ars("198000")

    def test_paying_from_a_dollar_account_keeps_no_rate(self, services, dollars, subscription):
        services.recurring.pay(subscription.id, usd("100"), TODAY, dollars.id)

        assert services.recurring.get(subscription.id).last_paid_rate is None


class TestYaLoVi:
    """«Ya lo vi» puts off a warning until the day before the charge is due."""

    def test_it_puts_the_warning_off_until_the_day_before(self, services, pesos):
        charge = create(services, pesos.id, ars("100"), date(2026, 11, 10))

        assert services.recurring.mark_seen(charge.id, TODAY) == date(2026, 11, 9)
        assert quiet(services, charge.id, TODAY)
        assert quiet(services, charge.id, date(2026, 11, 8))
        assert not quiet(services, charge.id, date(2026, 11, 9))

        services.recurring.remind_again(charge.id, TODAY)
        assert not quiet(services, charge.id, TODAY)

    @pytest.mark.parametrize("due", [date(2026, 11, 6), date(2026, 11, 1)])
    def test_not_for_one_due_tomorrow_or_overdue(self, services, pesos, due):
        charge = create(services, pesos.id, ars("100"), due)

        with pytest.raises(ValidationError, match="no tiene un aviso"):
            services.recurring.mark_seen(charge.id, TODAY)

    def test_paying_or_skipping_warns_again_on_the_next_date(self, services, pesos):
        first = create(services, pesos.id, ars("100"), date(2026, 11, 10))
        second = create(services, pesos.id, ars("200"), date(2026, 11, 10), name="Luz")
        for charge in (first, second):
            services.recurring.mark_seen(charge.id, TODAY)

        services.recurring.pay(first.id, ars("100"), TODAY, pesos.id)
        services.recurring.skip(second.id)

        for charge in (first, second):  # the next date, a week before it is due
            due = services.recurring.get(charge.id).next_due_on
            assert not quiet(services, charge.id, due - timedelta(days=7))

    def test_undoing_a_payment_puts_it_back_seen(self, services, database, pesos):
        charge = create(services, pesos.id, ars("100"), date(2026, 11, 10))
        services.recurring.mark_seen(charge.id, TODAY)
        before = table_rows(database, "recurring_charges", "transactions")

        services.recurring.pay(charge.id, ars("100"), TODAY, pesos.id)
        services.undo.undo()

        assert table_rows(database, "recurring_charges", "transactions") == before
        assert quiet(services, charge.id, TODAY)

    def test_editing_keeps_it_unless_the_date_changes(self, services, pesos):
        charge = create(services, pesos.id, ars("100"), date(2026, 11, 10))
        services.recurring.mark_seen(charge.id, TODAY)

        services.recurring.update(
            charge.id, charge_draft(services, pesos.id, ars("120"), date(2026, 11, 10))
        )
        assert quiet(services, charge.id, TODAY)

        services.recurring.update(
            charge.id, charge_draft(services, pesos.id, ars("120"), date(2026, 11, 12))
        )
        assert not quiet(services, charge.id, TODAY)


def test_active_for_account_leaves_out_paused_charges_and_other_accounts(services, pesos, dollars):
    later = services.recurring.create(
        charge_draft(services, pesos.id, ars("100"), TODAY + timedelta(days=9), name="Gym")
    )
    soon = services.recurring.create(charge_draft(services, pesos.id, ars("200"), TODAY))
    paused = services.recurring.create(charge_draft(services, pesos.id, ars("300"), name="Club"))
    services.recurring.set_active(paused.id, False)
    services.recurring.create(charge_draft(services, dollars.id, usd("5"), name="Nube"))

    assert [c.id for c in services.recurring.active_for_account(pesos.id)] == [soon.id, later.id]
