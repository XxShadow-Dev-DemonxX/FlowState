# The user's settings, kept apart from their answers so "Forget them" leaves them alone

import json
from pathlib import Path

from flowstate.answers import default_path
from flowstate.errors import StatementError


def settings_path() -> Path:
    return default_path().with_name("settings.json")


class Settings:
    def __init__(self, path: str | Path | None = None):
        # Without a path nothing is saved. A file that can't be read just means the defaults
        self.path = Path(path) if path else None
        self.ai_on = False
        self.model = ""
        try:
            ai = json.loads(self.path.read_text(encoding="utf-8"))["ai"] if self.path else {}
            if isinstance(ai.get("on"), bool) and isinstance(ai.get("model", ""), str):
                self.ai_on, self.model = ai["on"], ai.get("model", "")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def save(self) -> None:
        if not self.path:
            return
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps({"ai": {"on": self.ai_on, "model": self.model}}, indent=2), encoding="utf-8")
            temp.replace(self.path)
        except OSError as e:
            raise StatementError(f"Couldn't save your settings: {e.strerror or e}") from None
