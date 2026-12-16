from datetime import date, timedelta
from decimal import Decimal

from conftest import statement, tx
from hypothesis import given
from hypothesis import strategies as st

from statement_generator import ledger, summary
from statement_generator.model import Account

SAVINGS = Account("ASB", "12", "1234", "0000009-00", "Savings")
cents = st.integers(min_value=-10_000_000, max_value=10_000_000).map(lambda c: Decimal(c) / 100)


def test_account_totals():
    t = summary.account_totals(statement([tx(1, -12.5), tx(2, 150), tx(3, -20)], closing=237.5))
    assert t == summary.Totals("0000001-50 (Everyday1)", Decimal("120"), Decimal("150"), Decimal("32.5"),
                               Decimal("237.5"))
    assert t.net == Decimal("117.5")
    assert t.opening + t.net == t.closing


def test_combined_totals_add_up():
    a = summary.account_totals(statement([tx(1, -10), tx(2, 40)], closing=100))
    b = summary.account_totals(statement([tx(5, -5)], closing=50, account=SAVINGS))
    total = summary.combined_totals([a, b])
    assert total == summary.Totals("All accounts", Decimal("125"), Decimal("40"), Decimal("15"), Decimal("150"))


def test_empty_statement_totals():
    t = summary.account_totals(statement([], closing=42))
    assert (t.opening, t.money_in, t.money_out, t.closing) == (42, 0, 0, 42)


def test_weekly_under_about_two_months():
    start = date(2025, 7, 1)
    assert summary.is_weekly([statement([], 0, start=start, end=start + timedelta(days=61))])
    assert not summary.is_weekly([statement([], 0, start=start, end=start + timedelta(days=62))])


def test_range_covers_every_account_and_stray_transactions():
    a = statement([tx(date(2025, 6, 28), -1)], closing=0)  # dated before its own period
    b = statement([], closing=0, start=date(2025, 7, 10), end=date(2025, 8, 15), account=SAVINGS)
    assert summary.overall_range([a, b]) == (date(2025, 6, 28), date(2025, 8, 15))


def test_range_when_to_date_is_before_from_date():
    s = statement([], closing=5, start=date(2025, 7, 31), end=date(2025, 7, 1))
    assert summary.overall_range([s]) == (date(2025, 7, 1), date(2025, 7, 31))
    assert summary.periods([s])
    assert summary.daily_balances([s])[-1] == (date(2025, 7, 31), [5])


def test_weeks_start_on_monday_and_include_quiet_weeks():
    # 1 Jul 2025 is a Tuesday
    s = statement([tx(1, 100), tx(1, -30), tx(20, -5)], closing=0)
    periods = summary.periods([s])
    assert [p.start for p in periods] == [date(2025, 6, 30) + timedelta(weeks=i) for i in range(5)]
    assert [p.label for p in periods] == ["30 Jun", "07 Jul", "14 Jul", "21 Jul", "28 Jul"]
    assert [(p.money_in, p.money_out) for p in periods] == [(100, 30), (0, 0), (0, 5), (0, 0), (0, 0)]  # 20 Jul is a Sunday
    assert periods[0].net == 70


def test_months_across_a_new_year():
    s = statement([tx(date(2025, 11, 3), -10), tx(date(2026, 1, 31), 25), tx(date(2026, 2, 1), -1)], closing=0,
                  start=date(2025, 11, 1), end=date(2026, 2, 28))
    periods = summary.periods([s])
    assert [p.label for p in periods] == ["Nov 2025", "Dec 2025", "Jan 2026", "Feb 2026"]
    assert [(p.money_in, p.money_out) for p in periods] == [(0, 10), (0, 0), (25, 0), (0, 1)]


def test_periods_add_up_across_accounts():
    a = statement([tx(1, 10), tx(9, -4)], closing=0)
    b = statement([tx(2, 7), tx(30, -3)], closing=0, account=SAVINGS)
    periods = summary.periods([a, b])
    assert sum(p.money_in for p in periods) == 17
    assert sum(p.money_out for p in periods) == 7


def test_daily_balances_are_end_of_day():
    s = statement([tx(2, -10), tx(2, 50), tx(4, -5)], closing=135, end=date(2025, 7, 5))
    rows = summary.daily_balances([s])
    assert [d for d, _ in rows] == [date(2025, 7, d) for d in range(1, 6)]
    assert [v[0] for _, v in rows] == [100, 140, 140, 135, 135]


def test_daily_balances_blank_outside_an_accounts_statement():
    a = statement([], closing=1, end=date(2025, 7, 3))
    b = statement([], closing=2, start=date(2025, 7, 2), end=date(2025, 7, 4), account=SAVINGS)
    assert summary.daily_balances([a, b]) == [
        (date(2025, 7, 1), [1, None]),
        (date(2025, 7, 2), [1, 2]),
        (date(2025, 7, 3), [1, 2]),
        (date(2025, 7, 4), [None, 2]),
    ]


@given(rows=st.lists(st.tuples(st.integers(-5, 200), cents), max_size=40), closing=cents,
       length=st.integers(0, 150))
def test_summary_agrees_with_the_ledger(rows, closing, length):
    start = date(2025, 7, 1)
    txs = sorted((tx(start + timedelta(days=d), a) for d, a in rows), key=lambda t: t.date)
    s = statement(txs, closing, start=start, end=start + timedelta(days=length))
    periods = summary.periods([s])
    assert sum(p.money_in for p in periods) == ledger.money_in(s)
    assert sum(p.money_out for p in periods) == ledger.money_out(s)
    assert [p.start for p in periods] == sorted({p.start for p in periods})
    days = summary.daily_balances([s])
    assert days[-1][1][0] == s.closing_balance
    assert [d for d, _ in days] == [days[0][0] + timedelta(days=i) for i in range(len(days))]
