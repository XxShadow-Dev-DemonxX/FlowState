# Output for the samples should stay exactly as reviewed, styling included.
# If a change to the output is intended, regenerate it and check the diff:
#   set UPDATE_GOLDEN=1 && python -m pytest tests/test_golden.py

import os

from conftest import GOLDEN
from workbook_snapshot import load_golden, save_golden, snapshot

from statement_generator.convert import convert_files

GOLDEN_FILE = GOLDEN / "samples.json"


def test_samples_match_reviewed_output(sample_paths, tmp_path):
    output = convert_files(sample_paths, tmp_path).path
    actual = snapshot(output)

    if os.environ.get("UPDATE_GOLDEN"):
        save_golden({**actual, "filename": output.name}, GOLDEN_FILE)

    expected = load_golden(GOLDEN_FILE)
    assert output.name == expected.pop("filename")
    assert [s["title"] for s in actual["sheets"]] == [s["title"] for s in expected["sheets"]]
    for got, want in zip(actual["sheets"], expected["sheets"]):
        assert got["column_widths"] == want["column_widths"], got["title"]
        assert len(got["rows"]) == len(want["rows"]), got["title"]
        for row_number, (got_row, want_row) in enumerate(zip(got["rows"], want["rows"]), start=1):
            assert got_row == want_row, f"{got['title']} row {row_number}"
