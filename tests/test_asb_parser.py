from datetime import date, datetime
from decimal import Decimal

import pytest

from statement_generator.errors import StatementFormatError
from statement_generator.parsers import asb, parse_file

HEADER = """Created date / time : 31 July 2025 / 14:05:51
Bank 12; Branch 1234; Account 0000001-50 (Everyday1)
From date 20250701
To date 20250731
Avail Bal : 245.67 as of 20250731
Ledger Balance : 245.67 as of 20250731
Date,Unique Id,Tran Type,Cheque Number,Payee,Memo,Amount
"""


def parse(body: str, header: str = HEADER):
    return asb.parse_text(header + body, "test.csv")


def test_sample_file_metadata(sample_paths):
    statement = parse_file(sample_paths[0])
    assert statement.account.bank == "ASB"
    assert statement.account.full_number == "12-1234-0000001-50"
    assert statement.account.name == "Everyday1"
    assert statement.account.label == "0000001-50 (Everyday1)"
    assert statement.start == date(2025, 7, 1)
    assert statement.end == date(2025, 7, 31)
    assert statement.closing_balance == Decimal("245.67")
    assert statement.available_balance == Decimal("245.67")
    assert statement.created == datetime(2025, 7, 31, 14, 5, 51)
    assert statement.source_name == "asb_everyday_1.csv"


def test_sample_file_transactions(sample_paths):
    statement = parse_file(sample_paths[0])
    assert len(statement.transactions) == 12
    first = statement.transactions[0]
    assert first.date == date(2025, 7, 1)
    assert first.amount == Decimal("-12.00")
    assert first.payee == "CITY CARPARK WELLINGTON"
    assert first.memo == "EFTPOS"
    assert first.type == "EFTPOS"
    assert first.bank_id == "2025070101"
    assert first.source_line == 9


def test_all_samples_parse(sample_paths):
    for path in sample_paths:
        assert parse_file(path).transactions


def test_blank_memo_gives_payee_only_description():
    statement = parse('\n2025/07/02,1,D/C,,"D/C FROM PAYMATE JOHNSON","",150.00\n')
    assert statement.transactions[0].description == "D/C FROM PAYMATE JOHNSON"


def test_memo_goes_on_second_line():
    statement = parse('2025/07/05,1,EFTPOS,,"PIZZAHUT","Dinner",-24.50\n')
    assert statement.transactions[0].description == "PIZZAHUT\nDinner"


def test_quotes_and_commas_inside_fields():
    statement = parse('2025/07/05,1,EFTPOS,,"SMITH, JONES & CO","Ref ""A1""",-5.00\n')
    t = statement.transactions[0]
    assert t.payee == "SMITH, JONES & CO"
    assert t.memo == 'Ref "A1"'


def test_account_without_nickname():
    header = HEADER.replace(" (Everyday1)", "")
    statement = parse("", header)
    assert statement.account.name == ""
    assert statement.account.label == "0000001-50"


def test_no_transactions():
    assert parse("").transactions == ()


def test_byte_order_mark_is_ignored(tmp_path):
    path = tmp_path / "bom.csv"
    path.write_bytes(("﻿" + HEADER + '2025/07/05,1,EFTPOS,,"X","",-1.00\n').encode("utf-8"))
    statement = parse_file(path)
    assert statement.created == datetime(2025, 7, 31, 14, 5, 51)
    assert len(statement.transactions) == 1


def test_not_an_asb_file(tmp_path):
    path = tmp_path / "other.csv"
    path.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    with pytest.raises(StatementFormatError, match="isn't a bank export format we recognise"):
        parse_file(path)


def test_binary_file(tmp_path):
    path = tmp_path / "picture.csv"
    path.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x80\x81")
    with pytest.raises(StatementFormatError, match="isn't a text/CSV file"):
        parse_file(path)


@pytest.mark.parametrize("missing", ["Ledger Balance", "From date", "To date"])
def test_missing_metadata_line(missing):
    header = "\n".join(line for line in HEADER.splitlines() if not line.startswith(missing)) + "\n"
    with pytest.raises(StatementFormatError, match="missing"):
        parse("", header)


