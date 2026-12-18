# Totals and chart data across all accounts, for the Summary sheet

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from statement_generator import ledger
from statement_generator.dates import MONTHS
from statement_generator.model import Statement

# Shorter ranges than this are grouped by week instead of by month
WEEKLY_UNDER_DAYS = 62


@dataclass(frozen=True)
class Totals:
    name: str
    opening: Decimal
    money_in: Decimal
    money_out: Decimal
    closing: Decimal

    @property
    def net(self) -> Decimal:
        return self.money_in - self.money_out


@dataclass(frozen=True)
class Period:
    start: date
    label: str
    money_in: Decimal
    money_out: Decimal

    @property
    def net(self) -> Decimal:
        return self.money_in - self.money_out


def account_totals(statement: Statement) -> Totals:
    return Totals(statement.account.label, ledger.opening_balance(statement), ledger.money_in(statement),
                  ledger.money_out(statement), statement.closing_balance)


def combined_totals(totals: list[Totals], moved: Decimal = Decimal(0)) -> Totals:
    # moved is money that went between these accounts, so it's neither income nor spending
    def total(field):
        return sum((getattr(t, field) for t in totals), Decimal(0))
    return Totals("All accounts", total("opening"), total("money_in") - moved, total("money_out") - moved,
                  total("closing"))


def date_range(statement: Statement) -> tuple[date, date]:
    # The period, stretched to cover any transactions dated outside it. Dates are taken in any
    # order, so a file with the To date before the From date still has a range
    dates = [statement.start, statement.end, *(t.date for t in statement.transactions)]
    return min(dates), max(dates)


def overall_range(statements: list[Statement]) -> tuple[date, date]:
    ranges = [date_range(s) for s in statements]
    return min(r[0] for r in ranges), max(r[1] for r in ranges)


def is_weekly(statements: list[Statement]) -> bool:
    first, last = overall_range(statements)
    return (last - first).days < WEEKLY_UNDER_DAYS


def _period_start(d: date, weekly: bool) -> date:
    # Weeks start on Monday
    return d - timedelta(days=d.weekday()) if weekly else d.replace(day=1)


def _next_period(d: date, weekly: bool) -> date:
    if weekly:
        return d + timedelta(days=7)
    return date(d.year + d.month // 12, d.month % 12 + 1, 1)


def periods(statements: list[Statement]) -> list[Period]:
    # Money in and out for every week or month in the range, including quiet ones
    weekly = is_weekly(statements)
    first, last = overall_range(statements)
    money_in, money_out = {}, {}
    start = _period_start(first, weekly)
    while start <= last:
        money_in[start] = money_out[start] = Decimal(0)
        start = _next_period(start, weekly)

    for s in statements:
        for t in s.transactions:
            start = _period_start(t.date, weekly)
            if t.amount > 0:
                money_in[start] += t.amount
            else:
                money_out[start] -= t.amount

    def label(d):
        return f"{d.day:02d} {MONTHS[d.month - 1]}" if weekly else f"{MONTHS[d.month - 1]} {d.year}"
    return [Period(start, label(start), money_in[start], money_out[start]) for start in money_in]


def daily_balances(statements: list[Statement]) -> list[tuple[date, list[Decimal | None]]]:
    # Each account's balance at the end of every day, or None on days outside its statement
    first, last = overall_range(statements)
    columns = []
    for s in statements:
        moved = {}
        for t in s.transactions:
            moved[t.date] = moved.get(t.date, Decimal(0)) + t.amount
        own_first, own_last = date_range(s)
        balance = ledger.opening_balance(s)
        column = {}
        day = own_first
        while day <= own_last:
            balance += moved.get(day, Decimal(0))
            column[day] = balance
            day += timedelta(days=1)
        columns.append(column)

    rows = []
    day = first
    while day <= last:
        rows.append((day, [column.get(day) for column in columns]))
        day += timedelta(days=1)
    return rows
