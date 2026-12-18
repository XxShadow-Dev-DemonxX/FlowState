import json

import pytest
from conftest import ACCOUNT, statement, tx

from statement_generator.answers import Answers, default_path
from statement_generator.categories import move, sort_transactions
from statement_generator.errors import StatementError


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


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"payees": {}}', '{"payees": {"in": {"A": 1}, "out": {}}, "single": {}}'])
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
