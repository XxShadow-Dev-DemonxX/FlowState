# Remembers which category the user picked for a payee, or for a single transaction, and
# the categories they added or renamed.
# Saves payee names, and account number + bank id for single ones. Never amounts or balances

import json
import os
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

from flowstate.errors import StatementError


def default_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share"
    return Path(base) / "Flowstate" / "categories.json"


class Answers:
    def __init__(self, path: str | Path | None = None):
        # Without a path nothing is saved
        self.path = Path(path) if path else None
        self.payees: dict[str, dict[str, str]] = {"in": {}, "out": {}}
        self.single: dict[str, str] = {}
        self.names: dict[str, dict[str, str]] = {"in": {}, "out": {}}  # category id to the user's name for it
        if self.path and self.path.exists():
            self._load()

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            payees = {way: dict(data["payees"][way]) for way in ("in", "out")}
            single = dict(data["single"])
            names = {way: dict(data.get("names", {}).get(way, {})) for way in ("in", "out")}  # not in older files
            if not all(isinstance(c, str) and c for group in (*payees.values(), single, *names.values())
                       for c in group.values()):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise StatementError(f"Couldn't read your saved categories ({self.path}). "
                                 "Fix or delete that file to carry on.") from None
        self.payees, self.single, self.names = payees, single, names

    @contextmanager
    def changes(self):
        # Saves what was changed inside the with block, or puts it all back if that fails
        before = deepcopy((self.payees, self.single, self.names))
        try:
            yield
            self.save()
        except Exception:
            self.payees, self.single, self.names = before
            raise

    def copy(self):
        return deepcopy((self.payees, self.single, self.names))

    def put_back(self, copy):
        # Back to how they were when copy() was called, and saved
        with self.changes():
            self.payees, self.single, self.names = deepcopy(copy)

    def save(self):
        if not self.path:
            return
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            data = {"payees": self.payees, "single": self.single, "names": self.names}
            temp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError as e:
            raise StatementError(f"Couldn't save your categories: {e.strerror or e}") from None
        finally:
            temp.unlink(missing_ok=True)

    def clear(self):
        # Forgets the answers but keeps the user's own categories
        if any(self.names.values()) or self.path is None:
            with self.changes():
                self.payees, self.single = {"in": {}, "out": {}}, {}
            return
        try:
            self.path.unlink(missing_ok=True)
        except OSError as e:
            raise StatementError(f"Couldn't delete your saved categories: {e.strerror or e}") from None
        self.payees, self.single = {"in": {}, "out": {}}, {}
