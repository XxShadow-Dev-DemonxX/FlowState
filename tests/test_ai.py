import json
import re
import threading
import time
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from flowstate.ai import UNSURE, AIError, Ollama, Payee, payees_to_ask, read_reply, request
from flowstate.answers import Answers
from flowstate.categories import Question, Sorted, category_names
from flowstate.model import Account, Transaction
from flowstate.settings import Settings

OUT = {"Groceries": "Groceries", "Eating out": "Eating out", "added-1": "Hobbies"}
IN = {"Wages": "Wages", "Payments from people": "From friends"}
CHOICES = {"in": IN, "out": OUT}


class FakeOllama:
    # A pretend Ollama on a spare local port. answer(body) gives the categories to reply with
    def __init__(self):
        self.requests, self.answer, self.status, self.delay, self.raw = [], None, 200, 0, None
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, status, body, headers=()):
                self.send_response(status)
                for header in headers:
                    self.send_header(*header)
                self.end_headers()
                self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

            def do_GET(self):
                fake.requests.append((self.path, None))
                if self.path == "/api/version":
                    self.reply(200, {"version": "0.40.25"})
                elif self.path == "/api/tags":
                    self.reply(200, {"models": [{"name": "small:3b"}, {"name": "big:7b"}, {"name": "huge:120b-cloud"},
                                                {"name": "other:latest", "remote_host": "https://ollama.com:443"}]})
                elif self.path == "/redirected":
                    self.reply(200, {"version": "somewhere else"})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append((self.path, body))
                time.sleep(fake.delay)
                if fake.status == 302:
                    return self.reply(302, b"", [("Location", "/redirected")])
                if fake.status != 200:
                    return self.reply(fake.status, {"error": f"model '{body['model']}' not found"})
                content = fake.raw if fake.raw is not None else json.dumps({"answers": fake.answer(body)})
                self.reply(200, {"message": {"role": "assistant", "content": content}})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def chats(self):
        return [body for path, body in self.requests if path == "/api/chat"]


@pytest.fixture
def fake():
    server = FakeOllama()
    yield server
    server.server.shutdown()
    server.server.server_close()


def payees(*names, way="out"):
    return [Payee(name, way, "EFTPOS", "") for name in names]


def first_category(body):
    # Answers every payee with the first category it was offered
    count = body["messages"][1]["content"].count("\n", body["messages"][1]["content"].index("Payees:"))
    first = body["format"]["properties"]["answers"]["items"]["properties"]["category"]["enum"][0]
    return [{"number": n, "category": first} for n in range(1, count + 1)]


def test_version_and_models(fake):
    ollama = Ollama(fake.address)
    assert ollama.version() == "0.40.25"
    assert ollama.models() == ["big:7b", "small:3b"]


def test_cloud_models_are_refused(fake):
    with pytest.raises(AIError, match="isn't a model on this computer"):
        Ollama(fake.address).suggest("huge:120b-cloud", payees("SHOP"), CHOICES)
    assert fake.chats() == []


def test_not_running():
    ollama = Ollama("http://127.0.0.1:9")  # nothing listens on the discard port
    assert ollama.version() is None
    with pytest.raises(AIError, match="Couldn't reach Ollama"):
        ollama.models()


def test_suggestions_come_back_as_category_ids(fake):
    fake.answer = lambda body: [{"number": 1, "category": "Eating out"}, {"number": 2, "category": UNSURE},
                                {"number": 3, "category": "Hobbies"}]
    found = Ollama(fake.address).suggest("small:3b", payees("THE NOODLE BAR", "XQ7 HOLDINGS", "MODEL TRAIN SHOP"),
                                         CHOICES)
    assert found == {("THE NOODLE BAR", "out"): "Eating out", ("MODEL TRAIN SHOP", "out"): "added-1"}


def test_what_is_sent(fake):
    fake.answer = lambda body: []
    asked = [Payee("THE NOODLE BAR", "out", "EFTPOS", ""), Payee("D/C FROM SAM", "in", "D/C", "for the concert")]
    Ollama(fake.address).suggest("small:3b", asked, CHOICES)
    money_in, money_out = fake.chats()
    assert money_in["model"] == "small:3b" and money_in["stream"] is False
    assert money_in["options"] == {"temperature": 0}
    assert money_in["messages"][1]["content"].endswith('1. D/C FROM SAM (D/C, note "for the concert")')
    assert ("Categories:\n- Wages: pay from an employer\n- From friends\n- Unsure: you don't recognise it\n"
            in money_in["messages"][1]["content"])  # renamed ones aren't described, as they may mean something else
    answer = money_out["format"]["properties"]["answers"]["items"]
    assert answer["properties"]["category"]["enum"] == ["Groceries", "Eating out", "Hobbies", UNSURE]
    assert list(answer["properties"]) == ["number", "business", "sure", "category"]  # in the order it writes them
    assert "1. THE NOODLE BAR (EFTPOS)" in money_out["messages"][1]["content"]


def test_no_amounts_or_numbers_are_sent(fake):
    fake.answer = lambda body: []
    account = Account("ASB", "12", "3456", "0001234-00", "Everyday")
    items = tuple(Sorted(account, Transaction(date(2026, 3, d), Decimal("-123.45"), "CORNER CAFE", "EFTPOS", "EFTPOS",
                                              bank_id=f"2026030{d}01"), "Uncategorised", "") for d in (1, 2))
    Ollama(fake.address).suggest("small:3b", payees_to_ask([Question("CORNER CAFE", "out", items)]), CHOICES)
    sent = json.dumps(fake.chats())
    assert "CORNER CAFE" in sent
    assert not any(secret in sent for secret in ("123", "0001234", "3456", "2026", "Everyday"))


