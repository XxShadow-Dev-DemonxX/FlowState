import sys
from datetime import date

import pytest
from conftest import ROOT, asb_csv

sys.path.insert(0, str(ROOT / "tools"))
from check_format import check  # noqa: E402


@pytest.fixture
def report(tmp_path, capsys):
    def run(text, encoding="utf-8"):
        path = tmp_path / "export.csv"
        path.write_bytes(text.encode(encoding))
        check(path)
        return capsys.readouterr().out
    return run


def test_shows_no_private_details(report):
    out = report(asb_csv([(date(2025, 7, 3), "\"-1,234.56\"", "SECRET PAYEE", "secret memo", "2025070301"),
                          (date(2025, 7, 4), "987.65", "OTHER NAME", "", "2025070401")],
                         "45,678.90", account="Account 7654321-99 (Nickname)"))
    assert "parser: OK" in out
    for private in ["SECRET", "secret", "OTHER", "1,234", "1234", "987", "45,678", "678", "7654321", "Nickname"]:
        assert private not in out, private


def test_balance_dates_are_reported_separately(report):
    # Real ASB exports date the available balance earlier than the To date
    text = asb_csv([], "1.00").replace("Avail Bal : 1.00 as of 20250731", "Avail Bal : 1.00 as of 20250729")
    out = report(text)
    assert "Avail Bal 'as of' date equals To date: False" in out
    assert "Ledger Balance 'as of' date equals To date: True" in out


def test_newest_first_and_same_day_groups(report):
    rows = [(date(2025, 7, d), "-1.00", "X", "", f"202507{d:02d}0{i}") for i, d in enumerate([9, 9, 5, 1])]
    out = report(asb_csv(rows, "1.00"))
    assert "date order: newest first" in out
    assert "days covered: 3, same-day groups: 1" in out


def test_file_without_a_table(report):
    out = report("Some other bank,export\n1,2\n")
    assert "table: no line starting with 'Date,' found" in out


def test_parser_failure_shows_where_not_what(report):
    out = report(asb_csv([(date(2025, 7, 3), "SECRETAMOUNT", "X", "", "1")], "1.00"))
    assert "parser: FAILED (StatementFormatError, line 9)" in out
    assert "SECRET" not in out


def test_not_utf8(report):
    out = report(asb_csv([(date(2025, 7, 3), "-1.00", "CAF\u00c9", "", "1")], "1.00"), encoding="cp1252")
    assert "encoding: NOT utf-8" in out


def test_layout_with_balances(report):
    from test_asb_balance_layout import TEXT
    out = report(TEXT)
    assert "date order: oldest first" in out
    assert "parser: OK" in out
    for private in ["GYM", "JANE", "1,115", "1,065", "0000002"]:
        assert private not in out, private
