from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from statement_generator.model import Account, Statement, Transaction

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = sorted((ROOT / "samples").glob("asb_*.csv"))
GOLDEN = Path(__file__).resolve().parent / "golden"

ACCOUNT = Account("ASB", "12", "1234", "0000001-50", "Everyday1")


@pytest.fixture
def sample_paths():
    assert SAMPLES, "sample statements missing"
    return SAMPLES


def tx(day, amount, payee="SHOP", memo="", bank_id="", **kw):
    # day can be a date or a day number in July 2025
    when = day if isinstance(day, date) else date(2025, 7, day)
    return Transaction(date=when, amount=Decimal(str(amount)), payee=payee, memo=memo, bank_id=bank_id, **kw)


def statement(transactions, closing, start=date(2025, 7, 1), end=date(2025, 7, 31), account=ACCOUNT,
              source="test.csv", balance_date="end"):
    return Statement(account=account, start=start, end=end, closing_balance=Decimal(str(closing)),
                     transactions=tuple(transactions), source_name=source,
                     balance_date=end if balance_date == "end" else balance_date)


def asb_csv(transactions, closing, start=date(2025, 7, 1), end=date(2025, 7, 31),
            account="Account 0000001-50 (Everyday1)", balance_date=None, newline="\n"):
    # Text of an ASB export - transactions are (date, amount, payee, memo, unique id)
    as_of = (balance_date or end).strftime("%Y%m%d")
    lines = [
        "Created date / time : 31 July 2025 / 14:05:51",
        f"Bank 12; Branch 1234; {account}",
        f"From date {start:%Y%m%d}",
        f"To date {end:%Y%m%d}",
        f"Avail Bal : {closing} as of {as_of}",
        f"Ledger Balance : {closing} as of {as_of}",
        "Date,Unique Id,Tran Type,Cheque Number,Payee,Memo,Amount",
        "",
    ]
    for when, amount, payee, memo, unique_id in transactions:
        payee = payee.replace('"', '""')
        memo = memo.replace('"', '""')
        lines.append(f'{when:%Y/%m/%d},{unique_id},EFTPOS,,"{payee}","{memo}",{amount}')
    return newline.join(lines) + newline


def days(start, n):
    return [start + timedelta(days=i) for i in range(n)]
