# Exports only give the closing balance, so the opening balance is worked out
# backwards from it, then the running balance is added up from there.

from decimal import Decimal

from statement_generator.model import Statement


def opening_balance(statement: Statement) -> Decimal:
    return statement.closing_balance - sum((t.amount for t in statement.transactions), Decimal(0))


def running_balances(statement: Statement) -> list[Decimal]:
    balance = opening_balance(statement)
    balances = []
    for transaction in statement.transactions:
        balance += transaction.amount
        balances.append(balance)
    return balances


def money_in(statement: Statement) -> Decimal:
    return sum((t.amount for t in statement.transactions if t.amount > 0), Decimal(0))


def money_out(statement: Statement) -> Decimal:
    # as a positive number
    return -sum((t.amount for t in statement.transactions if t.amount < 0), Decimal(0))
