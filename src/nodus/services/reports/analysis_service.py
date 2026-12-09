"""Figures for the analysis page: long trends of spending, income and savings.

They count the same way as the dashboard (shared ``converted_movements``): transfers are
left out, dollars are converted at the rate of their day and those without a rate are
counted apart. The net worth trend comes from ``NetWorthService.history``.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import Enum

from nodus.i18n import N_, _
from nodus.models.category import Category
from nodus.models.currency import HOME_CURRENCY
from nodus.models.identity import saved_id
from nodus.models.money import Money
from nodus.models.payee import Payee
from nodus.models.period import Month, Period
from nodus.models.tag import Tag
from nodus.models.transaction import TransactionType
from nodus.models.transaction_filter import TransactionFilter
from nodus.services.accounts.exchange_rate_service import ExchangeRateService
from nodus.services.classification.category_service import CategoryService
from nodus.services.classification.payee_service import PayeeService
from nodus.services.conversion import (
    ConvertedMovement,
    ConvertedMovements,
    FlowTotals,
    average_per_month,
    converted_movements,
    flow_totals,
    period_filter,
    positive_totals,
    relative_change,
)
from nodus.services.reports.dashboard_service import CategoryTotal, MonthFlow, month_flows
from nodus.services.transactions.transaction_service import TransactionService


class Metric(Enum):
    """What the trends report adds up; its value is its name, marked for translation."""

    EXPENSES = N_("Gastos")
    INCOME = N_("Ingresos")
    SAVINGS = N_("Ahorro")

    @property
    def label(self) -> str:
        """Its name in the language Nodus is in."""
        return _(self.value)

    @property
    def kind(self) -> TransactionType | None:
        """The movements it adds up; None for savings, which nets both."""
        return {
            Metric.EXPENSES: TransactionType.EXPENSE,
            Metric.INCOME: TransactionType.INCOME,
        }.get(self)


@dataclass(frozen=True)
class MonthTrend:
    """One month of the trend: its total and, except for savings, its split by top-level
    category, largest first."""

    month: Month
    total: Money
    by_category: list[CategoryTotal]


@dataclass(frozen=True)
class PayeeTotal:
    """What went to (or came from) a payee; ``payee`` is None for movements without one."""

    payee: Payee | None
    total: Money
    count: int


@dataclass(frozen=True)
class TagTotal:
    """What the movements with a tag add up to. A movement with several tags counts in
    each of them, so these totals may add up to more than the period's."""

    tag: Tag
    total: Money
    count: int


@dataclass(frozen=True)
class Trends:
    """A metric month by month along a period, against the period of the same length right
    before it. ``categories``, ``payees`` and ``tags`` are empty for savings; ``history``
    holds the months that count in the average (``Period.months_since``)."""

    metric: Metric
    period: Period
    months: list[MonthTrend]
    total: Money
    previous_total: Money
    categories: list[CategoryTotal]  # largest first
    payees: list[PayeeTotal]  # largest first, "without payee" last
    tags: list[TagTotal]  # largest first; untagged movements are left out
    unconverted: int
    history: list[Month]

    @property
    def change(self) -> float | None:
        return relative_change(self.total, self.previous_total)

    @property
    def average(self) -> Money:
        """The monthly average of the months with a history: one month of use averages
        that month, not that month spread over the whole period."""
        counted = [m.total for m in self.months if m.month in self.history]
        if not counted:
            return Money.zero(HOME_CURRENCY)
        return Money(round(_sum(counted).cents / len(counted)), HOME_CURRENCY)


@dataclass(frozen=True)
class CashFlowReport:
    """Income, expenses and savings of each month of a period, with the totals of the
    period and of the one before it. ``history`` holds its months with a history
    (``Period.months_since``)."""

    period: Period
    months: list[MonthFlow]
    current: FlowTotals
    previous: FlowTotals
    unconverted: int
    history: list[Month]

    @property
    def income_change(self) -> float | None:
        return relative_change(self.current.income, self.previous.income)

    @property
    def expenses_change(self) -> float | None:
        return relative_change(self.current.expenses, self.previous.expenses)

    @property
    def savings_change(self) -> float | None:
        return relative_change(self.current.savings, self.previous.savings)

    @property
    def savings_rate_change(self) -> float | None:
        """How far the savings rate moved, in points (0.05 is five points); None when
        either period had no income."""
        current, previous = self.current.savings_rate, self.previous.savings_rate
        if current is None or previous is None:
            return None
        return current - previous


@dataclass(frozen=True)
class RecordMonths:
    """What a payee or a tag added up each month of its page, oldest first: income minus
    expenses in pesos, as its total. ``average`` is per month since its first movement in
    those months; None without one."""

    months: list[tuple[Month, Money]]
    average: Money | None


def _sum(amounts: Iterable[Money]) -> Money:
    return sum(amounts, Money.zero(HOME_CURRENCY))


