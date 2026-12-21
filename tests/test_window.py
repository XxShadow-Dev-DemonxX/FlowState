# The parts of the window that don't need one open

import base64
import re

import pytest
from conftest import ROOT
from test_session import EVERYDAY

from flowstate import __version__
from flowstate.answers import Answers
from flowstate.categories import INCOME, SPENDING, UNCATEGORISED
from flowstate.gui.app import SCRIPTS, WEB, Api, page, window_size
from flowstate.gui.session import Session


class FakeWindow:
    def __init__(self, chosen):
        self.chosen = chosen

    def create_file_dialog(self, *args, **kw):
        self.asked = kw
        return self.chosen


@pytest.fixture
def api():
    api = Api(Session(Answers()))
    name, data = EVERYDAY
    assert api.add_files([{"name": name, "data": base64.b64encode(data).decode()}])["loaded"]
    return api


def test_page_only_runs_its_own_scripts_and_loads_nothing():
    html = page()
    nonce = re.search(r"script-src 'nonce-([^']+)'", html).group(1)
    assert "default-src 'none'" in html
    assert html.count("<script") == html.count(f'<script nonce="{nonce}">') == len(SCRIPTS)
    assert "{{" not in html
    assert page() != html  # a new nonce each time
    assert not re.search(r"""(src|href)=["']?http""", html)


def test_page_never_builds_html_from_text():
    ours = "".join((WEB / name).read_text("utf-8") for name in ("page.js", "diagrams.js"))
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", ours)


def test_readme_is_for_this_version():
    readme = (ROOT / "README.md").read_text("utf-8")
    assert f"(version {__version__})" in readme
    assert f"**Version {__version__.removesuffix('.0')}" in readme


def test_window_fits_a_big_screen(monkeypatch):
    user32 = type("User32", (), {"GetDpiForSystem": lambda self: 96, "GetSystemMetrics": lambda self, i: (2560, 1440)[i]})()
    monkeypatch.setattr("flowstate.gui.app.ctypes.windll", type("Dll", (), {"user32": user32}))
    assert window_size() == (1440, 940)


def test_window_fits_the_screen(monkeypatch):
    class Screen:  # 1920 x 1080 at 150%
        def GetDpiForSystem(self):
            return 144

        def GetSystemMetrics(self, i):
            return (1920, 1080)[i]

    monkeypatch.setattr("flowstate.gui.app.ctypes.windll", type("Dll", (), {"user32": Screen()}))
    assert window_size() == (1240, 640)


def test_every_category_has_a_colour():
    script = (WEB / "diagrams.js").read_text("utf-8")
    assert [c for c in {*INCOME, *SPENDING, UNCATEGORISED} if f"'{c}': '#" not in script] == []


def test_errors_are_returned_not_raised(api):
    assert api.add_files([{"name": "notes.txt", "data": base64.b64encode(b"hello").decode()}])["error"].startswith("notes.txt: ")
    assert api.move(999, "Gifts", True) == {"error": "Something went wrong (IndexError)."}


def test_category_mistakes_are_explained(api):
    assert api.add_category("out", "Health") == {"error": "\"Health\" is already used. Pick another name."}
    assert api.add_category("in", "Stocks")["loaded"]
    assert api.rename_category("in", "added-1", "Shares")["loaded"]
    assert "added-1" not in [c["id"] for c in api.delete_category("in", "added-1")["categories"]["in"]]


def test_saved_answers_problem_is_shown_at_the_start():
    assert Api(Session(Answers()), "Couldn't read them.").start() == {"error": "Couldn't read them."}
    assert Api(Session(Answers())).start() == {"loaded": False}


def test_saving(api, tmp_path):
    api._window = FakeWindow([str(tmp_path / "mine.xlsx")])
    assert api.save_excel() == {"saved": "mine.xlsx"}
    api._window = FakeWindow(str(tmp_path / "mine.png"))
    assert api.save_image(base64.b64encode(b"picture").decode()) == {"saved": "mine.png"}
    assert api._window.asked["save_filename"] == "01 Jul 2025 to 31 Jul 2025 Flowstate.png"
    assert (tmp_path / "mine.png").read_bytes() == b"picture"


def test_unexpected_save_problem(api, tmp_path):
    api._window = FakeWindow([str(tmp_path / "mine.png")])
    assert api.save_image("not base64!") == {"error": "Couldn't save \"mine.png\" (Error)."}


def test_cancelling_or_failing_to_save(api, tmp_path):
    api._window = FakeWindow(None)
    assert api.save_excel() == {}
    api._window = FakeWindow([str(tmp_path / "missing" / "mine.png")])
    assert api.save_image("")["error"].startswith("Couldn't save \"mine.png\"")
    api._window = FakeWindow([str(tmp_path / "missing" / "mine.xlsx")])
    assert "Couldn't save" in api.save_excel()["error"]
