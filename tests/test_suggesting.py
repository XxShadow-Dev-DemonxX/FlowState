import time
from threading import Event

import pytest
from test_session import EVERYDAY, SAVINGS, index_of

from flowstate.ai import AIError
from flowstate.answers import Answers
from flowstate.errors import StatementError
from flowstate.gui.app import Api
from flowstate.gui.session import Session
from flowstate.lookup import LookupProblem
from flowstate.settings import Settings


class FakeAI:
    # Stands in for Ollama. guesses is {payee: category name}, and it waits for go if one is given
    def __init__(self, guesses=None, error=None, running=True):
        self.guesses, self.error, self.running = guesses or {}, error, running
        self.go, self.asked = None, []

    def version(self):
        return "0.40.25" if self.running else None

    def models(self):
        return ["small:3b"]

    def suggest(self, model, payees, choices, stop=None, progress=None):
        self.asked.append((model, payees, choices))
        if self.go:
            self.go.wait(5)
        if self.error:
            raise AIError(self.error)
        found = {}
        for n, p in enumerate(payees, 1):
            if stop and stop.is_set():
                break
            ids = {name: c for c, name in choices[p.way].items()}
            if self.guesses.get(p.name) in ids:
                found[(p.name, p.way)] = ids[self.guesses[p.name]]
            if progress:
                progress(n, len(payees))
        return found


def turned_on(tmp_path):
    settings = Settings(tmp_path / "settings.json")
    settings.ai_on, settings.model = True, "small:3b"
    return settings


@pytest.fixture
def ai():
    return FakeAI({"BOOK NOOK": "Shopping", "MYSTERY LTD": "Unsure"})


@pytest.fixture
def session(ai, tmp_path):
    session = Session(Answers(), turned_on(tmp_path), ai)
    session.add_files([EVERYDAY, SAVINGS])
    return session


def finish(session):
    for _ in range(200):
        progress = session.ai_progress()
        if not progress["running"]:
            return progress
        time.sleep(0.01)
    raise AssertionError("the AI never finished")


def test_guesses_are_added_when_finished(session, ai):
    assert [q["payee"] for q in session.view()["questions"]] == ["MYSTERY LTD", "BOOK NOOK"]
    session.suggest()
    assert session.view()["ai"] == {"on": True, "model": "small:3b", "running": True}
    assert finish(session) == {"running": False, "message": "The AI suggested a category for 1 of 2 payees.",
                               "looked_up": False}
    view = session.view()
    assert [q["payee"] for q in view["questions"]] == ["MYSTERY LTD"]
    book = [t for t in view["transactions"] if t["payee"] == "BOOK NOOK"]
    assert [(t["category"], t["source"]) for t in book] == [("Shopping", "ai")] * 2
    assert view["ai"]["running"] is False
    assert session.answers.payees == {"in": {}, "out": {}}  # nothing saved


def test_what_the_ai_is_offered(session, ai):
    session.add_category("out", "Hobbies")
    session.suggest()
    finish(session)
    [(model, payees, choices)] = ai.asked
    assert model == "small:3b"
    assert [(p.name, p.way) for p in payees] == [("MYSTERY LTD", "out"), ("BOOK NOOK", "out")]
    assert "Transfers" not in choices["out"] and "Uncategorised" not in choices["out"]
    assert choices["out"]["added-1"] == "Hobbies"


def test_ai_suggestions_can_be_undone(session):
    session.add_category("out", "Books")
    session.suggest()
    finish(session)
    assert session.view()["undo"] == "the AI's suggestions"
    session.move(index_of(session.view(), "BOOK NOOK"), "added-1", whole_payee=True)
    session.undo_last()
    assert {t["source"] for t in session.view()["transactions"] if t["payee"] == "BOOK NOOK"} == {"ai"}
    session.undo_last()
    assert session.view()["undo"] == "adding Books"
    assert "BOOK NOOK" in [q["payee"] for q in session.view()["questions"]]


def test_nothing_to_undo_when_the_ai_found_nothing(session, ai):
    ai.guesses = {}
    session.suggest()
    finish(session)
    assert session.view()["undo"] == ""


