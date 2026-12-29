# Sanity checks on a single statement - these warn rather than stop the export

from flowstate import ledger
from flowstate.model import Notice, Statement


def check_statement(s: Statement) -> list[Notice]:
    notices = []
    if s.end < s.start:
        notices.append(Notice(s.source_name, "the 'To date' is before the 'From date'."))

    outside = [t for t in s.transactions if not s.start <= t.date <= s.end]
    if outside:
        notices.append(Notice(s.source_name, f"{len(outside)} transaction(s) fall outside the statement period "
                                             f"{s.start:%d/%m/%Y} to {s.end:%d/%m/%Y}."))

    # Balances are worked out back from the closing balance, which only works if it's as of the end date
    if s.balance_date and s.balance_date != s.end:
        notices.append(Notice(s.source_name, f"the ledger balance is as of {s.balance_date:%d/%m/%Y}, not the statement "
                                             f"end date {s.end:%d/%m/%Y}, so the balance column may be wrong. "
                                             "Export it again as the CSV with a Balance column to fix this."))

    worked_out = ledger.opening_balance(s)
    if s.opening_balance is not None and s.opening_balance != worked_out:
        notices.append(Notice(s.source_name, f"the opening balance is ${s.opening_balance:,.2f} in the file but "
                                             f"${worked_out:,.2f} from adding up the transactions, so some may be missing."))

    if not s.transactions:
        notices.append(Notice(s.source_name, "no transactions in this statement."))
    elif len(s.transactions) > 1 and all(t.date == s.transactions[0].date for t in s.transactions):
        notices.append(Notice(s.source_name, "all transactions have the same date, so we kept them in file order. "
                                             "If the newest transaction comes first, running balances between "
                                             "transactions may be misleading. Totals and the closing balance "
                                             "are unaffected."))
    return notices
