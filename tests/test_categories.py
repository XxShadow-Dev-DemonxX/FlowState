from datetime import date
from decimal import Decimal

import pytest
from conftest import ACCOUNT, statement, tx
from hypothesis import given
from hypothesis import strategies as st

from flowstate import ledger
from flowstate.answers import Answers
from flowstate.categories import (
    INCOME,
    SPENDING,
    UNCATEGORISED,
    add_category,
    category_names,
    category_totals,
    delete_category,
    keep_guess,
    move,
    payee_name,
    questions,
    rename_category,
    sort_transactions,
)
from flowstate.errors import StatementError
from flowstate.keywords import INCOME_KEYWORDS, SPENDING_KEYWORDS
from flowstate.model import Account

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
    assert category("SPARK NZ", 30) == UNCATEGORISED
    assert category("D/C FROM SPARK NZ", 30) == "Payments from people"  # only a guess, as companies pay this way too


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


def names(way, answers):
    return list(category_names(way, answers).values())


def test_adding_a_category():
    answers = Answers()
    stocks = add_category("  Stocks ", "in", answers)
    assert names("in", answers) == ["Wages", "Allowance", "Payments from people", "Gifts", "Refunds", "Stocks", "Transfers", "Other"]
    assert "Stocks" not in names("out", answers)
    [item] = sort(tx(1, 50, "BROKER LTD"), answers=answers)
    move(item, stocks, answers, whole_payee=True)
    [item] = sort(tx(9, 80, "Broker Ltd"), answers=answers)
    assert (item.category, item.source) == (stocks, "you")


def test_same_name_on_both_sides_is_two_categories():
    answers = Answers()
    assert add_category("Stocks", "in", answers) != add_category("Stocks", "out", answers)


@pytest.mark.parametrize("name, message", [
    ("", "Type a name"), ("  ", "Type a name"), ("a\x00b", "Type a name"), ("x" * 25, "too long"),
    ("health", "already used"), ("Uncategorised", "already used"), ("from balance", "already used"), ("Left over", "already used"),
])
def test_names_that_arent_allowed(name, message):
    answers = Answers()
    with pytest.raises(StatementError, match=message):
        add_category(name, "out", answers)
    with pytest.raises(StatementError, match=message):
        rename_category("Bills", name, "out", answers)
    assert names("out", answers) == SPENDING


def test_keywords_and_answers_follow_a_rename():
    answers = Answers()
    txs = [tx(1, -5, "CITYFITNESS"), tx(2, -6, "SOME SHOP", bank_id="1")]
    move(sort(*txs)[1], "Health", answers, whole_payee=False)
    rename_category("Health", "Gym", "out", answers)
    assert [i.category for i in sort(*txs, answers=answers)] == ["Health", "Health"]
    assert category_names("out", answers)["Health"] == "Gym"
    rename_category("Health", "gym", "out", answers)  # only the case
    rename_category("Health", "Health", "out", answers)
    assert answers.names["out"] == {}


def test_renaming_one_side_leaves_the_other():
    answers = Answers()
    rename_category("Gifts", "Presents", "in", answers)
    assert "Presents" in names("in", answers) and "Gifts" in names("out", answers)


def test_a_freed_name_can_be_used_again():
    answers = Answers()
    rename_category("Health", "Gym", "out", answers)
    health = add_category("Health", "out", answers)
    assert sort(tx(1, -5, "CITYFITNESS"), answers=answers)[0].category == "Health"  # still the one called Gym
    assert category_names("out", answers)[health] == "Health"
    with pytest.raises(StatementError, match="already used"):
        rename_category("Health", "Health", "out", answers)


def test_deleting_sorts_its_transactions_again():
    answers = Answers()
    mine, other = add_category("Mine", "out", answers), add_category("Other mine", "out", answers)
    txs = [tx(1, -5, "CORNER CAFE"), tx(2, -6, "SOMETHING NEW", bank_id="1"), tx(3, -7, "BOOK NOOK")]
    items = sort(*txs, answers=answers)
    move(items[0], mine, answers, whole_payee=True)
    move(items[1], mine, answers, whole_payee=False)
    move(items[2], other, answers, whole_payee=True)
    delete_category(mine, "out", answers)
    assert [i.category for i in sort(*txs, answers=answers)] == ["Eating out", UNCATEGORISED, other]
    assert add_category("Newer", "in", answers) == mine  # the id is free, and nothing points at it
    assert answers.single == {}


def test_categories_that_cant_be_changed():
    answers = Answers()
    mine = add_category("Mine", "out", answers)
    for category, way in [("Health", "out"), (mine, "in"), ("added-9", "out")]:
        with pytest.raises(ValueError):
            delete_category(category, way, answers)
    with pytest.raises(ValueError):
        rename_category("Nope", "Something", "out", answers)


