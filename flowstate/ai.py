# Asks a language model running in Ollama, on this computer, which category a payee is likely in.
# It's only sent payee names, notes and category names, never amounts, and only to 127.0.0.1.
# The reply has to be one of the category names given, so it can't do anything but pick one

import json
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass
from threading import Event

from flowstate.categories import Question
from flowstate.errors import StatementError

ADDRESS = "http://127.0.0.1:11434"  # Ollama's own port. Nothing else is ever contacted
UNSURE = "Unsure"
BATCH = 20  # payees per request, so a slow computer shows progress and Stop works between them
TIMEOUT = 300  # seconds. The first request can take minutes while the model loads

_SYSTEM = ("You sort payees from a New Zealand bank account into spending or income categories. "
           "Pick the category each payee most likely belongs to, going by its name, its payment type and the "
           "bank's note. Names are often cut short or have the town on the end, e.g. MANUKAU, ALBANY. "
           f"If you don't recognise the business or can't tell what it sells, answer {UNSURE}. "
           "Use Other only for something you recognise that fits none of the categories. When a payee says what it "
           "was found online to be, go by that. For each payee, first say in "
           "a few words what the business is, then whether you're sure, then the category. Answer for every number.")

# What the built-in categories cover, to help the model. Not used once the user renames one
_ABOUT = {
    "Groceries": "supermarkets, butchers, fruit and vegetable shops, Asian food markets",
    "Eating out": "restaurants, cafes, takeaways, bakeries, bubble tea, food delivery, bars",
    "Transport": "fuel, parking, buses, trains, ferries, taxis and rides, car costs",
    "Subscriptions": "streaming, music, apps, software and cloud storage paid every month",
    "Bills": "power, gas, water, phone, internet, insurance, rates",
    "Rent": "rent, board, property managers",
    "Shopping": "clothes, shoes, electronics, homeware, hardware, department stores, online shops",
    "Entertainment": "movies, games, events, tickets, attractions, hobbies",
    "Health": "pharmacies, doctors, dentists, physio, gyms",
    "Gifts": "presents and donations",
    "Payments to people": "money sent to a person",
    "Wages": "pay from an employer",
    "Allowance": "regular pocket money",
    "Payments from people": "money from a person",
    "Refunds": "money back from a shop",
}


class AIError(StatementError):
    pass


@dataclass(frozen=True)
class Payee:
    name: str
    way: str  # "in" or "out"
    kind: str  # the bank's payment type, e.g. EFTPOS
    memo: str
    found: str = ""  # what kind of place it is, if it was looked up online, e.g. "clothes shop"


