# Sorts transactions into categories: what the user said before, then what the bank says,
# then keywords, then guesses from how the payment was made, then the AI's guesses if it was asked.
# Anything left is for the user to sort.
# Each category has an id that never changes: its first name, or added-1, added-2... for the user's
# own. Renaming only changes the name shown, so keywords and saved answers still work

import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from flowstate.answers import Answers
from flowstate.errors import StatementError
from flowstate.keywords import INCOME_KEYWORDS, JOINED, PLACES, SPENDING_KEYWORDS
from flowstate.model import Account, Statement, Transaction

UNCATEGORISED = "Uncategorised"
TRANSFERS = "Transfers"
SPENDING = ["Groceries", "Eating out", "Transport", "Subscriptions", "Bills", "Rent", "Shopping", "Entertainment",
            "Health", "Gifts", "Payments to people", TRANSFERS, "Other"]
INCOME = ["Wages", "Allowance", "Payments from people", "Gifts", "Refunds", TRANSFERS, "Other"]
BUILT_IN = {"in": INCOME, "out": SPENDING}
NOT_ALLOWED = [UNCATEGORISED, "From balance", "Left over"]  # these mean something else in the diagram
LONGEST_NAME = 24

_CARD_REFUND = re.compile(r"D/C FROM [A-Z]{3} [\d,.]+$")  # e.g. D/C FROM USD 30.00, with the shop in the memo
# Money sent to or from a person shows their name or account number instead of a shop
_FROM_SOMEONE = re.compile(r"D/C FROM \S")
_TO_AN_ACCOUNT = re.compile(r"PMT TO [A-Z]*\d{2}-\d{4}-\d{7}-\d{2,3}$")
_ADDED = re.compile(r"added-(\d+)")
_PLACE = re.compile(rf"\s*({'|'.join(PLACES)})$")


@dataclass(frozen=True)
class Sorted:
    account: Account
    transaction: Transaction
    category: str
    source: str  # "you", "bank", "keyword", "guess", "ai" or "" if it isn't sorted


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


def category_names(way: str, answers: Answers) -> dict[str, str]:
    # {id: name}, with the user's own before Transfers and Other
    names = answers.names[way]
    built_in = [(c, names.get(c, c)) for c in BUILT_IN[way]]
    added = [(c, name) for c, name in names.items() if _ADDED.fullmatch(c)]
    return dict(built_in[:-2] + added + built_in[-2:])


def _checked_name(name: str, way: str, answers: Answers, category: str | None = None) -> str:
    name = " ".join(name.split())
    if not name or not name.isprintable():
        raise StatementError("Type a name for the category.")
    if len(name) > LONGEST_NAME:
        raise StatementError(f"That name is too long. Keep it to {LONGEST_NAME} characters.")
    others = [n for c, n in category_names(way, answers).items() if c != category]
    if name.casefold() in (n.casefold() for n in others + NOT_ALLOWED):
        raise StatementError(f"\"{name}\" is already used. Pick another name.")
    return name


def add_category(name: str, way: str, answers: Answers) -> str:
    name = _checked_name(name, way, answers)
    used = {c for names in answers.names.values() for c in names}
    number = next(n for n in range(1, len(used) + 2) if f"added-{n}" not in used)
    with answers.changes():
        answers.names[way][f"added-{number}"] = name
    return f"added-{number}"


def rename_category(category: str, name: str, way: str, answers: Answers) -> None:
    if category not in category_names(way, answers):
        raise ValueError(f"no category {category}")
    name = _checked_name(name, way, answers, category)
    with answers.changes():
        if name == category:
            answers.names[way].pop(category, None)  # back to its first name
        else:
            answers.names[way][category] = name


def delete_category(category: str, way: str, answers: Answers) -> None:
    # Only the user's own. What was in it gets sorted again
    if not _ADDED.fullmatch(category) or category not in answers.names[way]:
        raise ValueError(f"{category} can't be deleted")
    with answers.changes():
        del answers.names[way][category]
        answers.payees[way] = {payee: c for payee, c in answers.payees[way].items() if c != category}
        answers.single = {key: c for key, c in answers.single.items() if c != category}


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
    text = re.sub(r"(?<=[A-Z])(LIMITED|LTD)(?![A-Z])", " ", text)  # e.g. CORNER MARTLIMITED
    last = re.search(r"(?<![A-Z])([A-Z]{6,})\s*$", text)  # may have been cut short
    found = []
    for category, words in keywords.items():
        for word in words:
            whole = re.search(rf"(?<![A-Z0-9]){re.escape(word)}(?![A-Z0-9])", text)
            joined = word in JOINED and (re.search(rf"[A-Z]{{3}}{word}(?![A-Z0-9])", text)
                                         or (last and word.startswith(last[1]) and word != last[1]))
            if whole or joined:
                found.append((len(word), category))
    return max(found)[1] if found else None


