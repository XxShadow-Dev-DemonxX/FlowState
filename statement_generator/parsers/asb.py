# Parser for ASB everyday/savings account CSV exports, which look like:
#
#   Created date / time : 31 July 2025 / 14:05:51
#   Bank 12; Branch 1234; Account 0000001-50 (Everyday1)
#   From date 20250701
#   To date 20250731
#   Avail Bal : 245.67 as of 20250731
#   Ledger Balance : 245.67 as of 20250731
#   Date,Unique Id,Tran Type,Cheque Number,Payee,Memo,Amount
#
#   2025/07/01,2025070101,EFTPOS,,"CITY CARPARK WELLINGTON","EFTPOS",-12.00

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from statement_generator.errors import StatementFormatError
from statement_generator.model import Account, Statement, Transaction

BANK_NAME = "ASB"
TABLE_HEADER = ["Date", "Unique Id", "Tran Type", "Cheque Number", "Payee", "Memo", "Amount"]

_ACCOUNT_LINE = re.compile(r"^Bank\s+(\d+);\s*Branch\s+(\d+);\s*Account\s+(\S+)(?:\s+\((.*)\))?\s*$")
_BALANCE_LINE = re.compile(r"^[^:]*:\s*(-?[\d,]+(?:\.\d+)?)(?:\s+as of\s+(\d{8}))?")
_MONTHS = {name: i for i, name in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}


def looks_like_asb(first_lines: list[str]) -> bool:
    # Quick check of the first few lines
    return any(line.startswith("Bank ") and "; Branch " in line for line in first_lines) and any(
        line.startswith("Date,Unique Id,") for line in first_lines
    )


def parse_text(text: str, source_name: str = "statement") -> Statement:
    lines = text.splitlines()

    def fail(message: str, line: int | None = None):
        raise StatementFormatError(source_name, message, line)

    try:
        header_index = next(i for i, line in enumerate(lines) if line.startswith("Date,Unique Id"))
    except StopIteration:
        fail("this doesn't look like an ASB account export (no transaction table header found).")

    meta = _parse_metadata(lines[:header_index], fail)
    transactions = _parse_transactions(lines, header_index, fail)

    return Statement(
        account=meta["account"],
        start=meta["start"],
        end=meta["end"],
        closing_balance=meta["ledger"][0],
        balance_date=meta["ledger"][1],
        available_balance=meta["available"][0] if "available" in meta else None,
        created=meta.get("created"),
        transactions=tuple(transactions),
        source_name=source_name,
    )


def _parse_metadata(header_lines: list[str], fail) -> dict:
    meta: dict = {}
    for number, line in enumerate(header_lines, start=1):
        line = line.strip()
        if line.startswith("Created date / time"):
            meta["created"] = _parse_created(line)
        elif line.startswith("Bank"):
            m = _ACCOUNT_LINE.match(line)
            if not m:
                fail("couldn't read the account details.", number)
            bank_code, branch, account_number, name = m.groups()
            meta["account"] = Account(BANK_NAME, bank_code, branch, account_number, (name or "").strip())
        elif line.startswith("From date"):
            meta["start"] = _parse_compact_date(line.split()[-1], fail, number)
        elif line.startswith("To date"):
            meta["end"] = _parse_compact_date(line.split()[-1], fail, number)
        elif line.startswith("Avail Bal"):
            meta["available"] = _parse_balance(line, fail, number)
        elif line.startswith("Ledger Balance"):
            meta["ledger"] = _parse_balance(line, fail, number)

    for key, label in (("account", "account details"), ("start", "'From date'"),
                       ("end", "'To date'"), ("ledger", "'Ledger Balance'")):
        if key not in meta:
            fail(f"the {label} line is missing from the top of the file.")
    return meta


def _parse_transactions(lines: list[str], header_index: int, fail) -> list[Transaction]:
    # Rejoined so the csv reader sees line breaks inside quoted fields
    rows = csv.reader(io.StringIO("\n".join(lines[header_index:])))
    header = next(rows)
    if [h.strip() for h in header] != TABLE_HEADER:
        fail("the transaction table has unexpected columns.", header_index + 1)

    transactions = []
    previous_end = rows.line_num
    for row in rows:
        number = header_index + previous_end + 1  # line the row starts on
        previous_end = rows.line_num
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(TABLE_HEADER):
            fail(f"expected {len(TABLE_HEADER)} columns but found {len(row)}.", number)
        when, bank_id, tran_type, reference, payee, memo, amount = (cell.strip() for cell in row)
        try:
            parsed_date = datetime.strptime(when, "%Y/%m/%d").date()
        except ValueError:
            fail(f"'{when}' isn't a valid date.", number)
        try:
            parsed_amount = Decimal(amount.replace(",", ""))
        except InvalidOperation:
            fail(f"'{amount}' isn't a valid amount.", number)
        if not parsed_amount.is_finite():
            fail(f"'{amount}' isn't a valid amount.", number)
        transactions.append(Transaction(
            date=parsed_date, amount=parsed_amount, payee=payee, memo=memo,
            type=tran_type, reference=reference, bank_id=bank_id, source_line=number,
        ))
    return transactions


def _parse_compact_date(text: str, fail, line: int) -> date:
    try:
        return datetime.strptime(text, "%Y%m%d").date()
    except ValueError:
        fail(f"'{text}' isn't a valid date.", line)


def _parse_balance(line: str, fail, number: int) -> tuple[Decimal, date | None]:
    # e.g. 'Ledger Balance : 245.67 as of 20250731'
    m = _BALANCE_LINE.match(line)
    if not m:
        fail("couldn't read the balance.", number)
    as_of = _parse_compact_date(m.group(2), fail, number) if m.group(2) else None
    return Decimal(m.group(1).replace(",", "")), as_of


def _parse_created(line: str) -> datetime | None:
    # e.g. 'Created date / time : 31 July 2025 / 14:05:51' - not used for anything yet
    m = re.search(r":\s*(\d{1,2}) (\w+) (\d{4}) / (\d{1,2}):(\d{2}):(\d{2})", line)
    if not m or m.group(2) not in _MONTHS:
        return None
    day, month, year, hh, mm, ss = m.groups()
    try:
        return datetime(int(year), _MONTHS[month], int(day), int(hh), int(mm), int(ss))
    except ValueError:
        return None
