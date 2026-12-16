from datetime import date, timedelta
from decimal import Decimal

from conftest import asb_csv
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from openpyxl import load_workbook

from statement_generator.convert import convert_files

text = st.text(alphabet=st.characters(blacklist_categories=("Cs", "Cc")), max_size=30)
amounts = st.integers(min_value=-10_000_000, max_value=10_000_000).map(lambda c: Decimal(c) / 100)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(rows=st.lists(st.tuples(st.integers(0, 30), amounts, text, text), max_size=40),
       closing=amounts, newest_first=st.booleans(), newline=st.sampled_from(["\n", "\r\n"]))
def test_any_export_converts_and_balances(tmp_path_factory, rows, closing, newest_first, newline):
    start = date(2025, 7, 1)
    rows = sorted(rows, key=lambda r: r[0])
    txs = [(start + timedelta(days=d), f"{a:.2f}", payee, memo, str(i)) for i, (d, a, payee, memo) in enumerate(rows)]
    if newest_first:
        txs.reverse()

    folder = tmp_path_factory.mktemp("e2e")
    path = folder / "in.csv"
    path.write_text(asb_csv(txs, f"{closing:.2f}", newline=newline), encoding="utf-8", newline="")
    result = convert_files([path], folder)

    ws = load_workbook(result.path).worksheets[1]
    body = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    assert len(body) == len(rows) + 2
    opening, closing_row = body[0][4], body[-1]
    money_in = sum(r[3] or 0 for r in body[1:-1])
    money_out = sum(r[2] or 0 for r in body[1:-1])
    assert round(opening + money_in - money_out, 2) == round(float(closing), 2)
    assert closing_row[4] == float(closing)
    # Compared per day - a newest-first file that's all on one day can't be told apart
    def by_day(pairs):
        days = {}
        for when, description in pairs:
            days.setdefault(when, []).append(description or "")
        return {d: sorted(v) for d, v in days.items()}

    expected = by_day((when.isoformat(), f"{payee.strip()}\n{memo.strip()}" if memo.strip() else payee.strip())
                      for when, _, payee, memo, _ in txs)
    actual = by_day((row[0].date().isoformat(), row[1]) for row in body[1:-1])
    assert actual == expected
