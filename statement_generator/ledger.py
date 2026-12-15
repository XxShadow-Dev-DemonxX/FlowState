"""Balance calculations.

Bank exports don't include an opening balance or per-row balances, only the
closing (ledger) balance. We work backwards from that:

    opening = closing - sum(all amounts)

and then accumulate forwards to get the balance after each transaction.
"""

from decimal import Decimal

from statement_generator.model import Statement


def opening_balance(statement: Statement) -> Decimal:
    return statement.closing_balance - sum((t.amount for t in statement.transactions), Decimal(0))


def running_balances(statement: Statement) -> list[Decimal]:
    """Balance after each transaction, in statement order."""
    balance = opening_balance(statement)
    balances = []
    for transaction in statement.transactions:
        balance += transaction.amount
        balances.append(balance)
    return balances
