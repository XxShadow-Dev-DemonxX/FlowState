import json
from datetime import date

import pytest
from conftest import asb_csv
from openpyxl import load_workbook

from flowstate.answers import Answers
from flowstate.errors import StatementError
from flowstate.gui.session import Session

TO_SAVINGS, FROM_EVERYDAY = "TO 12-1234- 0000001-00", "EX 12-1234- 0000001-50"


def export(rows, closing, name="everyday.csv", account="Account 0000001-50 (Everyday1)", **kw):
    txs = [(date(2025, 7, day), amount, payee, memo, f"202507{day:02d}{i:02d}")
           for i, (day, amount, payee, memo) in enumerate(rows, start=1)]
    text = asb_csv(txs, closing, account=account, **kw)
    return name, text.replace('EFTPOS,,"MB TRANSFER"', 'TFR,,"MB TRANSFER"').encode()


EVERYDAY = export([(1, "100.00", "D/C FROM A PERSON", "allowance"), (2, "-12.50", "CORNER CAFE", "EFTPOS"),
                   (3, "-50.00", "MB TRANSFER", TO_SAVINGS), (4, "-7.50", "BOOK NOOK", "EFTPOS"),
                   (5, "-7.50", "BOOK NOOK", "EFTPOS")], "30.00")
SAVINGS = export([(3, "50.00", "MB TRANSFER", FROM_EVERYDAY), (9, "-80.00", "MYSTERY LTD", "")], "20.00",
                 "savings.csv", "Account 0000001-00 (Savings)")


@pytest.fixture
def session():
    return Session(Answers())


def index_of(view, payee):
    return next(t["index"] for t in view["transactions"] if t["payee"] == payee)


def test_nothing_loaded(session):
    assert session.view() == {"loaded": False}


def test_one_account(session):
    session.add_files([EVERYDAY])
    view = session.view()
    assert view["period"] == "01 Jul 2025 to 31 Jul 2025"
    [flow] = view["accounts"]
    assert flow["name"] == "0000001-50 (Everyday1)"
    assert (flow["opening"], flow["in"], flow["out"], flow["net"], flow["closing"]) == (750, 10000, 7750, 2250, 3000)
    assert flow["income"] == [["Allowance", 10000]]
    assert dict(flow["spending"]) == {"Transfers": 5000, "Uncategorised": 1500, "Eating out": 1250}
    assert (flow["from_balance"], flow["left_over"]) == (0, 2250)
    assert view["moved"] == 0 and view["periods"] == [] and view["notices"] == []


def test_transfers_between_accounts_only_count_in_each_account(session):
    session.add_files([EVERYDAY, SAVINGS])
    view = session.view()
    both, (everyday, savings) = view["combined"], view["accounts"]
    assert view["moved"] == 5000
    assert (both["in"], both["out"]) == (10000, 10750)
    assert "Transfers" not in dict(both["income"]) and "Transfers" not in dict(both["spending"])
    assert ["Transfers", 5000] in everyday["spending"] and ["Transfers", 5000] in savings["income"]
    assert [t["payee"] for t in view["transactions"] if t["own"]] == ["MB TRANSFER", "MB TRANSFER"]
    for flow in (both, everyday, savings):
        assert sum(c for _, c in flow["income"]) + flow["from_balance"] == sum(c for _, c in flow["spending"]) + flow["left_over"]


def test_different_dates_are_pointed_out(session):
    session.add_files([EVERYDAY, export([], "5.00", "short.csv", "Account 0000002-00 (Bills)", end=date(2025, 7, 20))])
    assert session.view()["periods"] == ["0000001-50 (Everyday1): 01 Jul 2025 to 31 Jul 2025",
                                         "0000002-00 (Bills): 01 Jul 2025 to 20 Jul 2025"]


def test_files_can_be_added_later_and_the_same_file_counts_once(session):
    session.add_files([EVERYDAY])
    session.add_files([SAVINGS, EVERYDAY])
    view = session.view()
    assert len(view["accounts"]) == 2
    assert len(view["transactions"]) == 7
    assert view["notices"] == []


def test_same_files_again_are_pointed_out(session):
    session.add_files([EVERYDAY])
    with pytest.raises(StatementError, match="already loaded"):
        session.add_files([EVERYDAY])
    session.add_files([EVERYDAY, SAVINGS])  # fine if one of them is new
    assert len(session.view()["accounts"]) == 2


def test_bad_file_changes_nothing(session):
    session.add_files([EVERYDAY])
    before = session.view()
    with pytest.raises(StatementError, match="photo.jpg: this isn't a text/CSV file"):
        session.add_files([SAVINGS, ("photo.jpg", b"\xff\xd8\xff")])
    assert session.view() == before


def test_questions_and_moving(session):
    session.add_files([EVERYDAY, SAVINGS])
    view = session.view()
    assert [(q["payee"], q["cents"], q["count"]) for q in view["questions"]] == [("MYSTERY LTD", 8000, 1), ("BOOK NOOK", 1500, 2)]

    session.move(view["questions"][1]["index"], "Shopping", whole_payee=True)
    session.move(index_of(view, "CORNER CAFE"), "Gifts", whole_payee=False)
    view = session.view()
    assert [q["payee"] for q in view["questions"]] == ["MYSTERY LTD"]
    assert dict(view["accounts"][0]["spending"]) == {"Transfers": 5000, "Shopping": 1500, "Gifts": 1250}
    assert view["remembered"] == 2

    session.forget_answers()
    assert session.view()["remembered"] == 0
    assert len(session.view()["questions"]) == 2


