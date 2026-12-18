# Every bank's parser converts its export into these types.
# Money is kept as Decimal so totals are exact.

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class Account:
    bank: str
    bank_code: str  # account number parts, e.g. 12-3456-0000001-50
    branch: str
    number: str
    name: str = ""  # account nickname, e.g. Everyday1

    @property
    def full_number(self) -> str:
        return f"{self.bank_code}-{self.branch}-{self.number}"

    @property
    def label(self) -> str:
        # e.g. 0000001-50 (Everyday1)
        return f"{self.number} ({self.name})" if self.name else self.number


@dataclass(frozen=True)
class Transaction:
    date: date
    amount: Decimal  # negative for money out
    payee: str
    memo: str = ""
    type: str = ""  # e.g. EFTPOS
    reference: str = ""  # cheque number
    bank_id: str = ""  # ASB's "Unique Id", for spotting duplicates
    source_line: int = field(default=0, compare=False)  # for error messages

    @property
    def description(self) -> str:
        # Payee, with the memo on the line below if there is one
        return f"{self.payee}\n{self.memo}" if self.memo else self.payee


@dataclass(frozen=True)
class Statement:
    # One account over a set period - usually a single export file, or several merged together
    account: Account
    start: date
    end: date
    closing_balance: Decimal  # ledger balance at end of period
    transactions: tuple[Transaction, ...]
    available_balance: Decimal | None = None
    created: datetime | None = None
    source_name: str = ""  # file name only, for messages
    balance_date: date | None = None  # date the closing balance is "as of", if the export says
    opening_balance: Decimal | None = None  # only if the export says, for checking our own sums


@dataclass(frozen=True)
class Notice:
    # Something the user should know about, but that doesn't stop the export
    source: str
    message: str

    def __str__(self) -> str:
        return f"{self.source}: {self.message}"
