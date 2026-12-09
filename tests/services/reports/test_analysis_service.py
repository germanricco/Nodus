import dataclasses
from datetime import date
from decimal import Decimal

import pytest
from factories import ars, category_id, eur, expense_draft, income_draft, usd

from nodus.models.period import Month, Period
from nodus.models.transaction import TransactionType
from nodus.models.transaction_filter import TransactionFilter
from nodus.services.conversion import FlowTotals
from nodus.services.reports.analysis_service import CashFlowReport, Metric
from nodus.services.transactions.transfer_service import TransferDraft

EXPENSE, INCOME = TransactionType.EXPENSE, TransactionType.INCOME
SEP_NOV = Period.of_months(Month(2026, 9), Month(2026, 11))


def spend(services, account, amount, on, **overrides):
    services.transactions.create(expense_draft(services, account.id, amount, on, **overrides))


def earn(services, account, amount, on, **overrides):
    services.transactions.create(income_draft(services, account.id, amount, on, **overrides))


@pytest.fixture
def history(services, pesos, dollars, euros):
    """Three months of movements, a transfer, a dollar expense, a euro one without a rate
    and one month in the previous period."""
    services.exchange_rates.set_rate(date(2026, 10, 1), Decimal("1000"))
    earn(services, pesos, ars("1000"), date(2026, 9, 1))
    spend(services, pesos, ars("300"), date(2026, 9, 5), payee_name="Coto")
    earn(services, pesos, ars("1000"), date(2026, 10, 1))
    spend(services, pesos, ars("200"), date(2026, 10, 5), payee_name="Coto")
    spend(services, dollars, usd("1"), date(2026, 10, 6), payee_name="Día")  # $ 1.000
    spend(services, euros, eur("2"), date(2026, 9, 20))  # the euro has no rate
    spend(
        services, pesos, ars("100"), date(2026, 11, 2),
        category_id=category_id(services, "Servicios", EXPENSE),
    )  # fmt: skip
    spend(services, pesos, ars("400"), date(2026, 6, 10))  # previous period
    services.transfers.create(
        TransferDraft(pesos.id, dollars.id, ars("5000"), date(2026, 10, 9), amount_in=usd("5"))
    )


class TestTrends:
    def test_expenses_month_by_month_without_transfers(self, services, history):
        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES)

        assert [m.month for m in trends.months] == SEP_NOV.months()
        assert [m.total for m in trends.months] == [ars("300"), ars("1200"), ars("100")]
        assert trends.total == ars("1600")
        assert trends.unconverted == 1

    def test_against_the_previous_period_of_the_same_length(self, services, history):
        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES)

        assert trends.previous_total == ars("400")
        assert trends.change == pytest.approx(3.0)

    def test_average_per_month(self, services, history):
        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES, date(2026, 11, 10))

        assert trends.average == ars("533.33")

    def test_one_month_of_use_averages_that_month(self, services, pesos):
        """A user's first month, seen over the last 12: the average is that month, not a
        twelfth of it."""
        spend(services, pesos, ars("56000"), date(2026, 11, 6))
        year = Period.last_months(12, date(2026, 11, 10))

        trends = services.analysis.trends(year, Metric.EXPENSES, date(2026, 11, 10))

        assert trends.history == [Month(2026, 11)]
        assert trends.average == ars("56000")

    def test_an_empty_month_after_the_first_movement_counts_as_zero(self, services, pesos):
        spend(services, pesos, ars("300"), date(2026, 9, 5))
        spend(services, pesos, ars("300"), date(2026, 11, 5))

        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES, date(2026, 11, 10))

        assert trends.average == ars("200")  # October spent nothing, and that says something

    def test_months_still_to_come_do_not_count(self, services, pesos):
        """A whole year seen in November: December has not come, even with an installment
        already logged in it."""
        spend(services, pesos, ars("1000"), date(2026, 10, 5))
        spend(services, pesos, ars("3000"), date(2026, 11, 5))
        spend(services, pesos, ars("5000"), date(2026, 12, 5))

        trends = services.analysis.trends(Period.year(2026), Metric.EXPENSES, date(2026, 11, 10))

        assert trends.history == [Month(2026, 10), Month(2026, 11)]
        assert trends.average == ars("2000")

    def test_the_first_movement_of_any_kind_starts_the_history(self, services, pesos):
        """An income in September starts the history: October and November without
        spending are months of zero spending."""
        earn(services, pesos, ars("1000"), date(2026, 9, 1))
        spend(services, pesos, ars("900"), date(2026, 11, 5))

        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES, date(2026, 11, 10))

        assert trends.average == ars("300")

    def test_savings_average_the_same_months(self, services, pesos):
        earn(services, pesos, ars("1000"), date(2026, 11, 1))
        spend(services, pesos, ars("400"), date(2026, 11, 5))
        year = Period.last_months(12, date(2026, 11, 10))

        trends = services.analysis.trends(year, Metric.SAVINGS, date(2026, 11, 10))

        assert trends.average == ars("600")

    def test_categories_and_payees_largest_first(self, services, history):
        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES)

        assert [(t.category.name, t.total, t.count) for t in trends.categories] == [
            ("Supermercado y comida", ars("1500"), 3),
            ("Servicios", ars("100"), 1),
        ]
        assert [(p.payee.name if p.payee else None, p.total, p.count) for p in trends.payees] == [
            ("Día", ars("1000"), 1),
            ("Coto", ars("500"), 2),
            (None, ars("100"), 1),
        ]

    def test_tags_count_each_movement_in_every_tag(self, services, pesos):
        spend(services, pesos, ars("300"), date(2026, 10, 3), tag_names=("Viaje", "Trabajo"))
        spend(services, pesos, ars("200"), date(2026, 10, 4), tag_names=("Viaje",))
        spend(services, pesos, ars("50"), date(2026, 10, 5))
        earn(services, pesos, ars("999"), date(2026, 10, 6), tag_names=("Sueldo extra",))

        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES)

        assert [(t.tag.name, t.total, t.count) for t in trends.tags] == [
            ("Viaje", ars("500"), 2),
            ("Trabajo", ars("300"), 1),
        ]
        assert services.analysis.trends(SEP_NOV, Metric.SAVINGS).tags == []

    def test_subcategories_add_up_in_their_parent(self, services, pesos):
        vivienda = category_id(services, "Vivienda", EXPENSE)
        alquiler = services.categories.create("Alquiler", EXPENSE, "#e67e22", parent_id=vivienda)
        spend(services, pesos, ars("700"), date(2026, 10, 3), category_id=alquiler.id)

        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES)

        assert [(t.category.id, t.total, t.count) for t in trends.categories] == [
            (vivienda, ars("700"), 1)
        ]
        # The chart starts in October, the first month with movements.
        assert trends.months[0].month == Month(2026, 10)
        assert trends.months[0].by_category[0].category.id == vivienda

    def test_income(self, services, history):
        trends = services.analysis.trends(SEP_NOV, Metric.INCOME)

        assert [m.total for m in trends.months] == [ars("1000"), ars("1000"), ars("0")]
        assert trends.categories[0].category.name == "Sueldo"

    def test_savings_can_be_negative_and_has_no_breakdown(self, services, history):
        trends = services.analysis.trends(SEP_NOV, Metric.SAVINGS)

        assert [m.total for m in trends.months] == [ars("700"), ars("-200"), ars("-100")]
        assert trends.total == ars("400")
        assert trends.previous_total == ars("-400")
        assert (trends.categories, trends.payees) == ([], [])

    def test_empty_period(self, services):
        trends = services.analysis.trends(SEP_NOV, Metric.EXPENSES)

        assert trends.total == ars("0")
        assert trends.history == []
        assert trends.average == ars("0")
        assert trends.change is None
        assert trends.categories == []


