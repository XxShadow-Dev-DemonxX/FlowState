import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from flowstate import lookup as lookup_module
from flowstate.ai import Payee
from flowstate.lookup import Lookup, LookupProblem, can_look_up, describe, matches, queries

PLACES = {
    "FERN THREADS": [{"name": "Fern Threads", "category": "shop", "type": "clothes"}],
    "KUMARA KITCHEN": [{"name": "Kumara Kitchen", "category": "amenity", "type": "restaurant"}],
    "TUI CORNER": [{"name": "Tui Corner", "category": "shop", "type": "grocery"},
               {"name": "Tui Corner", "category": "amenity", "type": "restaurant"}],
    "PICKUP FOOD": [{"name": "Harbour Pickup Lockers", "category": "shop", "type": "bag"}],
}


class FakeOSM:
    # A pretend OpenStreetMap search on a spare local port
    def __init__(self):
        self.asked, self.status = [], 200
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                fake.asked.append((query, self.headers.get("User-Agent"), time.monotonic()))
                if fake.status == 302:
                    self.send_response(302)
                    self.send_header("Location", "/elsewhere")
                    self.end_headers()
                    return
                self.send_response(fake.status)
                self.end_headers()
                self.wfile.write(json.dumps(PLACES.get(query["q"][0], [])).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}/search"
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()


@pytest.fixture
def osm(monkeypatch):
    monkeypatch.setattr(lookup_module, "_check", lambda address: None)  # the pretend one isn't https
    server = FakeOSM()
    yield server
    server.server.shutdown()
    server.server.server_close()


def test_what_kind_of_place(osm, tmp_path):
    found = Lookup(tmp_path / "lookups.json", osm.address, gap=0)
    assert found.find("SP FERN THREADS NZ") == "clothes shop"
    assert found.find("KUMARA KITCHEN WESTGATE") == "restaurant"  # found by its first two words
    assert found.find("TUI CORNER") == "food shop (grocery) or restaurant"
    assert found.find("PICKUP FOOD") == ""  # the place found isn't called that
    assert found.find("NOWHERE CAFE") == ""


def test_what_is_sent(osm, tmp_path):
    Lookup(tmp_path / "lookups.json", osm.address, gap=0).find("SP FERN THREADS NZ")
    [(query, agent, _)] = osm.asked
    assert query == {"q": ["FERN THREADS"], "countrycodes": ["nz"], "format": ["jsonv2"], "limit": ["5"]}
    assert agent.startswith("Flowstate/") and "github.com" in agent  # their policy asks apps to name themselves


def test_each_name_is_looked_up_once(osm, tmp_path):
    first = Lookup(tmp_path / "lookups.json", osm.address, gap=0)
    first.find("FERN THREADS")
    first.find("FERN THREADS")
    again = Lookup(tmp_path / "lookups.json", osm.address, gap=0)  # next time the app opens
    assert again.find("FERN THREADS") == "clothes shop"
    assert again.find("NOWHERE CAFE") == "" and again.find("NOWHERE CAFE") == ""
    assert [q["q"][0] for q, _, _ in osm.asked] == ["FERN THREADS", "NOWHERE CAFE"]


def test_one_request_a_second(osm, tmp_path):
    found = Lookup(tmp_path / "lookups.json", osm.address, gap=0.3)
    for name in ("A ONE", "B TWO", "C THREE"):
        found.find(name)
    times = [when for _, _, when in osm.asked]
    assert all(later - earlier >= 0.29 for earlier, later in zip(times, times[1:]))


def test_forgetting_lookups(osm, tmp_path):
    path = tmp_path / "lookups.json"
    found = Lookup(path, osm.address, gap=0)
    found.find("FERN THREADS")
    found.forget()
    assert not path.exists() and found.cache == {}


@pytest.mark.parametrize("status, message", [(429, "said no"), (302, "said no")])
def test_problems(osm, tmp_path, status, message):
    osm.status = status
    with pytest.raises(LookupProblem, match=message):
        Lookup(tmp_path / "lookups.json", osm.address, gap=0).find("FERN THREADS")
    assert len(osm.asked) == 1  # the redirect wasn't followed


def test_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(lookup_module, "_check", lambda address: None)
    with pytest.raises(LookupProblem, match="Couldn't reach OpenStreetMap"):
        Lookup(tmp_path / "lookups.json", "http://127.0.0.1:9/search", gap=0).find("FERN THREADS")


def test_only_https_addresses():
    with pytest.raises(LookupProblem, match="https"):
        Lookup(None, "http://example.com/search")


def test_unreadable_saved_lookups_are_ignored(tmp_path):
    path = tmp_path / "lookups.json"
    path.write_text("not json", encoding="utf-8")
    assert Lookup(path).cache == {}


@pytest.mark.parametrize("name, expected", [
    ("SP FERN THREADS NZ", ["FERN THREADS"]),
    ("PAYPAL *KIWI YARNS", ["KIWI YARNS"]),
    ("KAI KOREAN - WESTGAT", ["KAI KOREAN WESTGAT", "KAI KOREAN"]),
    ("ACME TRADING LTD", ["ACME TRADING"]),
    ("12", []),  # nothing to search for
    ("LEARNHUB", ["LEARNHUB"]),
])
def test_what_is_searched_for(name, expected):
    assert queries(name) == expected


@pytest.mark.parametrize("query, place, expected", [
    ("FERN THREADS", "Fern threads", True),
    ("KUMARA KITCHEN WESTGATE", "Kumara Kitchen", True),
    ("ZAP ZAP", "Zap Zap Supermarket", True),
    ("PICKUP", "Harbour Pickup Lockers", False),
    ("12 CONVENIE", "12", False),
])
def test_names_have_to_match(query, place, expected):
    assert matches(query, place) is expected


def test_descriptions():
    assert describe("shop/clothes") == "clothes shop"
    assert describe("amenity/fast_food") == "takeaway"
    assert describe("amenity/ice_cream") == "ice cream shop"
    assert describe("leisure/garden") == "garden"
    assert describe("shop/butcher") == "food shop (butcher)"


def test_only_card_payments_to_shops_are_looked_up():
    assert can_look_up(Payee("FERN THREADS", "out", "EFTPOS", ""))
    assert not can_look_up(Payee("PMT TO 12-1234-0000001-00", "out", "BILLPAY", ""))
    assert not can_look_up(Payee("D/C FROM SAM", "in", "D/C", ""))
    assert not can_look_up(Payee("POWER CO", "out", "D/D", ""))
