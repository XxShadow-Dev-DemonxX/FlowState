from datetime import date

import pytest
from conftest import asb_csv
from openpyxl import load_workbook

from flowstate.convert import convert_files, default_filename
from flowstate.errors import OutputExistsError, StatementError, StatementFormatError
from flowstate.excel import workbook


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8", newline="")
    return path


@pytest.fixture
def out(tmp_path):
    d = tmp_path / "out"
    d.mkdir()
    return d


def july(tmp_path):
    return write(tmp_path, "july.csv", asb_csv(
        [(date(2025, 7, 1), "-10.00", "A", "", "1"), (date(2025, 7, 9), "5.00", "B", "x", "2")], "95.00"))


def august(tmp_path):
    return write(tmp_path, "august.csv", asb_csv(
        [(date(2025, 8, 3), "-20.00", "C", "", "3")], "75.00",
        start=date(2025, 8, 1), end=date(2025, 8, 31)))


def test_filename_covers_all_periods(tmp_path, out):
    result = convert_files([august(tmp_path), july(tmp_path)], out)
    assert result.path.name == "01 Jul 2025 to 31 Aug 2025 Financial Statement.xlsx"
    assert result.notices == []


def test_months_merge_into_one_sheet(tmp_path, out):
    result = convert_files([august(tmp_path), july(tmp_path)], out)
    ws = load_workbook(result.path).worksheets[1]
    values = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    assert [r[1] for r in values] == ["Opening Balance", "A", "B\nx", "C", "Closing Balance"]
    assert [r[4] for r in values] == [100, 90, 95, 75, 75]


def test_single_day_notice_keeps_file_order_and_balances(tmp_path, out):
    day = date(2025, 7, 9)
    path = write(tmp_path, "day.csv", asb_csv(
        [(day, "-30.00", "A", "", "2"), (day, "10.00", "B", "", "1")], "80.00"))
    result = convert_files([path], out)
    [notice] = result.notices
    assert notice.source == "day.csv"
    assert notice.message == ("all transactions have the same date, so we kept them in file order. "
                              "If the newest transaction comes first, running balances between transactions "
                              "may be misleading. Totals and the closing balance are unaffected.")
    ws = load_workbook(result.path).worksheets[1]
    assert [(row[1], row[4]) for row in ws.iter_rows(min_row=2, values_only=True)] == [
        ("Opening Balance", 100), ("A", 70), ("B", 80), ("Closing Balance", 80)]


def test_samples_convert_without_notices(sample_paths, out):
    result = convert_files(sample_paths, out)
    assert result.notices == []
    assert len(load_workbook(result.path).sheetnames) == 4 + 2  # plus Summary and Daily Balances


def test_existing_file_is_not_overwritten_without_asking(tmp_path, out):
    files = [july(tmp_path)]
    first = convert_files(files, out)
    first.path.write_bytes(b"keep me")
    with pytest.raises(OutputExistsError) as error:
        convert_files(files, out)
    assert error.value.path == first.path
    assert first.path.read_bytes() == b"keep me"
    convert_files(files, out, overwrite=True)
    assert first.path.read_bytes() != b"keep me"


def test_file_open_in_excel_gives_friendly_message(tmp_path, out, monkeypatch):
    def locked(*_):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(workbook.os, "replace", locked)
    with pytest.raises(StatementError, match="If it's open in Excel, close it and try again"):
        convert_files([july(tmp_path)], out)
    assert list(out.iterdir()) == []


def test_missing_output_folder(tmp_path):
    with pytest.raises(StatementError, match="Couldn't save"):
        convert_files([july(tmp_path)], tmp_path / "nope")


def test_bad_file_stops_everything_before_writing(tmp_path, out):
    bad = write(tmp_path, "bad.csv", asb_csv([(date(2025, 7, 1), "oops", "A", "", "1")], "1.00"))
    with pytest.raises(StatementFormatError, match="bad.csv, line 9: 'oops' isn't a valid amount"):
        convert_files([july(tmp_path), bad], out)
    assert list(out.iterdir()) == []


def test_missing_input_file(tmp_path, out):
    with pytest.raises(StatementFormatError, match="gone.csv: couldn't open the file"):
        convert_files([tmp_path / "gone.csv"], out)


def test_no_files(out):
    with pytest.raises(StatementError, match="No files were selected"):
        convert_files([], out)


def test_notices_are_passed_on(tmp_path, out):
    late = write(tmp_path, "late.csv", asb_csv([(date(2025, 7, 1), "-1.00", "A", "", "1")], "5.00",
                                               balance_date=date(2025, 9, 1)))
    result = convert_files([late], out)
    assert [n.source for n in result.notices] == ["late.csv"]


def test_default_filename_months_ignore_locale():
    from conftest import statement
    s = statement([], closing=0, start=date(2025, 5, 3), end=date(2025, 6, 9))
    assert default_filename([s]) == "03 May 2025 to 09 Jun 2025 Financial Statement.xlsx"