@pytest.mark.parametrize("row, problem", [
    ('2025/13/05,1,EFTPOS,,"X","",-1.00', "isn't a valid date"),
    ('2025/07/05,1,EFTPOS,,"X","",abc', "isn't a valid amount"),
    ('2025/07/05,1,EFTPOS,,"X","",NaN', "isn't a valid amount"),
    ('2025/07/05,1,EFTPOS,"X","",-1.00', "expected 7 columns"),
])
def test_bad_rows_report_line_number(row, problem):
    with pytest.raises(StatementFormatError, match=problem) as error:
        parse("\n" + row + "\n")
    assert error.value.line == 9
    assert "test.csv, line 9" in str(error.value)


def test_balance_as_of_date(sample_paths):
    assert parse_file(sample_paths[0]).balance_date == date(2025, 7, 31)


def test_balance_without_as_of_date():
    header = HEADER.replace(" as of 20250731", "")
    statement = parse("", header)
    assert statement.closing_balance == Decimal("245.67")
    assert statement.balance_date is None


def test_thousands_separators_and_negative_balance():
    header = HEADER.replace("Ledger Balance : 245.67", "Ledger Balance : -1,234.50")
    statement = parse('2025/07/05,1,EFTPOS,,"X","","-1,000.00"\n', header)
    assert statement.closing_balance == Decimal("-1234.50")
    assert statement.transactions[0].amount == Decimal("-1000.00")


def test_windows_line_endings(tmp_path):
    path = tmp_path / "crlf.csv"
    path.write_bytes((HEADER + '\n2025/07/05,1,EFTPOS,,"X","",-1.00\n').replace("\n", "\r\n").encode("utf-8"))
    statement = parse_file(path)
    assert statement.transactions[0].payee == "X"
    assert statement.balance_date == date(2025, 7, 31)


def test_unicode_payee():
    statement = parse('2025/07/05,1,EFTPOS,,"KĀPITI CAFÉ","Tēnā koe",-1.00\n')
    assert statement.transactions[0].description == "KĀPITI CAFÉ\nTēnā koe"


def test_newline_inside_quoted_memo():
    statement = parse('2025/07/05,1,EFTPOS,,"X","line one\nline two",-1.00\n2025/07/06,2,EFTPOS,,"Y","",-2.00\n')
    assert [t.memo for t in statement.transactions] == ["line one\nline two", ""]


def test_whitespace_around_values():
    statement = parse('2025/07/05, 1 ,EFTPOS,," X "," memo ", -1.00 \n')
    t = statement.transactions[0]
    assert (t.bank_id, t.payee, t.memo, t.amount) == ("1", "X", "memo", Decimal("-1.00"))


def test_zero_amount():
    assert parse('2025/07/05,1,EFTPOS,,"X","",0.00\n').transactions[0].amount == 0


def test_unexpected_columns():
    header = HEADER.replace("Payee,Memo,Amount", "Payee,Memo,Amount,Extra")
    with pytest.raises(StatementFormatError, match="unexpected columns"):
        parse("", header)


def test_account_line_unreadable():
    header = HEADER.replace("Bank 12; Branch 1234; Account 0000001-50 (Everyday1)", "Bank something else")
    with pytest.raises(StatementFormatError, match="couldn't read the account details"):
        parse("", header)


def test_savings_account_nickname_with_spaces():
    header = HEADER.replace("(Everyday1)", "(Savings Plus)")
    assert parse("", header).account.label == "0000001-50 (Savings Plus)"


def test_created_with_unknown_month_is_ignored():
    header = HEADER.replace("31 July 2025", "31 Juli 2025")
    assert parse("", header).created is None


def test_created_with_impossible_date_is_ignored():
    header = HEADER.replace("31 July 2025", "31 February 2025")
    assert parse("", header).created is None


def test_no_transaction_table():
    with pytest.raises(StatementFormatError, match="no transaction table header"):
        parse("", HEADER.replace("Date,Unique Id,Tran Type,Cheque Number,Payee,Memo,Amount\n", ""))


def test_invalid_period_date_reports_line():
    with pytest.raises(StatementFormatError, match="'20251340' isn't a valid date") as error:
        parse("", HEADER.replace("From date 20250701", "From date 20251340"))
    assert error.value.line == 3


def test_unreadable_balance():
    with pytest.raises(StatementFormatError, match="couldn't read the balance") as error:
        parse("", HEADER.replace("Ledger Balance : 245.67", "Ledger Balance : n/a"))
    assert error.value.line == 6
