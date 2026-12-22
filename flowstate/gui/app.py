# The window: a local web page (web/) shown with pywebview, with a Session behind it

import base64
import ctypes
import os
import secrets
from pathlib import Path
from threading import Lock

import webview

from flowstate import __version__
from flowstate.answers import Answers, default_path
from flowstate.errors import StatementError
from flowstate.gui.session import Session
from flowstate.settings import Settings, settings_path

WEB = Path(__file__).parent / "web"
SCRIPTS = ["d3/d3-array.min.js", "d3/d3-path.min.js", "d3/d3-shape.min.js", "d3/d3-sankey.min.js",
           "diagrams.js", "page.js"]


class Api:
    # Methods the page can call. Names starting with _ are hidden from it
    def __init__(self, session: Session, problem: str = ""):
        self._session = session
        self._problem = problem
        self._lock = Lock()  # calls come in on different threads
        self._window = None

    def _do(self, action, *args) -> dict:
        with self._lock:
            try:
                action(*args)
                return self._session.view()
            except StatementError as e:
                return {"error": str(e)}
            except Exception as e:
                # No details, as they could include something from the user's files
                return {"error": f"Something went wrong ({type(e).__name__})."}

    def start(self) -> dict:
        return {"error": self._problem} if self._problem else self._session.view()

    def add_files(self, files: list[dict]) -> dict:
        return self._do(lambda: self._session.add_files([(f["name"], base64.b64decode(f["data"])) for f in files]))

    def start_again(self) -> dict:
        return self._do(self._session.start_again)

    def move(self, index: int, category: str, whole_payee: bool) -> dict:
        return self._do(self._session.move, index, category, whole_payee)

    def keep_guess(self, index: int) -> dict:
        return self._do(self._session.keep_guess, index)

    def add_category(self, way: str, name: str) -> dict:
        return self._do(self._session.add_category, way, name)

    def rename_category(self, way: str, category: str, name: str) -> dict:
        return self._do(self._session.rename_category, way, category, name)

    def delete_category(self, way: str, category: str) -> dict:
        return self._do(self._session.delete_category, way, category)

    def undo(self) -> dict:
        return self._do(self._session.undo_last)

    def ai_setup(self) -> dict:
        with self._lock:
            try:
                return self._session.ai_setup()
            except StatementError as e:
                return {"error": str(e)}

    def set_ai(self, on: bool, model: str) -> dict:
        return self._do(self._session.set_ai, on, model)

    def set_lookup(self, on: bool) -> dict:
        return self._do(self._session.set_lookup, on)

    def forget_lookups(self) -> dict:
        return self._do(self._session.forget_lookups)

    def suggest(self) -> dict:
        return self._do(self._session.suggest)

    def stop_suggesting(self) -> dict:
        return self._do(self._session.stop_suggesting)

    def ai_progress(self) -> dict:
        # Called every second or so while the AI works. When it's done, the new view comes with a message
        with self._lock:
            try:
                progress = self._session.ai_progress()
                if "message" not in progress:
                    return progress
                return {**self._session.view(), "ai_message": progress["message"], "looked_up": progress["looked_up"]}
            except StatementError as e:
                return {"error": str(e)}

    def forget_answers(self) -> dict:
        return self._do(self._session.forget_answers)

    def save_excel(self) -> dict:
        return self._save(self._session.filename(), "Excel workbook (*.xlsx)", self._session.save_excel)

    def save_image(self, png: str) -> dict:
        name = self._session.filename().replace("Financial Statement.xlsx", "Flowstate.png")
        return self._save(name, "PNG image (*.png)", lambda path: Path(path).write_bytes(base64.b64decode(png)))

    def _save(self, name: str, kind: str, write) -> dict:
        # The dialog asks before replacing a file
        chosen = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=name, file_types=(kind,))
        if not chosen:
            return {}
        path = chosen if isinstance(chosen, str) else chosen[0]
        try:
            write(path)
        except StatementError as e:
            return {"error": str(e)}
        except OSError as e:
            return {"error": f"Couldn't save \"{Path(path).name}\": {e.strerror or e}"}
        except Exception as e:
            return {"error": f"Couldn't save \"{Path(path).name}\" ({type(e).__name__})."}
        return {"saved": Path(path).name}


def page() -> str:
    # One page with everything inside it, so there's no local web server. The policy stops
    # it loading anything from the internet or running any script but ours
    nonce = secrets.token_urlsafe(16)

    def read(name):
        return (WEB / name).read_text(encoding="utf-8")

    scripts = "\n".join(f'<script nonce="{nonce}">{read(name)}</script>' for name in SCRIPTS)
    html = read("page.html").replace("{{nonce}}", nonce)
    return html.replace("{{styles}}", read("page.css")).replace("{{scripts}}", scripts)


def has_webview2() -> bool:
    # Without it pywebview falls back to Internet Explorer, which can't show the page
    from webview.platforms import winforms
    return winforms.renderer == "edgechromium"


def window_size() -> tuple[int, int]:
    # Big enough for everything side by side, but not bigger than the screen at its current scaling
    user32 = ctypes.windll.user32
    scale = user32.GetDpiForSystem() / 96
    screen_width, screen_height = (int(user32.GetSystemMetrics(i) / scale) for i in (0, 1))
    return min(1440, screen_width - 40), min(940, screen_height - 80)


def main():
    if not has_webview2():
        message = ("Flowstate needs the Microsoft Edge WebView2 Runtime, which is free from Microsoft's website. "
                   "Install it, then open Flowstate again.")
        ctypes.windll.user32.MessageBoxW(None, message, "Flowstate", 0x30)
        return

    problem = ""
    try:
        answers = Answers(default_path())
    except StatementError as e:
        answers, problem = Answers(), f"{e} Until then, new answers won't be remembered."

    webview.settings["ALLOW_FILE_URLS"] = False
    if port := os.environ.get("FLOWSTATE_TEST_PORT"):  # lets a test drive the window
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(port)
    api = Api(Session(answers, Settings(settings_path())), problem)
    width, height = window_size()
    api._window = webview.create_window(f"Flowstate {__version__}", html=page(), js_api=api,
                                        width=width, height=height,
                                        min_size=(820, 600), background_color="#F6F6F3")
    webview.start()
