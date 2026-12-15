"""Bank-independent data model.

Every parser turns its bank's export into these types, and everything downstream
(balances, spreadsheets, charts) only ever works with them. Money is always a
Decimal so that sums are exact to the cent.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class Account:
    bank: str  # e.g. "ASB"
    bank_code: str  # NZ account number parts: 12-3456-0000001-50
    branch: str
    number: str  # account base number and suffix, e.g. "0000001-50"
    name: str = ""  # nickname from the export, e.g. "Everyday1"

    @property
    def full_number(self) -> str:
        return f"{self.bank_code}-{self.branch}-{self.number}"

    @property
    def label(self) -> str:
        """Short human-readable label, e.g. "0000001-50 (Everyday1)"."""
        return f"{self.number} ({self.name})" if self.name else self.number


@dataclass(frozen=True)
class Transaction:
    date: date
    amount: Decimal  # negative = money out, positive = money in
    payee: str
    memo: str = ""
    type: str = ""  # bank's transaction type code, e.g. "EFTPOS"
    reference: str = ""  # cheque number or similar
    bank_id: str = ""  # identifier the bank assigns, if any (ASB: "Unique Id")
    source_line: int = field(default=0, compare=False)  # line in the source file, for error messages

    @property
    def description(self) -> str:
        """Payee with the memo on a second line, as printed on a bank statement."""
        return f"{self.payee}\n{self.memo}" if self.memo else self.payee


@dataclass(frozen=True)
class Statement:
    """One export file: one account over one period."""

    account: Account
    start: date
    end: date
    closing_balance: Decimal  # ledger balance at the end of the period
    transactions: tuple[Transaction, ...]
    available_balance: Decimal | None = None
    created: datetime | None = None
    source_name: str = ""  # file name only (no folders), for messages
