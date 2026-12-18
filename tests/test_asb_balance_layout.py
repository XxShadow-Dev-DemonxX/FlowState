# ASB's export layout with a Balance column and opening/closing balance rows

from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from statement_generator import ledger
from statement_generator.checks import check_statement
from statement_generator.combine import combine
from statement_generator.convert import convert_files
from statement_generator.errors import StatementFormatError
from statement_generator.parsers import asb, parse_file

# The ledger balance is for the day of the export, not the To date
TEXT = """Created date / time : 19 December 2025 / 02:33:15
Bank 12; Branch 1234; Account 0000001-50 (Everyday1)
From date 20251101
To date 20251130
Ledger Balance : 80.50 as of 20251219
Date,Unique Id,Tran Type,Cheque Number,Payee,Memo,Amount,Balance

11/1/25,,,,Opening Balance,,,100.00
11/2/25,2025110201,D/D,,"GYM","fees",-15.00,85.00
11/5/25,2025110501,D/C,,"D/C FROM JANE","data",1030.00,"1,115.00"
11/29/25,2025112901,TFR OUT,,"MB TRANSFER","TO 12-1234- 0000002-00",-50.00,"1,065.00"
11/30/25,,,,Closing Balance,,,"1,065.00"
"""
DAY_FIRST = TEXT.replace("11/1/25,", "1/11/25,").replace("11/2/25,", "2/11/25,").replace("11/5/25,", "5/11/25,").replace(
    "11/29/25,", "29/11/25,").replace("11/30/25,", "30/11/25,")


def test_balances_come_from_the_opening_and_closing_rows():
    s = asb.parse_text(TEXT, "new.csv")
    assert (s.opening_balance, s.closing_balance) == (Decimal("100.00"), Decimal("1065.00"))
    assert s.balance_date == s.end == date(2025, 11, 30)
    assert ledger.opening_balance(s) == 100
    assert ledger.running_balances(s) == [85, 1115, 1065]
    assert check_statement(s) == []


def test_balance_rows_are_not_transactions():
    s = asb.parse_text(TEXT)
    assert [t.payee for t in s.transactions] == ["GYM", "D/C FROM JANE", "MB TRANSFER"]
    assert [t.source_line for t in s.transactions] == [9, 10, 11]


def test_payment_called_opening_balance_is_kept():
    s = asb.parse_text(TEXT.replace('"GYM"', '"Opening Balance"'))
    assert len(s.transactions) == 3
    assert s.opening_balance == 100


@pytest.mark.parametrize("text", [TEXT, DAY_FIRST])
def test_dates_either_way_round(text):
    # 11/2/25 is ambiguous, the unique ids settle it
    s = asb.parse_text(text)
    assert [t.date for t in s.transactions] == [date(2025, 11, 2), date(2025, 11, 5), date(2025, 11, 29)]


def test_no_transactions():
    rows = [line for line in TEXT.splitlines() if ",20251" not in line]
    s = asb.parse_text("\n".join(rows).replace('"1,065.00"', "100.00"))
    assert s.transactions == ()
    assert s.closing_balance == 100
    assert s.balance_date == date(2025, 11, 30)


def test_missing_transaction_is_noticed():
    text = "\n".join(line for line in TEXT.splitlines() if "GYM" not in line)
    [notice] = check_statement(asb.parse_text(text, "new.csv"))
    assert "opening balance is $100.00 in the file but $85.00" in notice.message


def test_bad_date_and_balance_report_their_line():
    with pytest.raises(StatementFormatError, match="'99/5/25' isn't a valid date") as error:
        asb.parse_text(TEXT.replace("11/5/25", "99/5/25"))
    assert error.value.line == 10
    with pytest.raises(StatementFormatError, match="'abc' isn't a valid amount") as error:
        asb.parse_text(TEXT.replace("Opening Balance,,,100.00", "Opening Balance,,,abc"))
    assert error.value.line == 8


def test_ledger_balance_is_used_without_a_closing_row():
    text = "\n".join(line for line in TEXT.splitlines() if "Closing Balance" not in line)
    s = asb.parse_text(text)
    assert (s.closing_balance, s.balance_date) == (Decimal("80.50"), date(2025, 12, 19))


def old_layout():
    # The same transactions in the other layout, which only has today's balance
    lines = [line.rsplit(",", 1)[0] if "2025110" in line else line for line in TEXT.splitlines()
             if "ing Balance" not in line]
    text = "\n".join(lines).replace(",Balance", "").replace("11/2/25", "2025/11/02").replace("11/5/25", "2025/11/05")
    return text.replace("11/29/25", "2025/11/29").replace('-50.00,"1,065.00"', "-50.00").replace('1030.00,"1', "1030.00")


@pytest.mark.parametrize("newest_last", [True, False])
def test_same_period_in_both_layouts_uses_the_right_balance(newest_last):
    files = [asb.parse_text(old_layout(), "old.csv"), asb.parse_text(TEXT, "new.csv")]
    [merged], _ = combine(files if newest_last else files[::-1])
    assert len(merged.transactions) == 3
    assert merged.closing_balance == 1065
    assert ledger.opening_balance(merged) == 100


def test_converts_to_a_workbook(tmp_path):
    path = tmp_path / "new.csv"
    path.write_text(TEXT, encoding="utf-8")
    assert parse_file(path).account.name == "Everyday1"
    result = convert_files([path], tmp_path)
    assert result.notices == []
    rows = [[c.value for c in row] for row in load_workbook(result.path).worksheets[1].iter_rows(min_row=2)]
    assert [r[4] for r in rows] == [100, 85, 1115, 1065, 1065]
