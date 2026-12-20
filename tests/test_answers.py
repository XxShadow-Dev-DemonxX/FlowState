import json

import pytest
from conftest import ACCOUNT, statement, tx

from flowstate.answers import Answers, default_path
from flowstate.categories import add_category, move, rename_category, sort_transactions
from flowstate.errors import StatementError


@pytest.fixture
def path(tmp_path):
    return tmp_path / "Flowstate" / "categories.json"


def save_some(path):
    s = statement([tx(1, -1234.56, "BOOK NOOK", "private note", bank_id="2025070101"),
                   tx(2, 77.88, "D/C FROM USD 30.00", "SOME SHOP", bank_id="2025070201")], closing=9876.54)
    answers = Answers(path)
    book, refund = sort_transactions([s], answers)
    move(book, "Shopping", answers, whole_payee=True)
    move(book, "Gifts", answers, whole_payee=False)
    move(refund, "Other", answers, whole_payee=True)


def test_answers_are_there_next_time(path):
    save_some(path)
    again = Answers(path)
    assert again.payees == {"in": {"SOME SHOP": "Other"}, "out": {"BOOK NOOK": "Shopping"}}
    assert again.single == {f"{ACCOUNT.full_number}/2025070101": "Gifts"}
    assert [p.name for p in path.parent.iterdir()] == ["categories.json"]


def test_no_amounts_or_notes_are_saved(path):
    save_some(path)
    text = path.read_text(encoding="utf-8")
    for private in ["1234.56", "77.88", "30.00", "9876", "private note"]:
        assert private not in text, private


def test_clear_deletes_the_file(path):
    save_some(path)
    answers = Answers(path)
    answers.clear()
    assert not path.exists()
    assert answers.payees == {"in": {}, "out": {}} and answers.single == {}
    answers.clear()  # nothing there is fine


def test_nothing_is_written_until_an_answer(path):
    Answers(path)
    assert not path.parent.exists()


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"payees": {}}', '{"payees": {"in": {"A": 1}, "out": {}}, "single": {}}',
                                     '{"payees": {"in": {}, "out": {}}, "single": {}, "names": []}',
                                     '{"payees": {"in": {}, "out": {}}, "single": {}, "names": {"in": {"added-1": ""}}}'])
def test_damaged_file_is_reported_and_left_alone(path, content):
    path.parent.mkdir()
    path.write_text(content, encoding="utf-8")
    with pytest.raises(StatementError, match="Couldn't read your saved categories"):
        Answers(path)
    assert path.read_text(encoding="utf-8") == content


def test_names_with_accents(path):
    answers = Answers(path)
    answers.payees["out"]["KĀPITI CAFÉ"] = "Eating out"
    answers.save()
    assert Answers(path).payees == answers.payees
    assert json.loads(path.read_text(encoding="utf-8"))


def test_folder_that_cant_be_made(tmp_path):
    (tmp_path / "file").write_text("")
    with pytest.raises(StatementError, match="Couldn't save your categories"):
        Answers(tmp_path / "file" / "categories.json").save()


def test_default_path(monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "C:/Somewhere")
    assert default_path().as_posix() == "C:/Somewhere/Flowstate/categories.json"


def test_own_categories_are_there_next_time(path):
    answers = Answers(path)
    stocks = add_category("Stocks", "in", answers)
    rename_category("Health", "Gym", "out", answers)
    again = Answers(path)
    assert again.names == {"in": {stocks: "Stocks"}, "out": {"Health": "Gym"}}


def test_file_from_before_own_categories(path):
    path.parent.mkdir()
    path.write_text('{"payees": {"in": {}, "out": {"BOOK NOOK": "Shopping"}}, "single": {"1/2": "Gifts"}}', encoding="utf-8")
    answers = Answers(path)
    assert answers.payees["out"] == {"BOOK NOOK": "Shopping"} and answers.single == {"1/2": "Gifts"}
    assert answers.names == {"in": {}, "out": {}}


def test_clear_keeps_own_categories(path):
    save_some(path)
    answers = Answers(path)
    stocks = add_category("Stocks", "in", answers)
    answers.clear()
    again = Answers(path)
    assert again.names["in"] == {stocks: "Stocks"}
    assert again.payees == {"in": {}, "out": {}} and again.single == {}


def test_nothing_changes_if_it_cant_be_saved(tmp_path):
    (tmp_path / "file").write_text("")
    answers = Answers(tmp_path / "file" / "categories.json")
    [item] = sort_transactions([statement([tx(1, -5, "BOOK NOOK")], closing=0)], answers)
    for change in (lambda: add_category("Stocks", "in", answers), lambda: rename_category("Health", "Gym", "out", answers),
                   lambda: move(item, "Shopping", answers, whole_payee=True)):
        with pytest.raises(StatementError, match="Couldn't save"):
            change()
    assert answers.payees == answers.names == {"in": {}, "out": {}}
