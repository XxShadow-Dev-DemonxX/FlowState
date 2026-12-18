from decimal import Decimal

from conftest import ACCOUNT, statement, tx
from openpyxl import load_workbook

from statement_generator import ledger, summary
from statement_generator.excel import write_workbook
from statement_generator.model import Account
from statement_generator.transfers import leave_out, own_transfers

SAVINGS = Account("ASB", "12", "1234", "0000001-00", "Savings")
TO_SAVINGS, FROM_EVERYDAY = "TO 12-1234- 0000001-00", "EX 12-1234- 0000001-50"


def everyday(*txs):
    return statement(txs, closing=100)


def savings(*txs):
    return statement(txs, closing=500, account=SAVINGS)


def test_matching_transfer_is_found():
    a = everyday(tx(3, -50, "MB TRANSFER", TO_SAVINGS), tx(4, -5))
    b = savings(tx(3, 50, "MB TRANSFER", FROM_EVERYDAY))
    assert own_transfers([a, b]) == [(a.transactions[0], b.transactions[0])]


def test_one_side_naming_the_other_account_is_enough():
    # People can replace the memo with their own note
    assert len(own_transfers([everyday(tx(3, -50, memo="rent money")), savings(tx(3, 50, memo=FROM_EVERYDAY))])) == 1


def test_lookalikes_are_not_transfers():
    out = tx(3, -50, "MB TRANSFER", TO_SAVINGS)
    assert own_transfers([everyday(tx(3, -50)), savings(tx(3, 50))]) == []  # neither names the other
    assert own_transfers([everyday(out), savings(tx(4, 50, memo=FROM_EVERYDAY))]) == []  # different day
    assert own_transfers([everyday(out), savings(tx(3, 49, memo=FROM_EVERYDAY))]) == []  # different amount
    assert own_transfers([everyday(out, tx(3, 50, memo=TO_SAVINGS))]) == []  # same account
    assert own_transfers([everyday(out)]) == []  # other account wasn't loaded


def test_identical_transfers_pair_up_once_each():
    out, into = tx(3, -50, "T", TO_SAVINGS), tx(3, 50, "T", FROM_EVERYDAY)
    a = everyday(out, tx(3, -50, "T", TO_SAVINGS))
    assert len(own_transfers([a, savings(into)])) == 1
    pairs = own_transfers([a, savings(into, tx(3, 50, "T", FROM_EVERYDAY))])
    assert len(pairs) == 2
    assert all(not s.transactions for s in leave_out([a, savings()], pairs))


def test_combined_totals_still_balance():
    a = everyday(tx(3, -50, "T", TO_SAVINGS), tx(4, -5))
    b = savings(tx(3, 50, "T", FROM_EVERYDAY), tx(9, 20))
    total = summary.combined_totals([summary.account_totals(s) for s in (a, b)], Decimal(50))
    assert (total.money_in, total.money_out) == (20, 5)
    assert total.opening + total.net == total.closing


def test_summary_sheet_leaves_transfers_out(tmp_path):
    a = everyday(tx(3, -50, "T", TO_SAVINGS), tx(4, -5))
    b = savings(tx(3, 50, "T", FROM_EVERYDAY), tx(9, 20))
    ws = load_workbook(write_workbook([a, b], tmp_path / "out.xlsx"))["Summary"]
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    assert rows[4][:4] == [ACCOUNT.label, float(ledger.opening_balance(a)), 0, 55]  # accounts still show theirs
    assert rows[6][0] == "All accounts" and rows[6][2:4] == [20, 5]
    assert rows[7][0].startswith("$50.00 moved between these accounts is left out")
    header = next(i for i, r in enumerate(rows) if r[0] == "Week Starting")
    assert sum(r[1] for r in rows[header + 1:] if r[0]) == 20
    assert sum(r[2] for r in rows[header + 1:] if r[0]) == 5
