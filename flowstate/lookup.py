# Looks up shop names in OpenStreetMap, to find out what kind of place they are (a clothes shop, a
# restaurant...). Optional, and only when the user starts it. Only shop names from card payments are
# sent, never people, notes or amounts. Follows the usage policy at
# https://operations.osmfoundation.org/policies/nominatim/ : one request a second, the app named,
# results kept so a name is only looked up once, and credit shown in the app

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from threading import Lock

from flowstate import __version__
from flowstate.ai import Payee
from flowstate.errors import StatementError

ADDRESS = "https://nominatim.openstreetmap.org/search"  # can be changed in settings.json if they ask us to move
CREDIT = "Shop details © OpenStreetMap contributors"
USER_AGENT = f"Flowstate/{__version__} (personal finance analyser; https://github.com/XxShadow-Dev-DemonxX/FlowState)"
GAP = 1.1  # seconds between requests, a little over their limit of one a second

# Payment processors put their own name in front of the shop's
_PREFIX = re.compile(r"^(SP|SQ \*|PAYPAL \*?|ZLR\*|LS)\s*")
_ENDING = re.compile(r"\s*(LIMITED|LTD|NZ)$")
_TYPES = {"fast_food": "takeaway", "ice_cream": "ice cream shop", "convenience": "convenience store",
          "department_store": "department store", "doityourself": "hardware shop", "chemist": "pharmacy"}
# Shops that sell food to take home. Said as "food shop (butcher)", or small models call them Shopping
_FOOD = {"butcher", "greengrocer", "grocery", "seafood", "supermarket", "deli", "cheese", "frozen_food", "health_food"}

_last = 0.0
_wait = Lock()  # one request at a time, from the whole app


class LookupProblem(StatementError):
    pass


def can_look_up(p: Payee) -> bool:
    # Card payments to shops only. Transfers, bills and anything to or from a person stay on this computer
    return p.way == "out" and p.kind == "EFTPOS"


def queries(name: str) -> list[str]:
    # What to search for: the tidied name, then its first two words if there are more (the bank often adds
    # part of a place name, or cuts it off). Never a single word on its own, as that finds the wrong places
    tidy = _ENDING.sub("", _PREFIX.sub("", name.upper())).strip()
    tidy = " ".join(re.sub(r"\s*-\s*", " ", tidy).split())
    words = tidy.split()
    tries = [tidy] if len(re.sub(r"[^A-Z]", "", tidy)) >= 3 else []
    if len(words) > 2 and len(re.sub(r"[^A-Z]", "", "".join(words[:2]))) >= 6:
        tries.append(" ".join(words[:2]))
    return tries


def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def matches(query: str, place_name: str) -> bool:
    # One name has to start with the other, so "ORDER" doesn't find "Woolworths Order Collection Point"
    q, p = _letters(query), _letters(place_name)
    return len(p) >= 3 and len(q) >= 3 and (p.startswith(q) or q.startswith(p))


def describe(found: str) -> str:
    # From what OpenStreetMap calls it, e.g. "shop/clothes" to "clothes shop"
    category, _, kind = found.partition("/")
    words = _TYPES.get(kind, kind.replace("_", " "))
    if category == "shop" and kind in _FOOD:
        return f"food shop ({words})"
    return f"{words} shop" if category == "shop" and kind not in _TYPES and "shop" not in words else words


class Lookup:
    def __init__(self, cache_path: str | Path | None = None, address: str = ADDRESS, gap: float = GAP):
        _check(address)
        self.address, self.gap = address, gap
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache: dict[str, list[str]] = {}  # what was searched for: what OpenStreetMap called the places, e.g. shop/clothes
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirects())
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8")) if self.cache_path else {}
            if isinstance(data, dict):
                self.cache = {str(k): [str(x) for x in v] for k, v in data.items() if isinstance(v, list)}
        except (OSError, ValueError, TypeError):
            pass

    def find(self, name: str) -> str:
        # What kind of place the shop is, e.g. "restaurant", or "" if it isn't found. Two kinds that
        # disagree come back as "grocery shop or restaurant", for the AI to weigh up
        for q in queries(name):
            if q not in self.cache:
                places = [p for p in self._search(q) if matches(q, str(p.get("name", ""))) and p.get("type")]
                self.cache[q] = list(dict.fromkeys(f"{p.get('category', '')}/{p['type']}" for p in places))[:3]
                self._save()
            if self.cache[q]:
                return " or ".join(dict.fromkeys(describe(found) for found in self.cache[q]))
        return ""

    def forget(self) -> None:
        self.cache = {}
        if self.cache_path:
            try:
                self.cache_path.unlink(missing_ok=True)
            except OSError as e:
                raise LookupProblem(f"Couldn't delete the saved lookups: {e.strerror or e}") from None

    def _search(self, query: str) -> list[dict]:
        global _last
        url = self.address + "?" + urllib.parse.urlencode(
            {"q": query, "countrycodes": "nz", "format": "jsonv2", "limit": 5})
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with _wait:
            time.sleep(max(0.0, _last + self.gap - time.monotonic()))
            try:
                with self._opener.open(request, timeout=20) as response:
                    found = json.load(response)
            except urllib.error.HTTPError as e:
                raise LookupProblem(f"OpenStreetMap said no (error {e.code}).") from None
            except TimeoutError:
                raise LookupProblem("OpenStreetMap took too long to answer.") from None
            except urllib.error.URLError as e:
                if isinstance(e.reason, TimeoutError):
                    raise LookupProblem("OpenStreetMap took too long to answer.") from None
                raise LookupProblem("Couldn't reach OpenStreetMap. Check you're online.") from None
            except (ValueError, OSError):
                raise LookupProblem("OpenStreetMap's answer couldn't be read.") from None
            finally:
                _last = time.monotonic()
        return [p for p in found if isinstance(p, dict)] if isinstance(found, list) else []

    def _save(self) -> None:
        if not self.cache_path:
            return
        temp = self.cache_path.with_name(self.cache_path.name + ".tmp")
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps(self.cache, indent=1), encoding="utf-8")
            temp.replace(self.cache_path)
        except OSError:
            pass  # only means it's looked up again next time


def _check(address: str) -> None:
    if not address.startswith("https://"):
        raise LookupProblem("The lookup address in settings.json has to start with https://.")


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None
