from datetime import date

from conftest import statement, tx

from statement_generator.checks import check_statement


def messages(s):
    return [n.message for n in check_statement(s)]


def test_normal_statement_has_no_notices():
    assert messages(statement([tx(1, -1), tx(31, 2)], closing=5)) == []


def test_transactions_outside_period():
    s = statement([tx(1, -1), tx(date(2025, 8, 2), -1), tx(date(2025, 6, 30), -1)], closing=5)
    assert messages(s) == ["2 transaction(s) fall outside the statement period 01/07/2025 to 31/07/2025."]


def test_balance_not_as_of_end_date():
    s = statement([tx(1, -1)], closing=5, balance_date=date(2025, 12, 1))
    assert messages(s) == ["the ledger balance is as of 01/12/2025, not the statement end date 31/07/2025, "
                           "so the balance column may be wrong. Export it again as the CSV with a Balance column to fix this."]


def test_missing_balance_date_is_fine():
    assert messages(statement([tx(1, -1)], closing=5, balance_date=None)) == []


def test_empty_statement():
    assert messages(statement([], closing=5)) == ["no transactions in this statement."]


def test_dates_backwards():
    s = statement([], closing=5, start=date(2025, 7, 31), end=date(2025, 7, 1))
    assert "the 'To date' is before the 'From date'." in messages(s)
