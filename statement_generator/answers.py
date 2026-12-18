# Remembers which category the user picked for a payee, or for a single transaction.
# Saves payee names, and account number + bank id for single ones. Never amounts or balances

import json
import os
from pathlib import Path

from statement_generator.errors import StatementError


def default_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(base) / "Flowstate" / "categories.json"


class Answers:
    def __init__(self, path: str | Path | None = None):
        # Without a path nothing is saved
        self.path = Path(path) if path else None
        self.payees: dict[str, dict[str, str]] = {"in": {}, "out": {}}
        self.single: dict[str, str] = {}
        if self.path and self.path.exists():
            self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            payees = {way: dict(data["payees"][way]) for way in ("in", "out")}
            single = dict(data["single"])
            if not all(isinstance(c, str) for group in (*payees.values(), single) for c in group.values()):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            raise StatementError(f"Couldn't read your saved categories ({self.path}). "
                                 "Fix or delete that file to carry on.") from None
        self.payees, self.single = payees, single

    def save(self):
        if not self.path:
            return
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps({"payees": self.payees, "single": self.single}, indent=1, ensure_ascii=False),
                            encoding="utf-8")
            os.replace(temp, self.path)
        except OSError as e:
            raise StatementError(f"Couldn't save your categories: {e.strerror or e}") from None
        finally:
            temp.unlink(missing_ok=True)

    def clear(self):
        self.payees, self.single = {"in": {}, "out": {}}, {}
        if self.path:
            try:
                self.path.unlink(missing_ok=True)
            except OSError as e:
                raise StatementError(f"Couldn't delete your saved categories: {e.strerror or e}") from None
