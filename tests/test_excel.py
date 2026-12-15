from datetime import date, datetime

import pytest
from conftest import ACCOUNT, statement, tx
from openpyxl import load_workbook

from statement_generator.excel import write_workbook
from statement_generator.excel.statement_sheet import statement_rows
from statement_generator.excel.workbook import sheet_title
from statement_generator.model import Account


def written(tmp_path, *statements):
    path = write_workbook(list(statements), tmp_path / "out.xlsx")
    return load_workbook(path)


def test_rows_have_real_numbers_and_dates():
    s = statement([tx(1, -12.5, "CARPARK", "EFTPOS"), tx(2, 150, "PAY")], closing=237.5)
    rows = statement_rows(s)
    assert rows[0] == [date(2025, 7, 1), "Opening Balance", None, None, 100]
    assert rows[1] == [date(2025, 7, 1), "CARPARK\nEFTPOS", 12.5, None, 87.5]
    assert rows[2] == [date(2025, 7, 2), "PAY", None, 150, 237.5]
    assert rows[3] == [date(2025, 7, 31), "Closing Balance", 12.5, 150, 237.5]


def test_cells_are_typed_and_formatted(tmp_path):
    ws = written(tmp_path, statement([tx(1, -12.5, "CARPARK", "EFTPOS")], closing=87.5)).active
    assert ws["A3"].value == datetime(2025, 7, 1)
    assert ws["A3"].number_format == "dd mmm yyyy"
    assert ws["C3"].value == 12.5
    assert ws["C3"].data_type == "n"
    assert ws["C3"].number_format == "$#,##0.00"
    assert ws["E2"].value == 100
    assert ws["B3"].alignment.wrap_text
    assert ws.freeze_panes == "A2"


def test_closing_row_is_bold_with_totals(tmp_path):
    s = statement([tx(1, -10), tx(2, -5), tx(3, 40)], closing=125)
    ws = written(tmp_path, s).active
    last = [c.value for c in ws[ws.max_row]]
    assert last == [datetime(2025, 7, 31), "Closing Balance", 15, 40, 125]
    assert ws.cell(ws.max_row, 2).font.b


def test_negative_balance_stays_negative(tmp_path):
    ws = written(tmp_path, statement([tx(1, -50)], closing=-20)).active
    assert ws["E2"].value == 30
    assert ws["E3"].value == -20


def test_empty_statement_still_has_opening_and_closing(tmp_path):
    ws = written(tmp_path, statement([], closing=42)).active
    assert [c.value for c in ws[2]][1:] == ["Opening Balance", None, None, 42]
    assert [c.value for c in ws[3]][1:] == ["Closing Balance", 0, 0, 42]


@pytest.mark.parametrize("payee", [
    '=HYPERLINK("http://example.com","Click me")',
    "=1+1",
    "=cmd|' /C calc'!A0",
])
def test_formulas_in_bank_text_are_kept_as_text(tmp_path, payee):
    ws = written(tmp_path, statement([tx(1, -1, payee)], closing=0)).active
    assert ws["B3"].value == payee
    assert ws["B3"].data_type == "s"


def test_unicode_text(tmp_path):
    ws = written(tmp_path, statement([tx(1, -1, "KĀPITI CAFÉ", "Māori 🙂")], closing=0)).active
    assert ws["B3"].value == "KĀPITI CAFÉ\nMāori 🙂"


def test_large_amounts_are_exact(tmp_path):
    ws = written(tmp_path, statement([tx(1, 1234567.89)], closing=9999999.99)).active
    assert ws["D3"].value == 1234567.89
    assert ws["E2"].value == 8765432.1


@pytest.mark.parametrize("label, expected", [
    ("0000001-50 (Everyday1)", "0000001-50 (Everyday1)"),
    ("12/34 [Joint]: a*b?", "12-34 -Joint-- a-b-"),
    ("x" * 40, "x" * 31),
    ("'quoted'", "quoted"),
    ("", "Account"),
])
def test_sheet_titles_are_valid(label, expected):
    assert sheet_title(label, set()) == expected


def test_sheet_titles_are_unique_ignoring_case():
    used = set()
    assert sheet_title("Savings", used) == "Savings"
    assert sheet_title("SAVINGS", used) == "SAVINGS (2)"
    assert sheet_title("savings", used) == "savings (3)"
    long = "y" * 40
    assert sheet_title(long, used) == "y" * 31
    assert sheet_title(long, used) == "y" * 27 + " (2)"


def test_one_sheet_per_account_in_order(tmp_path):
    a = statement([], closing=1)
    b = statement([], closing=2, account=Account("ASB", "12", "1234", "0000009-00", "Bills"))
    wb = written(tmp_path, a, b)
    assert wb.sheetnames == [ACCOUNT.label, "0000009-00 (Bills)"]


def test_no_temp_file_left_behind(tmp_path):
    written(tmp_path, statement([], closing=1))
    assert [p.name for p in tmp_path.iterdir()] == ["out.xlsx"]
