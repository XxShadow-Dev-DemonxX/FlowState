# Puts statements for the same account together in date order, without duplicate transactions

from collections import Counter
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from statement_generator import ledger
from statement_generator.model import Notice, Statement, Transaction


def in_date_order(transactions) -> list[Transaction]:
    # Flip newest-first exports before sorting so same-day transactions keep their real order
    transactions = list(transactions)
    if len(transactions) > 1 and transactions[0].date > transactions[-1].date:
        transactions.reverse()
    return sorted(transactions, key=lambda t: t.date)


def _keyed(transactions):
    # Bank id if there is one, otherwise the details. The count keeps genuine repeats within
    # a file, e.g. two identical coffees on the same day
    seen = Counter()
    for t in transactions:
        key = ("id", t.bank_id) if t.bank_id else ("details", t.date, t.amount, t.payee, t.memo, t.type, t.reference)
        seen[key] += 1
        yield (key, seen[key]), t


def combine(statements: list[Statement]) -> tuple[list[Statement], list[Notice]]:
    groups: dict[str, list[Statement]] = {}
    for s in statements:
        groups.setdefault(s.account.full_number, []).append(s)

    combined, notices = [], []
    for group in groups.values():
        statement, group_notices = _merge(group)
        combined.append(statement)
        notices.extend(group_notices)
    return combined, notices


def _merge(group: list[Statement]) -> tuple[Statement, list[Notice]]:
    # The last one gives the closing balance, so if two end on the same day put one whose
    # balance is for that day after one that isn't
    group = sorted(group, key=lambda s: (s.end, s.balance_date in (None, s.end), s.start))
    latest = group[-1]
    label = latest.account.label
    notices = []

    kept: dict = {}
    duplicates = 0
    for s in group:
        for key, t in _keyed(in_date_order(s.transactions)):
            if key not in kept:
                kept[key] = t
                continue
            duplicates += 1
            if kept[key] != t:
                notices.append(Notice(s.source_name, f"transaction {t.bank_id} on {t.date:%d/%m/%Y} is different "
                                                     "in another file for the same account - kept the first one."))

    if len(group) == 1:
        return replace(latest, transactions=tuple(in_date_order(latest.transactions))), notices

    merged = Statement(
        account=latest.account,
        start=min(s.start for s in group),
        end=latest.end,
        closing_balance=latest.closing_balance,
        balance_date=latest.balance_date,
        transactions=tuple(sorted(kept.values(), key=lambda t: t.date)),
        available_balance=latest.available_balance,
        created=latest.created,
        source_name=", ".join(s.source_name for s in group),
    )

    if duplicates:
        notices.append(Notice(label, f"{duplicates} transaction(s) appeared in more than one file and were only included once."))

    covered_to = group[0].end
    for s in group[1:]:
        if s.start > covered_to + timedelta(days=1):
            notices.append(Notice(label, f"no statement covers {covered_to + timedelta(days=1):%d/%m/%Y} to "
                                         f"{s.start - timedelta(days=1):%d/%m/%Y}, so balances before then may be wrong."))
        covered_to = max(covered_to, s.end)

    # Each file's own closing balance should line up with the merged transactions
    opening = ledger.opening_balance(merged)
    for s in group[:-1]:
        if s.balance_date not in (None, s.end):
            continue
        expected = opening + sum((t.amount for t in merged.transactions if t.date <= s.end), Decimal(0))
        if expected != s.closing_balance:
            notices.append(Notice(s.source_name, f"closing balance ${s.closing_balance:,.2f} doesn't match the other "
                                                 f"statements (${expected:,.2f}) - a statement may be missing."))

    return merged, notices
