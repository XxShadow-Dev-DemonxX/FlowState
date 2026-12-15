from datetime import date, timedelta
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from statement_generator import ledger
from statement_generator.model import Account, Statement, Transaction
from statement_generator.parsers import parse_file

ACCOUNT = Account("ASB", "12", "1234", "0000001-50", "Test")
cents = st.integers(min_value=-10_000_000, max_value=10_000_000).map(lambda c: Decimal(c) / 100)


def make_statement(amounts, closing):
    start = date(2025, 1, 1)
    transactions = tuple(
        Transaction(date=start + timedelta(days=i), amount=Decimal(a), payee=f"P{i}")
        for i, a in enumerate(amounts)
    )
    return Statement(ACCOUNT, start, start + timedelta(days=60), Decimal(closing), transactions)


def test_opening_balance_works_back_from_closing():
    statement = make_statement(["-12.00", "150.00", "-24.50"], "245.67")
    assert ledger.opening_balance(statement) == Decimal("132.17")


def test_running_balances():
    statement = make_statement(["-12.00", "150.00", "-24.50"], "245.67")
    assert ledger.running_balances(statement) == [Decimal("120.17"), Decimal("270.17"), Decimal("245.67")]


def test_no_transactions_opening_equals_closing():
    statement = make_statement([], "50.00")
    assert ledger.opening_balance(statement) == Decimal("50.00")
    assert ledger.running_balances(statement) == []


def test_sample_opening_balance(sample_paths):
    assert ledger.opening_balance(parse_file(sample_paths[0])) == Decimal("386.42")


def test_amounts_that_drift_in_floating_point_are_exact():
    # 0.1 + 0.2 != 0.3 in floats; must be exact here.
    statement = make_statement(["0.10", "0.20"], "0.30")
    assert ledger.opening_balance(statement) == Decimal("0.00")


@given(amounts=st.lists(cents, max_size=200), closing=cents)
def test_running_balance_always_ends_at_closing_balance(amounts, closing):
    statement = make_statement(amounts, closing)
    balances = ledger.running_balances(statement)
    if balances:
        assert balances[-1] == statement.closing_balance
    else:
        assert ledger.opening_balance(statement) == statement.closing_balance


@given(amounts=st.lists(cents, max_size=200), closing=cents)
def test_each_balance_is_previous_plus_amount(amounts, closing):
    statement = make_statement(amounts, closing)
    previous = ledger.opening_balance(statement)
    for transaction, balance in zip(statement.transactions, ledger.running_balances(statement)):
        assert balance == previous + transaction.amount
        previous = balance
