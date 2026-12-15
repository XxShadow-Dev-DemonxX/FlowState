"""One worksheet per statement, laid out like a printed bank statement."""

from datetime import date
from decimal import Decimal

from openpyxl.worksheet.worksheet import Worksheet

from statement_generator import ledger
from statement_generator.excel import styles
from statement_generator.model import Statement

# (header, column width)
COLUMNS = [
    ("Date", 15),
    ("Transaction Description", 60),
    ("Debit/Cheque", 15),
    ("Credit/Deposit", 15),
    ("Balance", 15),
]
MONEY_COLUMNS = {"Debit/Cheque", "Credit/Deposit", "Balance"}

_MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def date_text(d: date) -> str:
    """'01 Jul 2025' regardless of the computer's language settings."""
    return f"{d.day:02d} {_MONTH_ABBR[d.month - 1]} {d.year}"


def money_text(amount: Decimal) -> str:
    return f"${amount:.2f}"


def statement_rows(statement: Statement) -> list[list]:
    """Rows of the sheet below the header: an opening-balance row, then one row per transaction."""
    transactions = statement.transactions
    first_date = transactions[0].date if transactions else statement.start
    rows = [[date_text(first_date), "Opening Balance", None, None,
             money_text(ledger.opening_balance(statement))]]
    for transaction, balance in zip(transactions, ledger.running_balances(statement)):
        amount = transaction.amount
        rows.append([
            date_text(transaction.date),
            transaction.description,
            money_text(-amount) if amount < 0 else None,
            money_text(amount) if amount > 0 else None,
            money_text(balance),
        ])
    return rows


def write_statement_sheet(ws: Worksheet, statement: Statement) -> None:
    headers = [header for header, _ in COLUMNS]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = styles.HEADER_FONT
    for cell, (_, width) in zip(ws[1], COLUMNS):
        ws.column_dimensions[cell.column_letter].width = width

    for row in statement_rows(statement):
        ws.append(row)

    for row in ws.iter_rows(min_row=2):
        for cell, header in zip(row, headers):
            if header in MONEY_COLUMNS and cell.value is not None:
                cell.number_format = styles.CURRENCY_FORMAT
            if cell.row % 2 == 0:
                cell.fill = styles.STRIPE_FILL
            cell.border = styles.CELL_BORDER