def test_own_categories(session):
    session.add_files([SAVINGS])
    session.add_category("in", "Stocks")
    session.rename_category("out", "Bills", "Power and phone")
    view = session.view()
    stocks = next(c for c in view["categories"]["in"] if c["name"] == "Stocks")
    assert stocks["count"] == 0
    assert {"id": "Bills", "name": "Power and phone", "count": 0} in view["categories"]["out"]

    session.move(index_of(view, "MB TRANSFER"), stocks["id"], whole_payee=False)
    view = session.view()
    assert view["combined"]["income"] == [[stocks["id"], 5000]]
    assert {**stocks, "count": 1} in view["categories"]["in"]

    session.delete_category("in", stocks["id"])
    view = session.view()
    assert view["combined"]["income"] == [["Transfers", 5000]]
    assert stocks["id"] not in [c["id"] for c in view["categories"]["in"]]


def test_payees_in_each_category(session):
    session.add_files([EVERYDAY, SAVINGS])
    view = session.view()
    assert view["combined"]["payees"]["out"]["Uncategorised"] == [["MYSTERY LTD", 8000, 1, ""], ["BOOK NOOK", 1500, 2, ""]]
    assert view["combined"]["payees"]["in"]["Allowance"] == [["D/C FROM A PERSON", 10000, 1, "allowance"]]
    assert "Transfers" not in view["combined"]["payees"]["out"]
    assert view["accounts"][0]["payees"]["out"]["Transfers"] == [["MB TRANSFER", 5000, 1, TO_SAVINGS]]
    for flow in (view["combined"], *view["accounts"]):
        for way, side in (("in", "income"), ("out", "spending")):
            assert {c: sum(p[1] for p in payees) for c, payees in flow["payees"][way].items()} == dict(flow[side])


def test_start_again_keeps_answers(session):
    session.add_files([EVERYDAY])
    session.move(index_of(session.view(), "BOOK NOOK"), "Shopping", whole_payee=True)
    session.start_again()
    assert session.view() == {"loaded": False}
    session.add_files([EVERYDAY])
    assert session.view()["questions"] == []


def test_balances_and_json(session):
    session.add_files([EVERYDAY, SAVINGS])
    view = json.loads(json.dumps(session.view()))  # the page gets it as json
    assert len(view["balances"]) == 31
    assert view["balances"][0] == ["2025-07-01", "01 Jul 2025", [10750, 5000]]
    assert view["balances"][-1][2] == [3000, 2000]
    # The transfer between the accounts on the 3rd isn't money in or out
    assert len(view["daily"]) == 31
    assert [d for d in view["daily"] if any(d)] == [[10000, 0], [0, 1250], [0, 750], [0, 750], [0, 8000]]
    assert view["daily"][8] == [0, 8000]


def test_daily_money_adds_up_to_the_totals(session):
    session.add_files([EVERYDAY, SAVINGS])
    view = session.view()
    assert [sum(day) for day in zip(*view["daily"])] == [view["combined"]["in"], view["combined"]["out"]]
    assert len(view["daily"]) == len(view["balances"])


def test_transfer_counts_when_the_other_account_isnt_loaded(session):
    session.add_files([SAVINGS])
    assert session.view()["daily"][2] == [5000, 0]


def test_saving_excel(session, tmp_path):
    session.add_files([EVERYDAY])
    assert session.filename() == "01 Jul 2025 to 31 Jul 2025 Financial Statement.xlsx"
    session.save_excel(tmp_path / "mine.xlsx")
    assert load_workbook(tmp_path / "mine.xlsx").sheetnames[0] == "Summary"
    with pytest.raises(StatementError, match="Couldn't save"):
        session.save_excel(tmp_path / "missing" / "mine.xlsx")


def test_undo(session, tmp_path):
    session.answers = Answers(tmp_path / "categories.json")
    session.add_files([EVERYDAY])
    view = session.view()
    assert view["undo"] == ""
    session.move(index_of(view, "BOOK NOOK"), "Shopping", whole_payee=True)
    session.move(index_of(view, "CORNER CAFE"), "Gifts", whole_payee=False)
    session.add_category("out", "  Hobbies ")
    assert session.view()["undo"] == "adding Hobbies"

    session.undo_last()
    assert session.view()["undo"] == "moving one transaction to Gifts"
    assert "Hobbies" not in [c["name"] for c in session.view()["categories"]["out"]]
    session.undo_last()
    session.undo_last()
    assert session.view()["undo"] == ""
    assert dict(session.view()["accounts"][0]["spending"]) == {"Transfers": 5000, "Uncategorised": 1500, "Eating out": 1250}
    assert Answers(tmp_path / "categories.json").payees == {"in": {}, "out": {}}  # undone on disk too
    with pytest.raises(StatementError, match="nothing to undo"):
        session.undo_last()


def test_forgetting_can_be_undone(session):
    session.add_files([EVERYDAY])
    session.move(index_of(session.view(), "BOOK NOOK"), "Shopping", whole_payee=True)
    session.rename_category("out", "Health", "Gym")
    session.forget_answers()
    assert session.view()["undo"] == "forgetting your answers"
    session.undo_last()
    assert session.answers.payees["out"] == {"BOOK NOOK": "Shopping"}
    assert session.view()["undo"] == "renaming Health"


def test_failed_change_isnt_added_to_undo(session):
    session.add_files([EVERYDAY])
    with pytest.raises(StatementError):
        session.add_category("out", "Health")
    assert session.view()["undo"] == ""


def test_undo_keeps_the_last_fifty(session):
    session.add_files([EVERYDAY])
    for n in range(60):
        session.add_category("out", f"Mine {n}")
    assert len(session.undo) == 50
