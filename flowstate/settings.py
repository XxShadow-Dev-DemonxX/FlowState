# The user's settings, kept apart from their answers so "Forget them" leaves them alone

import json
from pathlib import Path

from flowstate.answers import default_path
from flowstate.errors import StatementError
from flowstate.lookup import ADDRESS


def settings_path() -> Path:
    return default_path().with_name("settings.json")


class Settings:
    def __init__(self, path: str | Path | None = None):
        # Without a path nothing is saved. A file that can't be read just means the defaults
        self.path = Path(path) if path else None
        self.ai_on = False
        self.model = ""
        self.lookup_on = False  # look shops up in OpenStreetMap first. Only after the user has agreed to it
        self.lookup_address = ADDRESS
        try:
            data = json.loads(self.path.read_text(encoding="utf-8")) if self.path else {}
            ai, lookup = data.get("ai", {}), data.get("lookup", {})
            if isinstance(ai.get("on"), bool) and isinstance(ai.get("model", ""), str):
                self.ai_on, self.model = ai["on"], ai.get("model", "")
            if isinstance(lookup.get("on"), bool) and isinstance(lookup.get("address", ADDRESS), str):
                self.lookup_on, self.lookup_address = lookup["on"], lookup.get("address", ADDRESS)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def save(self) -> None:
        if not self.path:
            return
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps({"ai": {"on": self.ai_on, "model": self.model},
                                        "lookup": {"on": self.lookup_on, "address": self.lookup_address}}, indent=2),
                            encoding="utf-8")
            temp.replace(self.path)
        except OSError as e:
            raise StatementError(f"Couldn't save your settings: {e.strerror or e}") from None