class AnalysisService:
    """The figures of Análisis, in pesos: month by month trends and the breakdowns by
    category, payee and tag."""

    def __init__(
        self,
        transactions: TransactionService,
        categories: CategoryService,
        payees: PayeeService,
        exchange_rates: ExchangeRateService,
    ) -> None:
        self._transactions = transactions
        self._categories = categories
        self._payees = payees
        self._exchange_rates = exchange_rates

    def trends(self, period: Period, metric: Metric, today: date | None = None) -> Trends:
        converted = self._converted(period)
        movements = converted.movements
        months = period.from_month(self._transactions.first_month()).months()
        previous = self._converted(period.previous()).movements
        history = self._transactions.history_months(period, today)
        if metric is Metric.SAVINGS:
            month_totals = [
                MonthTrend(flow.month, flow.savings, []) for flow in month_flows(movements, months)
            ]
            return Trends(
                metric, period, month_totals, _sum(m.total for m in month_totals),
                _savings(previous), [], [], [], converted.unconverted, history,
            )  # fmt: skip
        kind = metric.kind
        chosen = [m for m in movements if m.kind is kind]
        categories = {saved_id(c): c for c in self._categories.list_categories()}
        return Trends(
            metric=metric,
            period=period,
            months=[self._month_trend(month, chosen, categories) for month in months],
            total=_sum(m.amount for m in chosen),
            previous_total=_sum(m.amount for m in previous if m.kind is kind),
            categories=self._by_category(chosen, categories),
            payees=self._by_payee(chosen),
            tags=self._by_tag(chosen),
            unconverted=converted.unconverted,
            history=history,
        )

    def cash_flow(self, period: Period, today: date | None = None) -> CashFlowReport:
        converted = self._converted(period)
        previous = self._converted(period.previous()).movements
        return CashFlowReport(
            period=period,
            months=month_flows(
                converted.movements, period.from_month(self._transactions.first_month()).months()
            ),
            current=flow_totals(converted.movements),
            previous=flow_totals(previous),
            unconverted=converted.unconverted,
            history=self._transactions.history_months(period, today),
        )

    def record_months(self, criteria: TransactionFilter, today: date) -> RecordMonths:
        """The movements matching ``criteria`` (a payee's, a tag's) month by month, over
        the last months a record's page adds up. The months start with the app's first
        movement, as every chart, so a month at zero is one where nothing happened."""
        movements = converted_movements(self._transactions, self._exchange_rates, criteria)
        by_month: dict[Month, Money] = defaultdict(lambda: Money.zero(HOME_CURRENCY))
        for movement in movements.movements:
            amount = movement.amount
            income = movement.kind is TransactionType.INCOME
            by_month[Month.of(movement.transaction.occurred_on)] += amount if income else -amount
        window = Period.recent(today)
        first_on = min((m.transaction.occurred_on for m in movements.movements), default=None)
        active = window.months_since(first_on, today) if first_on else []
        charted = window.from_month(self._transactions.first_month())
        return RecordMonths(
            [(month, by_month[month]) for month in charted.months()],
            average_per_month(by_month, active),
        )

    def _converted(self, period: Period) -> ConvertedMovements:
        return converted_movements(self._transactions, self._exchange_rates, period_filter(period))

    def _month_trend(
        self, month: Month, movements: list[ConvertedMovement], categories: dict[int, Category]
    ) -> MonthTrend:
        in_month = [m for m in movements if Month.of(m.transaction.occurred_on) == month]
        return MonthTrend(
            month, _sum(m.amount for m in in_month), self._by_category(in_month, categories)
        )

    @staticmethod
    def _by_category(
        movements: list[ConvertedMovement], categories: dict[int, Category]
    ) -> list[CategoryTotal]:
        """Totals by top-level category, subcategories included, largest first."""
        totals: dict[int, Money] = defaultdict(lambda: Money.zero(HOME_CURRENCY))
        counts: dict[int, int] = defaultdict(int)
        for movement in movements:
            category = categories[movement.category_id]
            top = category.parent_id or saved_id(category)
            totals[top] += movement.amount
            counts[top] += 1
        return [
            CategoryTotal(categories[i], total, counts[i]) for i, total in positive_totals(totals)
        ]

    def _by_payee(self, movements: list[ConvertedMovement]) -> list[PayeeTotal]:
        payees = {p.id: p for p in self._payees.list_payees()}
        totals: dict[int | None, Money] = defaultdict(lambda: Money.zero(HOME_CURRENCY))
        counts: dict[int | None, int] = defaultdict(int)
        for movement in movements:
            totals[movement.transaction.payee_id] += movement.amount
            counts[movement.transaction.payee_id] += 1
        ranked = [
            PayeeTotal(payees[payee_id], total, counts[payee_id])
            for payee_id, total in positive_totals(totals)
            if payee_id is not None
        ]
        if None in totals:
            ranked.append(PayeeTotal(None, totals[None], counts[None]))
        return ranked

    def _by_tag(self, movements: list[ConvertedMovement]) -> list[TagTotal]:
        tags_by_transaction = self._transactions.tags_for(
            [saved_id(m.transaction) for m in movements]
        )
        tags: dict[int, Tag] = {}
        totals: dict[int, Money] = defaultdict(lambda: Money.zero(HOME_CURRENCY))
        counts: dict[int, int] = defaultdict(int)
        for movement in movements:
            for tag in tags_by_transaction.get(saved_id(movement.transaction), []):
                tag_id = saved_id(tag)
                tags[tag_id] = tag
                totals[tag_id] += movement.amount
                counts[tag_id] += 1
        return [TagTotal(tags[i], total, counts[i]) for i, total in positive_totals(totals)]


def _savings(movements: list[ConvertedMovement]) -> Money:
    return flow_totals(movements).savings
