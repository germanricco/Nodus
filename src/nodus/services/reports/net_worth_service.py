"""Total money across accounts, in each currency and converted, today or along a period."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from nodus.models.currency import TOTAL_CURRENCIES, Currency
from nodus.models.identity import saved_id
from nodus.models.money import Money
from nodus.models.period import Period
from nodus.models.transaction_filter import TransactionFilter
from nodus.services.accounts.account_service import AccountService
from nodus.services.accounts.exchange_rate_service import ExchangeRateService
from nodus.services.conversion import relative_change
from nodus.services.transactions.transaction_service import TransactionService

# Up to about a quarter, the trend has a point per day; longer periods, one per month end.
DAILY_POINTS_MAX_DAYS = 92


@dataclass(frozen=True)
class NetWorth:
    """What the user has, as of a date.

    ``by_currency`` adds the balances held in each currency without converting anything:
    pesos and dollars always, other currencies when some account holds them.
    ``total_in`` expresses everything in pesos or in dollars, at the rates of its day; it
    is None for one of them when a conversion was needed and that currency has no rate.
    """

    by_currency: dict[Currency, Money]
    total_in: dict[Currency, Money | None]


@dataclass(frozen=True)
class NetWorthPoint:
    """The net worth at the end of ``day``, one point of the trend chart."""

    day: date
    net_worth: NetWorth


@dataclass(frozen=True)
class Composition:
    """What each currency held is worth in one currency, for the bar of shares. A part
    without a rate is None; ``whole`` adds up the parts above zero."""

    parts: dict[Currency, Money | None]
    whole: Money

    def share(self, held: Currency) -> float | None:
        """``held``'s part of the whole, a debt counting as nothing; None without a rate
        or without a whole above zero."""
        part = self.parts.get(held)
        if part is None or self.whole.cents <= 0:
            return None
        return max(0, part.cents) / self.whole.cents


@dataclass(frozen=True)
class TrendChange:
    """How a trend moved: from ``first``, the total on ``start_day``, to ``end``'s."""

    first: Money
    start_day: date
    end: NetWorthPoint
    last: Money

    @property
    def difference(self) -> Money:
        return self.last - self.first

    @property
    def change(self) -> float | None:
        return relative_change(self.last, self.first)


def trend_change(
    history: list[NetWorthPoint],
    opening: NetWorth | None,
    opening_day: date | None,
    currency: Currency,
) -> TrendChange | None:
    """The change in ``currency`` from the opening balance (the end of ``opening_day``) to
    the last point with a total. Without a rate for the opening, it is measured from the
    first point that has one; None with nothing to measure."""
    known = [p for p in history if p.net_worth.total_in[currency] is not None]
    first = opening.total_in[currency] if opening else None
    start_day = opening_day
    if first is None and len(known) >= 2:
        first, start_day = known[0].net_worth.total_in[currency], known[0].day
    if not known or first is None or start_day is None:
        return None
    end = known[-1]
    last = end.net_worth.total_in[currency]
    assert last is not None
    return TrendChange(first, start_day, end, last)


@dataclass(frozen=True)
class MonthEnds:
    """The net worth at each month end of a period, after the ``opening`` one (the day
    before it starts), with how much of each month's change came from the rates."""

    opening: NetWorth
    points: list[NetWorthPoint]
    rate_effects: list[Money | None]


def trend_days(period: Period, today: date) -> list[date]:
    """The days a trend shows along ``period``, up to ``today``: each one for up to
    ``DAILY_POINTS_MAX_DAYS``, otherwise each month end and the last day."""
    end = min(period.end, today)
    if end < period.start:
        return []
    if period.days <= DAILY_POINTS_MAX_DAYS:
        return [period.start + timedelta(days=i) for i in range((end - period.start).days + 1)]
    return [*(month.end for month in period.months() if month.end < end), end]


