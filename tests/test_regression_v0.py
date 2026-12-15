"""The workbook built from the samples must match the one the original (pre-restructure)
code produced, cell for cell, including styling. The reference was captured from the
original modules before they were replaced."""

from conftest import GOLDEN
from workbook_snapshot import load_golden, snapshot

from statement_generator.convert import convert_files


def test_samples_match_original_output(sample_paths, tmp_path):
    expected = load_golden(GOLDEN / "samples_v0.json")

    output = convert_files(sample_paths, tmp_path)

    assert output.name == expected.pop("filename")
    actual = snapshot(output)
    assert [s["title"] for s in actual["sheets"]] == [s["title"] for s in expected["sheets"]]
    for got, want in zip(actual["sheets"], expected["sheets"]):
        assert got["column_widths"] == want["column_widths"], got["title"]
        assert len(got["rows"]) == len(want["rows"]), got["title"]
        for row_number, (got_row, want_row) in enumerate(zip(got["rows"], want["rows"]), start=1):
            assert got_row == want_row, f"{got['title']} row {row_number}"