def _sort(account: Account, t: Transaction, answers: Answers, ai: dict[tuple[str, str], str]) -> tuple[str, str]:
    name = payee_name(t)
    for answer in (answers.single.get(single_key(account, t)), answers.payees[way(t)].get(name)):
        if answer in category_names(way(t), answers):
            return answer, "you"
    if t.type.startswith("TFR"):
        return TRANSFERS, "bank"
    if t.amount > 0 and _CARD_REFUND.match(t.payee.upper()):
        return "Refunds", "bank"
    keywords = INCOME_KEYWORDS if t.amount > 0 else SPENDING_KEYWORDS
    category = _keyword_category(name, keywords) or _keyword_category(t.memo, keywords)
    if category:
        return category, "keyword"
    payee = " ".join(t.payee.upper().split())
    if t.amount > 0 and _FROM_SOMEONE.match(payee):
        return "Payments from people", "guess"
    if t.amount < 0 and _TO_AN_ACCOUNT.match(payee):
        return "Payments to people", "guess"
    if ai.get((name, way(t))) in category_names(way(t), answers):
        return ai[(name, way(t))], "ai"
    return UNCATEGORISED, ""


def sort_transactions(statements: list[Statement], answers: Answers,
                      ai: dict[tuple[str, str], str] | None = None) -> list[Sorted]:
    # ai is the AI's guesses, {(payee, way): category}
    return [Sorted(s.account, t, *_sort(s.account, t, answers, ai or {})) for s in statements for t in s.transactions]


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


def payee_totals(items: list[Sorted]) -> dict[str, dict[str, list[tuple[str, Decimal, int, str]]]]:
    # {"in": {category: [(payee, amount, how many, usual memo)]}, "out": ...}, biggest first, amounts all positive.
    # The memo often says who a payment to an account number was for
    found: dict[str, dict[str, dict[str, list[Transaction]]]] = {"in": {}, "out": {}}
    for i in items:
        t = i.transaction
        if t.amount:
            found[way(t)].setdefault(i.category, {}).setdefault(payee_name(t), []).append(t)

    def summed(name, txs):
        memos = Counter(t.memo for t in txs if t.memo and t.memo != "EFTPOS")
        return name, sum((abs(t.amount) for t in txs), Decimal(0)), len(txs), memos.most_common(1)[0][0] if memos else ""

    return {w: {category: sorted((summed(name, txs) for name, txs in payees.items()), key=lambda p: -p[1])
                for category, payees in categories.items()} for w, categories in found.items()}


def keep_guess(item: Sorted, items: list[Sorted], answers: Answers) -> None:
    if item.source not in ("guess", "ai"):
        raise StatementError("That one isn't a guess.")
    # Saves a guess (the app's own or the AI's) as the user's answer. For the whole payee only if everything
    # from it was guessed the same way, so its transactions that a keyword sorted don't move
    t = item.transaction
    same = [i for i in items if way(i.transaction) == way(t) and payee_name(i.transaction) == payee_name(t)]
    guessed = [i for i in same if i.source == item.source and i.category == item.category]
    if len(guessed) == len(same) or not all(single_key(i.account, i.transaction) for i in guessed):
        move(item, item.category, answers, whole_payee=True)
        return
    with answers.changes():
        for i in guessed:
            answers.single[single_key(i.account, i.transaction)] = i.category


def move(item: Sorted, category: str, answers: Answers, whole_payee: bool) -> None:
    # Puts one transaction, or everything from its payee, in a category and remembers it
    t = item.transaction
    if category not in category_names(way(t), answers):
        raise ValueError(f"{category} isn't a category for this transaction")
    key = single_key(item.account, t)
    if not whole_payee and not key:
        raise ValueError("this transaction has no bank id, so it can't be moved on its own")
    with answers.changes():
        if whole_payee:
            answers.payees[way(t)][payee_name(t)] = category
            answers.single.pop(key, None)  # or its own earlier answer would still win
        else:
            answers.single[key] = category
