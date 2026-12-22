import re
from pathlib import Path

from conftest import ROOT

from flowstate.convert import convert_files

NETWORK = re.compile(r"^\s*(import|from)\s+(socket|ssl|urllib|http|requests|httpx|ftplib|smtplib|webbrowser)\b", re.M)


def test_app_has_no_network_code():
    # Except the optional AI suggestions, which talk to Ollama on this computer, and the optional
    # lookup of shop names in OpenStreetMap
    allowed = {ROOT / "flowstate" / "ai.py", ROOT / "flowstate" / "lookup.py"}
    offenders = [p.name for p in (ROOT / "flowstate").rglob("*.py")
                 if NETWORK.search(p.read_text("utf-8")) and p not in allowed]
    assert offenders == []


def test_ai_only_talks_to_this_computer():
    code = (ROOT / "flowstate" / "ai.py").read_text("utf-8")
    assert re.findall(r"\w+://[^\s\"']*", code) == ["http://127.0.0.1:11434"]
    assert set(re.findall(r"^\s*(?:import|from)\s+([\w.]+)", code, re.M)) <= {
        "json", "urllib.error", "urllib.request", "collections", "dataclasses", "threading",
        "flowstate.categories", "flowstate.errors"}


def test_only_the_workbook_is_written(sample_paths, tmp_path):
    before = {p: p.stat().st_mtime for p in Path(sample_paths[0]).parent.iterdir()}
    result = convert_files(sample_paths, tmp_path)
    assert list(tmp_path.iterdir()) == [result.path]
    assert {p: p.stat().st_mtime for p in Path(sample_paths[0]).parent.iterdir()} == before


def test_lookup_only_talks_to_openstreetmap():
    code = (ROOT / "flowstate" / "lookup.py").read_text("utf-8")
    assert re.findall(r'^ADDRESS = "([^"]+)"', code, re.M) == ["https://nominatim.openstreetmap.org/search"]
    # The other addresses are the policy it follows, in a comment, and the app's page, in how it names itself
    assert set(re.findall(r"\w+://[\w./-]+\w", code)) == {
        "https://nominatim.openstreetmap.org/search", "https://operations.osmfoundation.org/policies/nominatim",
        "https://github.com/XxShadow-Dev-DemonxX/FlowState"}
    assert set(re.findall(r"^\s*(?:import|from)\s+([\w.]+)", code, re.M)) <= {
        "json", "re", "time", "urllib.error", "urllib.parse", "urllib.request", "pathlib", "threading",
        "flowstate", "flowstate.ai", "flowstate.errors"}
