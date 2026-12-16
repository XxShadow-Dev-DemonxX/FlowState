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
    ws = written(tmp_path, statement([tx(1, -12.5, "CARPARK", "EFTPOS")], closing=87.5)).worksheets[1]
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
    ws = written(tmp_path, s).worksheets[1]
    last = [c.value for c in ws[ws.max_row]]
    assert last == [datetime(2025, 7, 31), "Closing Balance", 15, 40, 125]
    assert ws.cell(ws.max_row, 2).font.b


def test_negative_balance_stays_negative(tmp_path):
    ws = written(tmp_path, statement([tx(1, -50)], closing=-20)).worksheets[1]
    assert ws["E2"].value == 30
    assert ws["E3"].value == -20


def test_empty_statement_still_has_opening_and_closing(tmp_path):
    ws = written(tmp_path, statement([], closing=42)).worksheets[1]
    assert [c.value for c in ws[2]][1:] == ["Opening Balance", None, None, 42]
    assert [c.value for c in ws[3]][1:] == ["Closing Balance", 0, 0, 42]


@pytest.mark.parametrize("payee", [
    '=HYPERLINK("http://example.com","Click me")',
    "=1+1",
    "=cmd|' /C calc'!A0",
])
def test_formulas_in_bank_text_are_kept_as_text(tmp_path, payee):
    ws = written(tmp_path, statement([tx(1, -1, payee)], closing=0)).worksheets[1]
    assert ws["B3"].value == payee
    assert ws["B3"].data_type == "s"


def test_unicode_text(tmp_path):
    ws = written(tmp_path, statement([tx(1, -1, "KĀPITI CAFÉ", "Māori 🙂")], closing=0)).worksheets[1]
    assert ws["B3"].value == "KĀPITI CAFÉ\nMāori 🙂"


def test_large_amounts_are_exact(tmp_path):
    ws = written(tmp_path, statement([tx(1, 1234567.89)], closing=9999999.99)).worksheets[1]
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
    assert wb.sheetnames == ["Summary", ACCOUNT.label, "0000009-00 (Bills)", "Daily Balances"]


def test_no_temp_file_left_behind(tmp_path):
    written(tmp_path, statement([], closing=1))
    assert [p.name for p in tmp_path.iterdir()] == ["out.xlsx"]


def summary_rows(wb):
    return [[c.value for c in row] for row in wb["Summary"].iter_rows()]


def test_summary_totals_for_one_account(tmp_path):
    wb = written(tmp_path, statement([tx(1, -12.5), tx(2, 150)], closing=237.5))
    rows = summary_rows(wb)
    assert rows[0][0] == "Summary"
    assert rows[1][0] == "01 Jul 2025 to 31 Jul 2025"
    assert rows[3] == ["Account", "Opening Balance", "Money In", "Money Out", "Net", "Closing Balance"]
    assert rows[4] == [ACCOUNT.label, 100, 150, 12.5, 137.5, 237.5]
    assert wb["Summary"]["C5"].number_format == "$#,##0.00"
    # no "All accounts" row or transfer note for a single account
    assert not any(r[0] == "All accounts" or (r[0] or "").startswith("Money moved") for r in rows)


def test_summary_totals_for_several_accounts(tmp_path):
    a = statement([tx(1, -10), tx(2, 40)], closing=100)
    b = statement([tx(5, -5)], closing=50, account=Account("ASB", "12", "1234", "0000009-00", "Bills"))
    ws = written(tmp_path, a, b)["Summary"]
    assert [c.value for c in ws[7]] == ["All accounts", 125, 40, 15, 25, 150]
    assert ws["A7"].font.b
    assert ws["A8"].value.startswith("Money moved between your own accounts")


def test_period_table_feeds_the_bar_chart(tmp_path):
    wb = written(tmp_path, statement([tx(1, 100), tx(1, -30), tx(20, -5)], closing=0))
    ws = wb["Summary"]
    rows = summary_rows(wb)
    header = next(i for i, r in enumerate(rows, start=1) if r[0] == "Week Starting")
    assert rows[header - 1][:4] == ["Week Starting", "Money In", "Money Out", "Net"]
    assert rows[header][:4] == ["30 Jun", 100, 30, 70]
    assert rows[header + 2][:4] == ["14 Jul", 0, 5, -5]

    bar, line = ws._charts
    assert type(bar).__name__ == "BarChart" and type(line).__name__ == "LineChart"
    assert bar.series[0].val.numRef.f == f"'Summary'!$B${header + 1}:$B${header + 5}"
    assert bar.series[1].val.numRef.f == f"'Summary'!$C${header + 1}:$C${header + 5}"
    assert bar.series[0].cat.strRef.f == f"'Summary'!$A${header + 1}:$A${header + 5}"
    for chart in (bar, line):
        assert chart.varyColors is False
        assert chart.x_axis.delete is False and chart.y_axis.delete is False


def test_daily_balances_sheet_feeds_the_line_chart(tmp_path):
    wb = written(tmp_path, statement([tx(2, -10), tx(2, 50)], closing=140))
    ws = wb["Daily Balances"]
    assert [c.value for c in ws[1]] == ["Date", ACCOUNT.label]
    assert [c.value for c in ws[2]] == [datetime(2025, 7, 1), 100]
    assert [c.value for c in ws[3]] == [datetime(2025, 7, 2), 140]
    assert ws.max_row == 32
    assert ws["B2"].number_format == "$#,##0.00"
    line = wb["Summary"]._charts[1]
    assert line.series[0].val.numRef.f == "'Daily Balances'!$B$2:$B$32"
    assert line.series[0].tx.strRef.f == "'Daily Balances'!B1"
    assert line.series[0].cat.numRef.f == "'Daily Balances'!$A$2:$A$32"


def test_account_names_on_summary_are_text(tmp_path):
    evil = Account("ASB", "12", "1234", "0000009-00", "=1+1")
    wb = written(tmp_path, statement([], closing=1, account=evil))
    assert wb["Summary"]["A5"].value == "0000009-00 (=1+1)"
    assert wb["Summary"]["A5"].data_type == "s"
    assert wb["Daily Balances"]["B1"].data_type == "s"


def test_account_named_summary_gets_its_own_sheet(tmp_path):
    clash = Account("ASB", "12", "1234", "Summary", "")
    wb = written(tmp_path, statement([], closing=1, account=clash))
    assert wb.sheetnames == ["Summary", "Summary (2)", "Daily Balances"]


def test_charts_have_data_when_to_date_is_before_from_date(tmp_path):
    wb = written(tmp_path, statement([], closing=5, start=date(2025, 7, 31), end=date(2025, 7, 1)))
    bar, line = wb["Summary"]._charts
    assert line.series[0].val.numRef.f == "'Daily Balances'!$B$2:$B$32"
    first, last = bar.series[0].cat.strRef.f.split("!")[1].split(":")
    assert int(first.split("$")[-1]) <= int(last.split("$")[-1])
