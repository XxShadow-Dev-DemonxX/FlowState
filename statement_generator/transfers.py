# Finds money moved between the accounts that were loaded, so it isn't counted
# as both income and spending when the accounts are added together

import re
from dataclasses import replace

from statement_generator.model import Account, Statement, Transaction


def _names(t: Transaction, account: Account) -> bool:
    # ASB puts the other account in the memo, e.g. "TO 12-1234- 0000001-50"
    return re.sub(r"[^\d-]", "", account.full_number) in re.sub(r"[^\d-]", "", t.memo)


def own_transfers(statements: list[Statement]) -> list[tuple[Transaction, Transaction]]:
    # (money out, money in) pairs: same day, same amount, and one side names the other account
    incoming = [(s.account, t) for s in statements for t in s.transactions if t.amount > 0]
    pairs = []
    for s in statements:
        for out in s.transactions:
            if out.amount >= 0:
                continue
            for i, (account, into) in enumerate(incoming):
                if (account != s.account and into.date == out.date and into.amount == -out.amount
                        and (_names(out, account) or _names(into, s.account))):
                    pairs.append((out, into))
                    del incoming[i]
                    break
    return pairs


def leave_out(statements: list[Statement], pairs: list[tuple[Transaction, Transaction]]) -> list[Statement]:
    # Compared by identity, as two accounts can have transactions with identical details
    skip = {id(t) for pair in pairs for t in pair}
    return [replace(s, transactions=tuple(t for t in s.transactions if id(t) not in skip)) for s in statements]