class TestCashFlow:
    def test_months_totals_and_savings_rate(self, services, history):
        report = services.analysis.cash_flow(SEP_NOV)

        assert [(m.income, m.expenses) for m in report.months] == [
            (ars("1000"), ars("300")),
            (ars("1000"), ars("1200")),
            (ars("0"), ars("100")),
        ]
        assert report.current.savings == ars("400")
        assert report.current.savings_rate == pytest.approx(0.2)
        assert report.months[2].savings_rate is None
        assert report.previous.expenses == ars("400")
        assert report.previous.savings_rate is None
        assert report.unconverted == 1

    def test_single_month_is_not_widened(self, services, history):
        report = services.analysis.cash_flow(Period.of_months(Month(2026, 10)))

        assert [m.month for m in report.months] == [Month(2026, 10)]


def test_cash_flow_changes_compare_with_the_previous_period():
    report = CashFlowReport(
        Period.of_months(Month(2026, 11)),
        [],
        FlowTotals(ars("1000"), ars("600")),
        FlowTotals(ars("800"), ars("600")),
        0,
        [],
    )

    assert report.income_change == pytest.approx(0.25)
    assert report.expenses_change == pytest.approx(0)
    assert report.savings_change == pytest.approx(1)
    assert report.savings_rate_change == pytest.approx(0.4 - 0.25)
    without_income = dataclasses.replace(report, previous=FlowTotals(ars("0"), ars("100")))
    assert without_income.savings_rate_change is None


def test_a_records_months_add_up_in_pesos_since_the_first_movement(services, pesos, dollars):
    """What a payee or a tag added up each month of its page: income minus expenses in
    pesos, dollars at the rate of their day; its average counts only the months since its
    first movement, not those before it."""
    services.exchange_rates.set_rate(date(2026, 10, 1), Decimal("1000"))
    services.transactions.create(income_draft(services, pesos.id, ars("50"), date(2026, 8, 3)))
    spend(services, pesos, ars("300"), date(2026, 9, 10), payee_name="Coto")
    spend(services, dollars, usd("1"), date(2026, 11, 2), payee_name="Coto")
    earn(services, pesos, ars("100"), date(2026, 11, 4), payee_name="Coto")
    coto = services.payees.find("Coto")

    months = services.analysis.record_months(TransactionFilter(payee_id=coto.id), date(2026, 11, 5))

    # The chart starts with the app, in August, not with the payee.
    assert months.months == [
        (Month(2026, 8), ars("0")),
        (Month(2026, 9), ars("-300")),
        (Month(2026, 10), ars("0")),
        (Month(2026, 11), ars("-900")),
    ]
    assert months.average == ars("-400")  # (-300 + 0 - 900) / 3
