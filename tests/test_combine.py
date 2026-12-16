from datetime import date, timedelta
from decimal import Decimal

from conftest import ACCOUNT, statement, tx
from hypothesis import given, settings
from hypothesis import strategies as st

from statement_generator import ledger
from statement_generator.combine import combine, in_date_order
from statement_generator.model import Account

OTHER = Account("ASB", "12", "1234", "0000002-51", "Savings")


# --- ordering ---

def test_oldest_first_is_unchanged():
    ts = [tx(1, -1, "A"), tx(2, -1, "B"), tx(3, -1, "C")]
    assert in_date_order(ts) == ts


def test_newest_first_is_flipped():
    ts = [tx(3, -1, "C"), tx(2, -1, "B"), tx(1, -1, "A")]
    assert [t.payee for t in in_date_order(ts)] == ["A", "B", "C"]


def test_newest_first_keeps_real_same_day_order():
    # Newest-first files list a day's last transaction first
    ts = [tx(2, -1, "D2 second"), tx(2, -1, "D2 first"), tx(1, -1, "D1")]
    assert [t.payee for t in in_date_order(ts)] == ["D1", "D2 first", "D2 second"]


def test_jumbled_dates_are_sorted_keeping_same_day_order():
    ts = [tx(1, -1, "A"), tx(5, -1, "E"), tx(3, -1, "C1"), tx(3, -1, "C2"), tx(9, -1, "I")]
    assert [t.payee for t in in_date_order(ts)] == ["A", "C1", "C2", "E", "I"]


def test_single_statement_is_sorted():
    s = statement([tx(3, -3), tx(1, -1)], closing=10)
    [merged], notices = combine([s])
    assert [t.date.day for t in merged.transactions] == [1, 3]
    assert notices == []


# --- merging ---

def july_and_august():
    july = statement([tx(1, -10, bank_id="a"), tx(20, 5, bank_id="b")], closing=95,
                     source="july.csv")
    august = statement([tx(date(2025, 8, 3), -20, bank_id="c")], closing=75,
                       start=date(2025, 8, 1), end=date(2025, 8, 31), source="aug.csv")
    return july, august


def test_consecutive_months_merge_into_one_statement():
    july, august = july_and_august()
    [merged], notices = combine([august, july])
    assert merged.start == date(2025, 7, 1)
    assert merged.end == date(2025, 8, 31)
    assert merged.closing_balance == Decimal(75)
    assert [t.bank_id for t in merged.transactions] == ["a", "b", "c"]
    assert ledger.opening_balance(merged) == Decimal(100)
    assert merged.source_name == "july.csv, aug.csv"
    assert notices == []


def test_different_accounts_stay_separate():
    july, _ = july_and_august()
    other = statement([tx(2, -1)], closing=0, account=OTHER, source="savings.csv")
    merged, notices = combine([july, other])
    assert [s.account for s in merged] == [ACCOUNT, OTHER]


def test_same_file_twice_is_deduplicated():
    july, _ = july_and_august()
    [merged], notices = combine([july, july])
    assert len(merged.transactions) == 2
    assert any("2 transaction(s) appeared in more than one file" in n.message for n in notices)


def test_overlapping_periods_are_deduplicated():
    first = statement([tx(1, -10, bank_id="a"), tx(15, -5, bank_id="b")], closing=85,
                      end=date(2025, 7, 15), source="first.csv")
    second = statement([tx(15, -5, bank_id="b"), tx(20, 30, bank_id="c")], closing=115,
                       start=date(2025, 7, 10), source="second.csv")
    [merged], notices = combine([first, second])
    assert [t.bank_id for t in merged.transactions] == ["a", "b", "c"]
    assert ledger.opening_balance(merged) == Decimal(100)
    assert [n.message for n in notices] == ["1 transaction(s) appeared in more than one file and were only included once."]


def test_without_bank_ids_details_are_used():
    first = statement([tx(1, -4.5, "CAFE"), tx(1, -4.5, "CAFE")], closing=91, end=date(2025, 7, 15))
    second = statement([tx(1, -4.5, "CAFE"), tx(1, -4.5, "CAFE"), tx(20, -1, "CAFE")], closing=90)
    [merged], _ = combine([first, second])
    # The two identical coffees on the 1st are both real, and each appears in both files
    assert [t.date.day for t in merged.transactions] == [1, 1, 20]


