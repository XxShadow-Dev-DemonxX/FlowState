from datetime import date
from decimal import Decimal

import pytest
from conftest import ACCOUNT, statement, tx
from hypothesis import given
from hypothesis import strategies as st

from statement_generator import ledger
from statement_generator.answers import Answers
from statement_generator.categories import (
    INCOME,
    SPENDING,
    UNCATEGORISED,
    category_totals,
    move,
    payee_name,
    questions,
    sort_transactions,
)
from statement_generator.keywords import INCOME_KEYWORDS, SPENDING_KEYWORDS
from statement_generator.model import Account

SAVINGS = Account("ASB", "12", "1234", "0000001-00", "Savings")


def sort(*txs, answers=None, account=ACCOUNT):
    return sort_transactions([statement(txs, closing=0, account=account)], answers or Answers())


def category(payee, amount=-5, memo="EFTPOS", **kw):
    return sort(tx(1, amount, payee, memo, **kw))[0].category


@pytest.mark.parametrize("payee, name", [
    ("CORNER CAFEAUCKLAND", "CORNER CAFE"),
    ("Corner  Cafe Auckland", "CORNER CAFE"),
    ("Spotify P123456789 Stockholm", "SPOTIFY"),
    ("Spotify P1B2CD345E Stockholm", "SPOTIFY"),
    ("NAME-CHEAP.COM* ABCXYZ at 0.6000*", "NAME-CHEAP.COM"),
    ("CraftyWWW.CRAFTY.COM", "CRAFTY WWW.CRAFTY.COM"),
    ("PAYPAL *SOMESHOP 4029351234", "PAYPAL SOMESHOP"),
    ("2DEGREES", "2DEGREES"),
    ("PMT TO FC12-1234-0000009-00", "PMT TO FC12-1234-0000009-00"),
    ("AUCKLAND", "AUCKLAND"),
])
def test_payee_names_are_steady(payee, name):
    assert payee_name(tx(1, -5, payee)) == name


def test_card_refund_is_named_after_the_shop_not_the_amount():
    t = tx(1, 52.10, "D/C FROM USD 30.00", "SOME SHOP  BOSTON")
    assert payee_name(t) == "SOME SHOP BOSTON"
    assert payee_name(tx(1, 5, "D/C FROM NZD 7.00")) == "CARD REFUND"
    assert category("D/C FROM USD 30.00", 52.10, "SOME SHOP") == "Refunds"


@pytest.mark.parametrize("payee, expected", [
    ("UBER *EATS HELP.UBER.COM", "Eating out"),
    ("UBER *TRIP", "Transport"),
    ("MOBILE RECHARGE", UNCATEGORISED),  # not MOBIL
    ("NANDO'S HIGH ST AUCKLAND", "Eating out"),
    ("PARENTS GROUP", UNCATEGORISED),  # not RENT
    ("SOMETHING NEW", UNCATEGORISED),
])
def test_keywords_match_whole_words(payee, expected):
    assert category(payee) == expected


def test_memo_is_used_when_the_payee_says_nothing():
    assert category("D/C FROM A PERSON", 50, "allowance") == "Allowance"
    assert category("PMT TO 12-1234-0000009-00", -200, "rent") == "Rent"


def test_spending_keywords_dont_apply_to_income():
    assert category("D/C FROM SPARK NZ", 30) == UNCATEGORISED


def test_transfers_come_from_the_bank_type():
    assert category("MB TRANSFER", -50, type="TFR OUT") == "Transfers"
    assert category("MB TRANSFER", 50, type="TFR IN") == "Transfers"


def test_keyword_lists_use_real_categories():
    assert set(SPENDING_KEYWORDS) <= set(SPENDING)
    assert set(INCOME_KEYWORDS) <= set(INCOME)


def test_moving_a_payee_moves_all_of_it():
    answers = Answers()
    txs = [tx(1, -5, "BOOK NOOK", bank_id="1"), tx(2, -9, "Book Nook Auckland", bank_id="2"), tx(3, 5, "BOOK NOOK", bank_id="3")]
    move(sort(*txs)[0], "Shopping", answers, whole_payee=True)
    items = sort(*txs, answers=answers)
    assert [(i.category, i.source) for i in items] == [("Shopping", "you"), ("Shopping", "you"), (UNCATEGORISED, "")]


def test_moving_one_leaves_the_rest():
    answers = Answers()
    txs = [tx(1, -5, "CORNER CAFE", bank_id="1"), tx(2, -50, "CORNER CAFE", bank_id="2")]
    move(sort(*txs)[1], "Gifts", answers, whole_payee=False)
    assert [i.category for i in sort(*txs, answers=answers)] == ["Eating out", "Gifts"]
    # a later answer for the payee keeps the gift, unless it's made from the gift itself
    move(sort(*txs)[0], "Other", answers, whole_payee=True)
    assert [i.category for i in sort(*txs, answers=answers)] == ["Other", "Gifts"]
    move(sort(*txs)[1], "Groceries", answers, whole_payee=True)
    assert [i.category for i in sort(*txs, answers=answers)] == ["Groceries", "Groceries"]


def test_bank_ids_repeat_between_accounts():
    answers = Answers()
    move(sort(tx(1, -5, "SHOP", bank_id="1"))[0], "Gifts", answers, whole_payee=False)
    assert sort(tx(1, -5, "SHOP", bank_id="1"), answers=answers, account=SAVINGS)[0].category == UNCATEGORISED


def test_moves_that_make_no_sense():
    [item] = sort(tx(1, -5, "SHOP"))
    with pytest.raises(ValueError, match="isn't a category"):
        move(item, "Wages", Answers(), whole_payee=True)
    with pytest.raises(ValueError, match="no bank id"):
        move(item, "Gifts", Answers(), whole_payee=False)


def test_answers_for_removed_categories_are_ignored():
    answers = Answers()
    answers.payees["out"]["CORNER CAFE"] = "Old category"
    assert sort(tx(1, -5, "CORNER CAFE"), answers=answers)[0].category == "Eating out"


def test_questions_are_grouped_biggest_first():
    asked = questions(sort(tx(1, -5, "SMALL"), tx(1, -9, "ABC"), tx(2, -9, "abc"), tx(3, 12, "ABC"), tx(4, -99, "CAFE")))
    assert [(q.payee, q.way, q.total, len(q.items)) for q in asked] == [
        ("ABC", "out", 18, 2), ("ABC", "in", 12, 1), ("SMALL", "out", 5, 1)]


payees = st.sampled_from(["CORNER CAFE", "SHOP", "D/C FROM USD 1.00", "UBER", "", "***", "AUCKLAND", "12345678"]) | st.text(max_size=20)
cents = st.integers(-100_000, 100_000).map(lambda c: Decimal(c) / 100)


@given(st.lists(st.tuples(st.integers(1, 31), cents, payees), max_size=30))
def test_every_cent_lands_in_one_category(rows):
    s = statement([tx(d, a, p) for d, a, p in rows], closing=0, end=date(2025, 7, 31))
    items = sort_transactions([s], Answers())
    totals = category_totals(items)
    assert len(items) == len(rows)
    assert sum(totals["in"].values()) == ledger.money_in(s)
    assert sum(totals["out"].values()) == ledger.money_out(s)