def test_keeping_an_ai_guess(session):
    session.suggest()
    finish(session)
    session.keep_guess(index_of(session.view(), "BOOK NOOK"))
    assert session.answers.payees["out"] == {"BOOK NOOK": "Shopping"}
    assert session.view()["undo"] == "keeping the guess for BOOK NOOK"
    assert {t["source"] for t in session.view()["transactions"] if t["payee"] == "BOOK NOOK"} == {"you"}
    session.undo_last()
    assert session.answers.payees["out"] == {}
    assert {t["source"] for t in session.view()["transactions"] if t["payee"] == "BOOK NOOK"} == {"ai"}


def test_only_guesses_can_be_kept(session):
    with pytest.raises(StatementError, match="isn't a guess"):
        session.keep_guess(index_of(session.view(), "CORNER CAFE"))
    assert session.view()["undo"] == ""


def test_answers_beat_ai_guesses(session):
    session.suggest()
    finish(session)
    session.move(index_of(session.view(), "BOOK NOOK"), "Gifts", whole_payee=True)
    assert {t["source"] for t in session.view()["transactions"] if t["payee"] == "BOOK NOOK"} == {"you"}


def test_a_guess_for_a_deleted_category_is_dropped(session, ai):
    session.add_category("out", "Books")
    ai.guesses["BOOK NOOK"] = "Books"
    session.suggest()
    finish(session)
    session.delete_category("out", "added-1")
    assert "BOOK NOOK" in [q["payee"] for q in session.view()["questions"]]


def test_needs_turning_on_first(ai, tmp_path):
    session = Session(Answers(), Settings(tmp_path / "settings.json"), ai)
    session.add_files([EVERYDAY])
    with pytest.raises(StatementError, match="Turn on AI suggestions"):
        session.suggest()
    assert session.view()["ai"] == {"on": False, "model": "", "running": False}


def test_nothing_to_ask_about(ai, tmp_path):
    session = Session(Answers(), turned_on(tmp_path), ai)
    session.add_files([EVERYDAY])
    session.move(index_of(session.view(), "BOOK NOOK"), "Shopping", whole_payee=True)
    with pytest.raises(StatementError, match="nothing left"):
        session.suggest()


def test_one_at_a_time_and_stop(session, ai):
    ai.go = Event()
    session.suggest()
    with pytest.raises(StatementError, match="already working"):
        session.suggest()
    assert session.ai_progress() == {"running": True, "stage": "ai", "done": 0, "total": 2, "stopping": False}
    session.stop_suggesting()
    assert session.ai_progress()["stopping"] is True
    ai.go.set()
    assert finish(session)["message"] == "Stopped. The AI suggested a category for 0 of 2 payees."


def test_stop_too_late_to_leave_any_out(session, ai):
    session.suggest()
    finish(session)
    session.ai = {}
    session._sort()
    ai.go = Event()
    session.suggest()
    ai.go.set()
    while session.suggesting.done < 2:
        time.sleep(0.01)
    session.stop_suggesting()
    assert finish(session)["message"] == "The AI suggested a category for 1 of 2 payees."


def test_ai_problem_is_shown(session, ai):
    ai.error = "Couldn't reach Ollama. Check it's installed and running."
    session.suggest()
    with pytest.raises(StatementError, match="Couldn't reach Ollama"):
        finish(session)
    assert session.ai_progress() == {"running": False}  # and it can be tried again
    ai.error = None
    session.suggest()
    assert "1 of 2" in finish(session)["message"]


def test_not_sure_about_any(session, ai):
    ai.guesses = {}
    session.suggest()
    assert finish(session)["message"] == "The AI wasn't sure about any of them."


def test_start_again_forgets_guesses_and_stops(session, ai):
    session.suggest()
    finish(session)
    ai.go = Event()
    session.start_again()
    assert session.ai == {} and session.suggesting is None
    session.add_files([EVERYDAY])
    assert "BOOK NOOK" in [q["payee"] for q in session.view()["questions"]]
    ai.go.set()


def test_settings_are_saved(ai, tmp_path):
    session = Session(Answers(), Settings(tmp_path / "settings.json"), ai)
    assert session.ai_setup() == {"on": False, "model": "", "running": True, "models": ["small:3b"],
                                  "lookup_on": False, "lookups_saved": 0}
    session.set_ai(True, "small:3b")
    again = Settings(tmp_path / "settings.json")
    assert (again.ai_on, again.model) == (True, "small:3b")