class NetWorthService:
    """Combines account balances and exchange rates. Archived accounts are left out, and so
    are the ones kept out of every total (``Account.excluded``), such as one shared with a
    band: money moved there leaves the net worth as it leaves the user's hands."""

    def __init__(
        self,
        accounts: AccountService,
        transactions: TransactionService,
        exchange_rates: ExchangeRateService,
    ) -> None:
        self._accounts = accounts
        self._transactions = transactions
        self._exchange_rates = exchange_rates

    def net_worth(self, day: date) -> NetWorth:
        """Balances at the end of ``day``, converted at that day's rate."""
        currencies = self._counted_currencies()
        return self._net_worth(self._by_currency(currencies, self._accounts.balances(day)), day)

    def history(self, period: Period, today: date) -> list[NetWorthPoint]:
        """The net worth along ``period``, up to ``today`` (the future has no data yet).

        Daily for periods of up to ``DAILY_POINTS_MAX_DAYS``, otherwise at each month end.
        """
        days = trend_days(period, today)
        return self._points(period, days) if days else []

    def account_history(
        self, account_id: int, today: date, since: date | None = None
    ) -> list[tuple[date, Money]]:
        """The balance of one account along its whole life, from its first movement or
        value update to ``today``, on the days ``trend_days`` picks; archived accounts
        included. ``since`` cuts off what came before, for a shorter look."""
        span = self._transactions.date_range(TransactionFilter(account_id=account_id))
        adjustments = self._accounts.value_adjustments(account_id)
        starts = [today] + ([span[0]] if span else []) + [a.occurred_on for a in adjustments[:1]]
        start = min(starts) if since is None else max(min(starts), min(since, today))
        period = Period(start, today)
        balance = self._accounts.balance(account_id, period.start - timedelta(days=1))
        changes = [
            (t.occurred_on, t.signed_amount)
            for t in self._transactions.list_transactions(
                TransactionFilter(account_id=account_id, start=period.start, end=today)
            )
        ]
        changes += [(a.occurred_on, a.amount) for a in adjustments if a.occurred_on <= today]
        changes.sort(key=lambda change: change[0])
        points, index = [], 0
        for day in trend_days(period, today):
            while index < len(changes) and changes[index][0] <= day:
                balance += changes[index][1]
                index += 1
            points.append((day, balance))
        return points

    def month_ends(self, period: Period, today: date) -> list[NetWorthPoint]:
        """The net worth at the end of each month of ``period``; the last point is today
        when the period reaches it."""
        end = min(period.end, today)
        if end < period.start:
            return []
        ends = [month.end for month in period.months() if month.end < end]
        return self._points(period, [*ends, end])

    def month_ends_with_effects(self, period: Period, today: date, target: Currency) -> MonthEnds:
        """``month_ends`` with the opening balance and each month's ``rate_effect`` in
        ``target``, for the table of month ends."""
        points = self.month_ends(period, today)
        opening_day = period.start - timedelta(days=1)
        starts = [opening_day, *(point.day for point in points[:-1])]
        effects = [
            self.rate_effect(point, start, target)
            for point, start in zip(points, starts, strict=False)
        ]
        return MonthEnds(self.net_worth(opening_day), points, effects)

    def composition(self, net_worth: NetWorth, target: Currency, day: date) -> Composition:
        """What each currency of ``net_worth`` is worth in ``target`` at ``day``'s rate."""
        convert = self._exchange_rates.convert
        parts = {
            held: convert(amount, target, day) for held, amount in net_worth.by_currency.items()
        }
        positive = [p for p in parts.values() if p is not None and p.cents > 0]
        whole = sum(positive[1:], positive[0]) if positive else Money.zero(target)
        return Composition(parts, whole)

    def _points(self, period: Period, days: list[date]) -> list[NetWorthPoint]:
        """The net worth at the end of each of ``days``, in order within ``period``.

        Balances are read once at the start and then advanced with the period's movements,
        instead of one query per point.
        """
        end = days[-1]
        currencies = self._counted_currencies()
        balances = self._accounts.balances(period.start - timedelta(days=1))
        by_currency = self._by_currency(currencies, balances)
        # Every change to a balance in the period: movements and value adjustments.
        changes = [
            (t.occurred_on, t.account_id, t.signed_amount)
            for t in self._transactions.list_transactions(
                TransactionFilter(start=period.start, end=end)
            )
        ]
        changes += [
            (a.occurred_on, a.account_id, a.amount)
            for a in self._accounts.value_adjustments(period=Period(period.start, end))
        ]
        changes.sort(key=lambda change: change[0])

        points = []
        index = 0
        for day in days:
            while index < len(changes) and changes[index][0] <= day:
                _day, account_id, amount = changes[index]
                index += 1
                if account_id in currencies:  # archived and excluded accounts are left out
                    by_currency[amount.currency] += amount
            points.append(NetWorthPoint(day, self._net_worth(dict(by_currency), day)))
        return points

    def _counted_currencies(self) -> dict[int, Currency]:
        """The currency of each account the net worth adds up: active and not excluded."""
        return {saved_id(a): a.currency for a in self._accounts.list_accounts() if not a.excluded}

    def rate_effect(self, end: NetWorthPoint, start_day: date, target: Currency) -> Money | None:
        """How much of the change in ``target`` since ``start_day`` comes from the rates
        moving, not from the user's movements: what is held at the end, valued at the end's
        rates minus at those of ``start_day``. None when a rate is missing.

        Each day is valued at its own rate, so the same history can rise in pesos and fall
        in dollars; this is the part that tells them apart.
        """
        at_end = end.net_worth.total_in[target]
        at_start = self._total_in(end.net_worth.by_currency, target, start_day)
        if at_end is None or at_start is None:
            return None
        return at_end - at_start

    def _by_currency(
        self, currencies: dict[int, Currency], balances: dict[int, Money]
    ) -> dict[Currency, Money]:
        """The ``balances`` of the accounts in ``currencies`` (id to currency), added up per
        currency, with every total currency present even at zero."""
        by_currency = self._zeros(set(currencies.values()))
        for account_id, currency in currencies.items():
            by_currency[currency] += balances[account_id]
        return by_currency

    @staticmethod
    def _zeros(held: set[Currency]) -> dict[Currency, Money]:
        """Zero in pesos, dollars and each currency in ``held``, in the currencies' order."""
        return {c: Money.zero(c) for c in Currency if c in TOTAL_CURRENCIES or c in held}

    def _net_worth(self, by_currency: dict[Currency, Money], day: date) -> NetWorth:
        total_in = {target: self._total_in(by_currency, target, day) for target in TOTAL_CURRENCIES}
        return NetWorth(by_currency, total_in)

    def _total_in(
        self, by_currency: dict[Currency, Money], target: Currency, day: date
    ) -> Money | None:
        total = Money.zero(target)
        for amount in by_currency.values():
            if amount.is_zero:
                continue
            converted = self._exchange_rates.convert(amount, target, day)
            if converted is None:
                return None
            total += converted
        return total
