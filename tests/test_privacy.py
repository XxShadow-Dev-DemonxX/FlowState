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


def test_format_checker_shows_no_private_details(tmp_path, capsys):
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from check_format import check

    from conftest import asb_csv
    from datetime import date
    path = tmp_path / "real.csv"
    path.write_text(asb_csv([(date(2025, 7, 3), "\"-1,234.56\"", "SECRET PAYEE", "secret memo", "2025070301"),
                             (date(2025, 7, 4), "987.65", "OTHER NAME", "", "2025070401")],
                            "45,678.90", account="Account 7654321-99 (Nickname)"), encoding="utf-8")
    check(path)
    out = capsys.readouterr().out
    assert "parser: OK" in out
    for private in ["SECRET", "secret", "OTHER", "1,234", "1234", "987", "45,678", "678", "7654321", "Nickname"]:
        assert private not in out, private