@pytest.mark.parametrize("payee, amount, memo, expected", [
    ("D/C FROM A PERSON", 20, "", ("Payments from people", "guess")),
    ("D/C FROM SOMEONE ELSE", 20, "pocket money", ("Payments from people", "guess")),
    ("D/C FROM A PERSON", 20, "allowance", ("Allowance", "keyword")),
    ("D/C FROM BIG EMPLOYER", 900, "SALARY", ("Wages", "keyword")),
    ("D/C FROM USD 30.00", 40, "SOME SHOP", ("Refunds", "bank")),
    ("PMT TO FC12-1234-0000009-00", -20, "BILL PAYMENT TO sam", ("Payments to people", "guess")),
    ("PMT TO 12-1234-0000009-000", -20, "", ("Payments to people", "guess")),
    ("PMT TO FC12-1234-0000009-00", -200, "rent", ("Rent", "keyword")),
    ("PMT TO SOME COMPANY", -80, "", (UNCATEGORISED, "")),
    ("D/C FROM A PERSON", -20, "", (UNCATEGORISED, "")),  # a guess only fits one way
    ("PMT TO FC12-1234-0000009-00", 20, "", (UNCATEGORISED, "")),
])
def test_guesses_for_people(payee, amount, memo, expected):
    [item] = sort(tx(1, amount, payee, memo))
    assert (item.category, item.source) == expected


def test_answers_beat_guesses_and_guesses_arent_asked_about():
    answers = Answers()
    items = sort(tx(1, 20, "D/C FROM A PERSON"), tx(2, 30, "D/C FROM A SHOP"), answers=answers)
    assert questions(items) == []
    move(items[1], "Refunds", answers, whole_payee=True)
    assert [(i.category, i.source) for i in sort(tx(1, 20, "D/C FROM A PERSON"), tx(2, 30, "D/C FROM A SHOP"), answers=answers)] == [
        ("Payments from people", "guess"), ("Refunds", "you")]


def test_keeping_a_guess_leaves_what_keywords_sorted():
    answers = Answers()
    txs = [tx(1, 50, "D/C FROM A PERSON", "allowance", bank_id="1"), tx(2, 20, "D/C FROM A PERSON", bank_id="2"),
           tx(3, 25, "D/C FROM A PERSON", bank_id="3")]
    items = sort(*txs, answers=answers)
    keep_guess(items[1], items, answers)
    assert [(i.category, i.source) for i in sort(*txs, answers=answers)] == [
        ("Allowance", "keyword"), ("Payments from people", "you"), ("Payments from people", "you")]
    assert answers.payees["in"] == {}


def test_keeping_a_guess_for_the_whole_payee():
    answers = Answers()
    items = sort(tx(1, 20, "D/C FROM A PERSON"), answers=answers)
    keep_guess(items[0], items, answers)
    assert answers.payees["in"] == {"D/C FROM A PERSON": "Payments from people"}
    assert sort(tx(9, 70, "D/C FROM A PERSON"), answers=answers)[0].source == "you"


@pytest.mark.parametrize("payee, expected", [
    ("PARKSIDEDAIRY HAMILTON", "Groceries"),  # run onto the name before
    ("UNICHEMPHARMACY BOTANY", "Health"),
    ("HELLPIZZA MT EDEN", "Eating out"),
    ("WILSONPARKING CBD", "Transport"),
    ("CORNER MARTLIMITED", "Groceries"),  # company ending stuck on
    ("TOP GROCERLTD", "Groceries"),
    ("24 HOUR CONVENIEAUCKLAND", "Groceries"),  # cut short at the end
    ("GOLDEN DRAGON RESTAURA", "Eating out"),
    ("KAI KOREAN BBQ", "Eating out"),
    ("SEASIDE FISH & CHIPS", "Eating out"),
])
def test_shop_words_the_bank_mangled(payee, expected):
    assert category(payee, -10) == expected


@pytest.mark.parametrize("payee", [
    "AMP SUPER",  # superannuation, not a cut-short SUPERMARKET
    "PARENT TEACHER ASSN",  # RENT only counts as a whole word
    "SMARTPAY LTD",  # MART only counts as a whole word
    "BARTON HOLDINGS",
    "XYZ PHARM",  # too short to be sure it was cut short
    "MEDIC ALERT FOUNDATION",  # only the last word can be cut short
    "ACME TRADING LTD",
    "ACAFE",
])
def test_look_alikes_dont_match(payee):
    assert category(payee, -10) == UNCATEGORISED
