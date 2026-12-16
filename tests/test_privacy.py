import re
from pathlib import Path

from conftest import ROOT

from statement_generator.convert import convert_files

NETWORK = re.compile(r"^\s*(import|from)\s+(socket|ssl|urllib|http|requests|httpx|ftplib|smtplib|webbrowser)\b", re.M)


def test_app_has_no_network_code():
    offenders = [p.name for p in (ROOT / "statement_generator").rglob("*.py") if NETWORK.search(p.read_text("utf-8"))]
    assert offenders == []


def test_only_the_workbook_is_written(sample_paths, tmp_path):
    before = {p: p.stat().st_mtime for p in Path(sample_paths[0]).parent.iterdir()}
    result = convert_files(sample_paths, tmp_path)
    assert list(tmp_path.iterdir()) == [result.path]
    assert {p: p.stat().st_mtime for p in Path(sample_paths[0]).parent.iterdir()} == before
