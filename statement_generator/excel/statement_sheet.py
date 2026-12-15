# Sheet for a single account, set out like a printed bank statement

from openpyxl.worksheet.worksheet import Worksheet

from statement_generator import ledger
from statement_generator.excel import styles
from statement_generator.model import Statement

# (header, column width)
COLUMNS = [
    ("Date", 14),
    ("Transaction Description", 60),
    ("Debit/Cheque", 15),
    ("Credit/Deposit", 15),
    ("Balance", 15),
]
MONEY_COLUMNS = (3, 4, 5)


def statement_rows(statement: Statement) -> list[list]:
    # Opening balance, a row per transaction, then the closing balance with totals
    rows = [[statement.start, "Opening Balance", None, None, ledger.opening_balance(statement)]]
    for t, balance in zip(statement.transactions, ledger.running_balances(statement)):
        rows.append([
            t.date,
            t.description,
            -t.amount if t.amount < 0 else None,
            t.amount if t.amount > 0 else None,
            balance,
        ])
    rows.append([statement.end, "Closing Balance", ledger.money_out(statement), ledger.money_in(statement),
                 statement.closing_balance])
    return rows


def write_statement_sheet(ws: Worksheet, statement: Statement) -> None:
    ws.append([header for header, _ in COLUMNS])
    for cell, (_, width) in zip(ws[1], COLUMNS):
        cell.font = styles.HEADER_FONT
        cell.border = styles.CELL_BORDER
        ws.column_dimensions[cell.column_letter].width = width

    for row in statement_rows(statement):
        ws.append(row)

    last = ws.max_row
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = styles.CELL_BORDER
            cell.alignment = styles.TOP
            if cell.row % 2 == 0:
                cell.fill = styles.STRIPE_FILL
            if cell.row == last:
                cell.font = styles.HEADER_FONT
        row[0].number_format = styles.DATE_FORMAT
        styles.as_text(row[1])
        row[1].alignment = styles.TOP_WRAP
        for i in MONEY_COLUMNS:
            row[i - 1].number_format = styles.CURRENCY_FORMAT

    ws.freeze_panes = "A2"
    ws.print_title_rows = "1:1"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