def test_repeated_bank_id_within_one_file_is_kept():
    s = statement([tx(1, -1, bank_id="x"), tx(1, -1, bank_id="x")], closing=0)
    [merged], _ = combine([s])
    assert len(merged.transactions) == 2


def test_conflicting_duplicate_is_reported():
    first = statement([tx(1, -10, bank_id="a")], closing=90, end=date(2025, 7, 15), source="first.csv")
    second = statement([tx(1, -12, bank_id="a")], closing=90, start=date(2025, 7, 1), source="second.csv")
    _, notices = combine([first, second])
    assert any("is different in another file" in n.message for n in notices)


def test_gap_between_statements_is_reported():
    july, august = july_and_august()
    september = statement([tx(date(2025, 9, 20), -5, bank_id="d")], closing=70,
                          start=date(2025, 9, 15), end=date(2025, 9, 30), source="sep.csv")
    _, notices = combine([july, september, august])
    assert [n.message for n in notices if "covers" in n.message] == [
        "no statement covers 01/09/2025 to 14/09/2025, so balances before then may be wrong."]


def test_closing_balances_that_dont_line_up_are_reported():
    july, august = july_and_august()
    wrong_july = statement(july.transactions, closing=999, source="july.csv")
    _, notices = combine([wrong_july, august])
    assert [str(n) for n in notices] == [
        "july.csv: closing balance $999.00 doesn't match the other statements ($95.00) - a statement may be missing."]


def test_balance_not_as_of_end_date_is_not_reconciled():
    # That file's own balance isn't for its end date, so it can't be compared (checks.py warns instead)
    july, august = july_and_august()
    early_july = statement(july.transactions, closing=999, source="july.csv", balance_date=date(2025, 7, 20))
    _, notices = combine([early_july, august])
    assert notices == []


def test_missing_statement_shows_up_as_mismatch():
    july, august = july_and_august()
    october = statement([tx(date(2025, 10, 2), -5, bank_id="z")], closing=60,
                        start=date(2025, 10, 1), end=date(2025, 10, 31), source="oct.csv")
    # September is missing (balance went 75 -> 65 in it), so August's closing no longer lines up
    _, notices = combine([july, august, october])
    assert any(n.source == "aug.csv" and "doesn't match" in n.message for n in notices)
    assert any("no statement covers 01/09/2025 to 30/09/2025" in n.message for n in notices)


# --- property: splitting a statement into overlapping files and merging gives the original back ---

amounts = st.integers(min_value=-500_000, max_value=500_000).map(lambda c: Decimal(c) / 100)


@settings(max_examples=150, deadline=None)
@given(data=st.data(), amount_list=st.lists(amounts, min_size=1, max_size=60),
       opening=amounts, n_files=st.integers(min_value=1, max_value=5))
def test_merging_split_statements_gives_the_whole(data, amount_list, opening, n_files):
    start = date(2025, 1, 1)
    day_offsets = sorted(data.draw(st.lists(st.integers(0, 120), min_size=len(amount_list),
                                            max_size=len(amount_list))))
    whole = [tx(start + timedelta(days=d), a, payee=f"P{i}", bank_id=str(i))
             for i, (d, a) in enumerate(zip(day_offsets, amount_list))]
    end = start + timedelta(days=120)

    # Random overlapping windows that together cover the whole period
    cuts = sorted(data.draw(st.lists(st.integers(1, 119), min_size=n_files - 1, max_size=n_files - 1)))
    bounds = [0] + cuts + [121]
    files = []
    for i in range(n_files):
        lo = max(0, bounds[i] - data.draw(st.integers(0, 10)))
        hi = bounds[i + 1] - 1
        s, e = start + timedelta(days=lo), start + timedelta(days=hi)
        part = [t for t in whole if s <= t.date <= e]
        closing = opening + sum((t.amount for t in whole if t.date <= e), Decimal(0))
        files.append(statement(part, closing, start=s, end=e, source=f"f{i}.csv"))

    shuffled = data.draw(st.permutations(files))
    [merged], notices = combine(list(shuffled))

    assert list(merged.transactions) == whole
    assert merged.start == start and merged.end == end
    assert ledger.opening_balance(merged) == opening
    assert not [n for n in notices if "doesn't match" in n.message or "covers" in n.message]