def test_settings_that_cant_be_saved_are_put_back(ai, tmp_path):
    (tmp_path / "taken").write_text("a file where the folder should be")
    session = Session(Answers(), Settings(tmp_path / "taken" / "settings.json"), ai)
    with pytest.raises(StatementError, match="Couldn't save your settings"):
        session.set_ai(True, "small:3b")
    assert (session.settings.ai_on, session.settings.model) == (False, "")


def test_ollama_not_running(tmp_path):
    session = Session(Answers(), Settings(), FakeAI(running=False))
    assert session.ai_setup() == {"on": False, "model": "", "running": False, "models": [],
                                  "lookup_on": False, "lookups_saved": 0}


def test_window_calls(session):
    api = Api(session)
    assert api.suggest()["ai"]["running"] is True
    for _ in range(200):
        result = api.ai_progress()
        if "ai_message" in result:
            break
        time.sleep(0.01)
    assert result["ai_message"] == "The AI suggested a category for 1 of 2 payees."
    assert result["loaded"] is True and result["ai"]["running"] is False
    assert api.ai_progress() == {"running": False}
    assert api.suggest()["ai"]["running"] is True and api.stop_suggesting()["loaded"] is True
    assert api.set_ai(True, "small:3b")["ai"]["model"] == "small:3b"
    assert api.ai_setup()["running"] is True


class FakeLookup:
    # Stands in for the OpenStreetMap lookup
    def __init__(self, places=None, error=None):
        self.places, self.error, self.asked, self.cache = places or {}, error, [], {}

    def find(self, name):
        self.asked.append(name)
        if self.error:
            raise LookupProblem(self.error)
        return self.places.get(name, "")

    def forget(self):
        self.cache = {}


def looking_up(ai, tmp_path, lookup):
    settings = turned_on(tmp_path)
    settings.lookup_on = True
    session = Session(Answers(), settings, ai, lookup)
    session.add_files([EVERYDAY, SAVINGS])
    return session


def test_shops_are_looked_up_first_and_the_ai_told(ai, tmp_path):
    lookup = FakeLookup({"BOOK NOOK": "books shop"})
    session = looking_up(ai, tmp_path, lookup)
    session.suggest()
    progress = finish(session)
    assert sorted(lookup.asked) == ["BOOK NOOK", "MYSTERY LTD"]  # card payments only, not the person
    assert {p.name: p.found for p in ai.asked[0][1]} == {"BOOK NOOK": "books shop", "MYSTERY LTD": ""}
    assert progress["message"].endswith(" 1 of 2 shops were found online.") and progress["looked_up"]
    view = session.view()
    book = view["transactions"][index_of(view, "BOOK NOOK")]
    assert book["source"] == "ai" and book["found"] == "books shop"


def test_not_looked_up_unless_turned_on(session, ai, tmp_path):
    lookup = FakeLookup({"BOOK NOOK": "books shop"})
    session._lookup = lookup
    session.suggest()
    assert not finish(session)["looked_up"] and lookup.asked == []
    assert all(p.found == "" for p in ai.asked[0][1])


def test_a_lookup_problem_leaves_it_to_the_ai(ai, tmp_path):
    session = looking_up(ai, tmp_path, FakeLookup(error="Couldn't reach OpenStreetMap. Check you're online."))
    session.suggest()
    progress = finish(session)
    assert progress["message"] == ("The AI suggested a category for 1 of 2 payees. Couldn't reach OpenStreetMap. "
                                   "Check you're online. The AI went on without it.")
    assert len(ai.asked) == 1


def test_lookup_progress_and_stop(ai, tmp_path):
    lookup = FakeLookup()
    gate = Event()
    lookup.find = lambda name: gate.wait(5) and ""
    session = looking_up(ai, tmp_path, lookup)
    session.suggest()
    assert session.ai_progress() == {"running": True, "stage": "lookup", "done": 0, "total": 2, "stopping": False}
    session.stop_suggesting()
    gate.set()
    finish(session)
    assert ai.asked == []  # stopped before the AI was asked


def test_lookup_settings(ai, tmp_path):
    lookup = FakeLookup()
    session = Session(Answers(), Settings(tmp_path / "settings.json"), ai, lookup)
    session.set_lookup(True)
    assert Settings(tmp_path / "settings.json").lookup_on
    assert session.ai_setup()["lookup_on"]
    lookup.cache = {"A": ["shop"]}
    assert session.ai_setup()["lookups_saved"] == 1
    session.forget_lookups()
    assert session.ai_setup()["lookups_saved"] == 0
