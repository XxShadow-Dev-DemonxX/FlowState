# Sorts transactions into categories: what the user said before, then what the bank says,
# then keywords. Anything left is for the user to sort

import re
from dataclasses import dataclass
from decimal import Decimal

from statement_generator.answers import Answers
from statement_generator.keywords import INCOME_KEYWORDS, PLACES, SPENDING_KEYWORDS
from statement_generator.model import Account, Statement, Transaction

UNCATEGORISED = "Uncategorised"
TRANSFERS = "Transfers"
SPENDING = ["Groceries", "Eating out", "Transport", "Subscriptions", "Bills", "Rent", "Shopping", "Entertainment",
            "Health", "Gifts", "Payments to people", TRANSFERS, "Other"]
INCOME = ["Wages", "Allowance", "Payments from people", "Gifts", "Refunds", TRANSFERS, "Other"]

_CARD_REFUND = re.compile(r"D/C FROM [A-Z]{3} [\d,.]+$")  # e.g. D/C FROM USD 30.00, with the shop in the memo
_PLACE = re.compile(rf"\s*({'|'.join(PLACES)})$")


@dataclass(frozen=True)
class Sorted:
    account: Account
    transaction: Transaction
    category: str
    source: str  # "you", "bank", "keyword" or "" if it isn't sorted


@dataclass(frozen=True)
class Question:
    # A payee the user needs to pick a category for
    payee: str
    way: str  # "in" or "out"
    items: tuple[Sorted, ...]

    @property
    def total(self) -> Decimal:
        return sum((abs(i.transaction.amount) for i in self.items), Decimal(0))


def way(t: Transaction) -> str:
    return "in" if t.amount > 0 else "out"


def choices(t: Transaction) -> list[str]:
    return INCOME if t.amount > 0 else SPENDING


def payee_name(t: Transaction) -> str:
    # Same name each time for the same payee, without the parts that change (or say how much it was)
    original = " ".join(t.payee.upper().split())
    if _CARD_REFUND.match(original):
        original = " ".join(t.memo.upper().split()) or "CARD REFUND"
    name = re.sub(r"\s*AT \d+\.\d+\*?$", "", original)  # exchange rate
    name = re.sub(r"(?<=\S)WWW\.", " WWW.", name)
    name = re.sub(r"(\.COM)\* \S+$", r"\1", name)  # order code
    name = re.sub(r"\s*\*\s*", " ", name)
    # Reference codes and phone numbers. Bank account numbers have dashes, so they stay
    words = [w for w in name.split() if not re.fullmatch(r"(?=(.*\d){3})[A-Z0-9]{8,}", w)]
    name = _PLACE.sub("", " ".join(words)).strip()
    return name or _PLACE.sub("", original).strip() or original


def single_key(account: Account, t: Transaction) -> str | None:
    # Bank ids are only unique within an account
    return f"{account.full_number}/{t.bank_id}" if t.bank_id else None


def _keyword_category(text: str, keywords: dict[str, list[str]]) -> str | None:
    text = text.upper().replace("'", "")
    found = [(len(word), category) for category, words in keywords.items() for word in words
             if re.search(rf"(?<![A-Z0-9]){re.escape(word)}(?![A-Z0-9])", text)]
    return max(found)[1] if found else None


def _sort(account: Account, t: Transaction, answers: Answers) -> tuple[str, str]:
    name = payee_name(t)
    for answer in (answers.single.get(single_key(account, t)), answers.payees[way(t)].get(name)):
        if answer in choices(t):
            return answer, "you"
    if t.type.startswith("TFR"):
        return TRANSFERS, "bank"
    if t.amount > 0 and _CARD_REFUND.match(t.payee.upper()):
        return "Refunds", "bank"
    keywords = INCOME_KEYWORDS if t.amount > 0 else SPENDING_KEYWORDS
    category = _keyword_category(name, keywords) or _keyword_category(t.memo, keywords)
    return (category, "keyword") if category else (UNCATEGORISED, "")


def sort_transactions(statements: list[Statement], answers: Answers) -> list[Sorted]:
    return [Sorted(s.account, t, *_sort(s.account, t, answers)) for s in statements for t in s.transactions]


def questions(items: list[Sorted]) -> list[Question]:
    # One for each unsorted payee, biggest amounts first
    groups: dict[tuple[str, str], list[Sorted]] = {}
    for i in items:
        if i.category == UNCATEGORISED:
            groups.setdefault((payee_name(i.transaction), way(i.transaction)), []).append(i)
    return sorted((Question(name, w, tuple(group)) for (name, w), group in groups.items()),
                  key=lambda q: -q.total)


def category_totals(items: list[Sorted]) -> dict[str, dict[str, Decimal]]:
    # {"in": {category: amount}, "out": {category: amount}}, biggest first, amounts all positive
    totals: dict[str, dict[str, Decimal]] = {"in": {}, "out": {}}
    for i in items:
        if i.transaction.amount:
            group = totals[way(i.transaction)]
            group[i.category] = group.get(i.category, Decimal(0)) + abs(i.transaction.amount)
    return {w: dict(sorted(group.items(), key=lambda x: -x[1])) for w, group in totals.items()}


def move(item: Sorted, category: str, answers: Answers, whole_payee: bool) -> None:
    # Puts one transaction, or everything from its payee, in a category and remembers it
    t = item.transaction
    if category not in choices(t):
        raise ValueError(f"{category} isn't a category for this transaction")
    key = single_key(item.account, t)
    if whole_payee:
        answers.payees[way(t)][payee_name(t)] = category
        answers.single.pop(key, None)  # or its own earlier answer would still win
    elif key:
        answers.single[key] = category
    else:
        raise ValueError("this transaction has no bank id, so it can't be moved on its own")
    answers.save()