def payees_to_ask(questions: list[Question]) -> list[Payee]:
    # One per question, with its most common payment type and note
    payees = []
    for q in questions:
        kinds = Counter(i.transaction.type for i in q.items if i.transaction.type)
        memos = Counter(i.transaction.memo for i in q.items if i.transaction.memo and i.transaction.memo != "EFTPOS")
        payees.append(Payee(q.payee, q.way, kinds.most_common(1)[0][0] if kinds else "",
                            memos.most_common(1)[0][0] if memos else ""))
    return payees


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Ollama:
    def __init__(self, address: str = ADDRESS, timeout: float = TIMEOUT):
        self.address = address
        self.timeout = timeout
        # No proxies (Windows settings could send it somewhere else) and no redirects
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirects())

    def _call(self, path: str, body: dict | None = None, timeout: float = 5) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.address + path, data, {"Content-Type": "application/json"})
        try:
            with self._opener.open(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            raise AIError(f"Ollama said no: {_error_text(e)}") from None
        except TimeoutError:
            raise AIError("The AI took too long to answer. Try again, or pick a smaller model.") from None
        except urllib.error.URLError as e:
            if isinstance(e.reason, TimeoutError):
                raise AIError("The AI took too long to answer. Try again, or pick a smaller model.") from None
            raise AIError("Couldn't reach Ollama. Check it's installed and running.") from None
        except (ValueError, OSError):
            raise AIError("Ollama's answer couldn't be read.") from None

    def version(self) -> str | None:
        # None if Ollama isn't running
        try:
            return str(self._call("/api/version").get("version", ""))
        except AIError:
            return None

    def models(self) -> list[str]:
        # Only models that run on this computer. Ollama's cloud models send what they're asked to ollama.com
        return sorted(str(m["name"]) for m in self._call("/api/tags").get("models", [])
                      if m.get("name") and not _in_the_cloud(m))

    def suggest(self, model: str, payees: list[Payee], choices: dict[str, dict[str, str]],
                stop: Event | None = None, progress=None) -> dict[tuple[str, str], str]:
        # {(payee, way): category id} for the payees it was sure about. choices is {way: {id: name}}.
        # progress(done, total) is called after each request, and stop is checked before each one
        if model not in self.models():
            raise AIError(f"\"{model}\" isn't a model on this computer. Pick another one in the settings.")
        found: dict[tuple[str, str], str] = {}
        batches = [(w, group[i:i + BATCH]) for w in ("in", "out")
                   for group in [[p for p in payees if p.way == w]] for i in range(0, len(group), BATCH)]
        done = 0
        for w, batch in batches:
            if stop and stop.is_set():
                break
            names = list(choices[w].values())
            reply = self._call("/api/chat", request(model, batch, choices[w]), timeout=self.timeout)
            ids = {name: c for c, name in choices[w].items()}
            for n, name in read_reply(reply, len(batch), names).items():
                found[(batch[n - 1].name, w)] = ids[name]
            done += len(batch)
            if progress:
                progress(done, len(payees))
        return found


def request(model: str, payees: list[Payee], choices: dict[str, str]) -> dict:
    # choices is {category id: name}
    way = "money coming in" if payees[0].way == "in" else "money going out"
    lines = []
    for n, p in enumerate(payees, 1):
        details = [p.kind] if p.kind else []
        if p.memo:
            details.append(f'note "{p.memo}"')
        if p.found:
            details.append(f"found online: {p.found}")
        lines.append(f"{n}. {p.name}" + (f" ({', '.join(details)})" if details else ""))
    names = list(choices.values())
    categories = [f"- {name}" + (f": {_ABOUT[c]}" if c == name and c in _ABOUT else "") for c, name in choices.items()]
    categories.append(f"- {UNSURE}: you don't recognise it")
    prompt = f"These payees are all {way}.\n\nCategories:\n" + "\n".join(categories) + "\n\nPayees:\n" + "\n".join(lines)
    schema = {"type": "object", "required": ["answers"], "properties": {"answers": {"type": "array", "items": {
        "type": "object", "required": ["number", "business", "sure", "category"], "properties": {
            # Saying what the business is first, then whether it's sure, makes small models pick better
            "number": {"type": "integer"}, "business": {"type": "string", "maxLength": 60},
            "sure": {"type": "boolean"}, "category": {"type": "string", "enum": [*names, UNSURE]}}}}}}
    return {"model": model, "stream": False, "format": schema, "options": {"temperature": 0}, "keep_alive": "10m",
            "messages": [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": prompt}]}


def read_reply(reply: dict, count: int, names: list[str]) -> dict[int, str]:
    # {payee number: category name}. Anything odd in it is left out rather than trusted
    try:
        answers = json.loads(reply["message"]["content"])["answers"]
        if not isinstance(answers, list):
            raise TypeError
    except (KeyError, TypeError, ValueError):
        raise AIError("The AI's answer couldn't be read. Try again, or pick another model.") from None
    found = {}
    for a in answers:
        if not isinstance(a, dict):
            continue
        n, name = a.get("number"), a.get("category")
        if a.get("sure") is False:
            continue
        if isinstance(n, int) and 1 <= n <= count and name in names and n not in found:
            found[n] = name
    return found


def _in_the_cloud(model: dict) -> bool:
    name = str(model.get("name", ""))
    return bool(model.get("remote_host") or model.get("remote_model")) or name.endswith("-cloud") or ":cloud" in name


def _error_text(e: urllib.error.HTTPError) -> str:
    try:
        return str(json.load(e)["error"])
    except Exception:
        return f"error {e.code}"