def test_payees_to_ask_use_the_usual_type_and_note():
    account = Account("ASB", "12", "3456", "0001234-00")

    def item(memo, kind="D/C"):
        return Sorted(account, Transaction(date(2026, 3, 1), Decimal(20), "D/C FROM SAM", memo, kind), "Uncategorised", "")

    question = Question("D/C FROM SAM", "in", (item("rent"), item("rent"), item("tickets"), item("", "TFR")))
    assert payees_to_ask([question]) == [Payee("D/C FROM SAM", "in", "D/C", "rent")]
    assert payees_to_ask([Question("SHOP", "out", (item("EFTPOS", "EFTPOS"),))]) == [Payee("SHOP", "out", "EFTPOS", "")]


def test_payees_are_sent_in_batches_with_progress(fake):
    fake.answer = first_category
    seen = []
    asked = payees(*(f"SHOP {n}" for n in range(45))) + payees("SAM", way="in")
    found = Ollama(fake.address).suggest("small:3b", asked, CHOICES, progress=lambda done, total: seen.append((done, total)))
    assert [len(re.findall(r"^\d+\. ", b["messages"][1]["content"], re.M)) for b in fake.chats()] == [1, 20, 20, 5]
    assert seen == [(1, 46), (21, 46), (41, 46), (46, 46)]
    assert len(found) == 46 and found[("SHOP 44", "out")] == "Groceries" and found[("SAM", "in")] == "Wages"


def test_stop_between_batches(fake):
    fake.answer = first_category
    stop = threading.Event()
    found = Ollama(fake.address).suggest("small:3b", payees(*(f"SHOP {n}" for n in range(45))), CHOICES, stop=stop,
                                         progress=lambda done, total: stop.set())
    assert len(fake.chats()) == 1 and len(found) == 20


@pytest.mark.parametrize("answers", [
    [{"number": 1, "category": "Petrol"}],  # not one it was given
    [{"number": 0, "category": "Groceries"}, {"number": 3, "category": "Groceries"}],  # no such payee
    [{"number": "1", "category": "Groceries"}, ["1", "Groceries"], "Groceries"],
    [{"number": 1, "category": UNSURE}],
])
def test_odd_answers_are_left_out(answers):
    assert read_reply({"message": {"content": json.dumps({"answers": answers})}}, 2, ["Groceries"]) == {}


def test_answers_it_isnt_sure_about_are_left_out():
    answers = [{"number": 1, "business": "a cafe", "sure": True, "category": "Groceries"},
               {"number": 2, "business": "no idea", "sure": False, "category": "Groceries"}]
    assert read_reply({"message": {"content": json.dumps({"answers": answers})}}, 2, ["Groceries"]) == {1: "Groceries"}


def test_first_answer_for_a_payee_wins():
    answers = [{"number": 1, "category": "Groceries"}, {"number": 1, "category": "Bills"}]
    assert read_reply({"message": {"content": json.dumps({"answers": answers})}}, 1, ["Groceries", "Bills"]) == {
        1: "Groceries"}


@pytest.mark.parametrize("content", ["not json", "[]", '{"answers": "Groceries"}', '{"other": []}'])
def test_unreadable_answer(fake, content):
    fake.raw = content
    with pytest.raises(AIError, match="couldn't be read"):
        Ollama(fake.address).suggest("small:3b", payees("SHOP"), CHOICES)


def test_missing_model(fake):
    fake.status = 404  # deleted after the list of models was read
    with pytest.raises(AIError, match="model 'small:3b' not found"):
        Ollama(fake.address).suggest("small:3b", payees("SHOP"), CHOICES)


def test_too_slow(fake):
    fake.answer, fake.delay = first_category, 1
    with pytest.raises(AIError, match="took too long"):
        Ollama(fake.address, timeout=0.2).suggest("small:3b", payees("SHOP"), CHOICES)


def test_redirects_arent_followed(fake):
    fake.status = 302
    with pytest.raises(AIError):
        Ollama(fake.address).suggest("small:3b", payees("SHOP"), CHOICES)
    assert ("/redirected", None) not in fake.requests


def test_proxy_settings_are_ignored(fake, monkeypatch):
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    monkeypatch.setenv("NO_PROXY", "")
    assert Ollama(fake.address).version() == "0.40.25"


def test_request_offers_the_users_names():
    answers = Answers()
    answers.names["out"] = {"Eating out": "Takeaways", "added-1": "Hobbies"}
    body = request("small:3b", payees("SHOP"), category_names("out", answers))
    assert {"Takeaways", "Hobbies", UNSURE} <= set(body["format"]["properties"]["answers"]["items"]["properties"]
                                                   ["category"]["enum"])


def test_settings(tmp_path):
    path = tmp_path / "settings.json"
    settings = Settings(path)
    assert (settings.ai_on, settings.model) == (False, "")
    settings.ai_on, settings.model = True, "small:3b"
    settings.save()
    again = Settings(path)
    assert (again.ai_on, again.model) == (True, "small:3b")


@pytest.mark.parametrize("text", ["not json", "[]", '{"ai": {"on": "yes"}}', '{"ai": {"on": true, "model": 3}}'])
def test_bad_settings_file_means_defaults(tmp_path, text):
    path = tmp_path / "settings.json"
    path.write_text(text, encoding="utf-8")
    settings = Settings(path)
    assert (settings.ai_on, settings.model) == (False, "")


def test_forgetting_answers_keeps_settings(tmp_path):
    settings = Settings(tmp_path / "settings.json")
    settings.ai_on = True
    settings.save()
    Answers(tmp_path / "categories.json").clear()
    assert Settings(tmp_path / "settings.json").ai_on
