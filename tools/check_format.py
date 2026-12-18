# Shows the layout of bank export files without any private details (amounts, payees,
# account numbers), so the output is safe to share
#
#   python tools/check_format.py path/to/export.csv [more files...]

import codecs
import csv
import io
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def describe_text(text):
    # Swap digits and letters for placeholders, e.g. "2025/07/01" -> "9999/99/99"
    return re.sub(r"[A-Za-z]", "a", re.sub(r"\d", "9", text))


def describe_amount(text):
    # Like describe_text but hides how big the number is, e.g. "-1,234.50" -> "-9,9.99"
    shape = re.sub(r"9+(?=[,.])", "9", describe_text(text))
    return re.sub(r"9+", "9", shape) if re.fullmatch(r"[-+]?9+", shape) else shape


def check(path):
    raw = path.read_bytes()
    print(f"== {path.name}")
    bom = "yes" if raw.startswith(codecs.BOM_UTF8) else "no"
    print(f"size: {len(raw)} bytes, BOM: {bom}")
    crlf, lf = raw.count(b"\r\n"), raw.count(b"\n") - raw.count(b"\r\n")
    print(f"line endings: {'CRLF' if crlf and not lf else 'LF' if lf and not crlf else f'mixed ({crlf} CRLF, {lf} LF)'}")

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        print("encoding: NOT utf-8")
        text = raw.decode("cp1252", errors="replace")
    lines = text.splitlines()

    header_at = next((i for i, line in enumerate(lines) if line.startswith("Date,")), None)
    print("header lines:")
    for line in lines[:header_at if header_at is not None else 10]:
        label = re.split(r"[:\d]", line, maxsplit=1)[0].strip() or "(blank)"
        shown = describe_amount(line) if "Bal" in label else describe_text(line)
        print(f"  {label!r:28} -> {shown}")

    # Each balance separately - only the ledger balance needs to match the To date
    to_date = re.search(r"^To date (\d{8})", text, re.M)
    for label in ("Avail Bal", "Ledger Balance"):
        as_of = re.search(rf"^{label}\b.* as of (\d{{8}})", text, re.M)
        if as_of and to_date:
            print(f"{label} 'as of' date equals To date: {as_of.group(1) == to_date.group(1)}")

    if header_at is None:
        print("table: no line starting with 'Date,' found")
        return
    print(f"table header (line {header_at + 1}): {lines[header_at]}")

    rows = list(csv.reader(io.StringIO("\n".join(lines[header_at:]))))
    columns = rows[0]
    body = [r for r in rows[1:] if any(c.strip() for c in r)]
    print(f"rows: {len(body)} (+{len(rows) - 1 - len(body)} blank), columns per row: {dict(Counter(len(r) for r in body))}")
    col = {name: i for i, name in enumerate(columns)}

    def values(name):
        return [r[col[name]].strip() for r in body if name in col and len(r) > col[name]]

    dates = values("Date")
    print(f"date formats: {dict(Counter(describe_text(d) for d in dates))}")
    parsed = []
    for d in dates:
        for date_format in ("%Y/%m/%d", "%m/%d/%y"):
            try:
                parsed.append(datetime.strptime(d, date_format))
                break
            except ValueError:
                pass
    if len(set(parsed)) > 1:
        ascending = all(a <= b for a, b in zip(parsed, parsed[1:]))
        descending = all(a >= b for a, b in zip(parsed, parsed[1:]))
        print(f"date order: {'oldest first' if ascending else 'newest first' if descending else 'mixed'}")
        print(f"days covered: {len(set(parsed))}, same-day groups: {sum(1 for n in Counter(parsed).values() if n > 1)}")

    amounts = values("Amount")
    print(f"amount formats: {dict(Counter(describe_amount(a) for a in amounts).most_common(6))}")
    print(f"amounts with commas: {sum(',' in a for a in amounts)}, with '+': {sum('+' in a for a in amounts)}, "
          f"zero: {sum(a.lstrip('+-') in ('0', '0.00', '0.0') for a in amounts)}")

    ids = values("Unique Id")
    if ids:
        print(f"unique ids: {len(set(ids))} distinct of {len(ids)}, empty: {ids.count('')}, "
              f"formats: {dict(Counter(describe_text(i) for i in ids).most_common(3))}")
        id_dates = [i[:8] for i in ids if re.fullmatch(r"\d{10,}", i)]
        if id_dates and len(id_dates) == len(dates):
            matches = sum(i == d.replace("/", "") for i, d in zip(id_dates, dates))
            print(f"unique id starts with the transaction date: {matches} of {len(ids)}")

    print(f"tran types: {dict(Counter(values('Tran Type')))}")
    print(f"cheque numbers filled: {sum(bool(v) for v in values('Cheque Number'))}, "
          f"memos empty: {sum(not v for v in values('Memo'))}, payees empty: {sum(not v for v in values('Payee'))}")

    try:
        from statement_generator.parsers import parse_file
        parse_file(path)
        print("parser: OK")
    except Exception as e:  # report where, not what - the message can contain values from the file
        print(f"parser: FAILED ({type(e).__name__}, line {getattr(e, 'line', '?')})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python tools/check_format.py export.csv [...]")
        sys.exit(1)
    for arg in sys.argv[1:]:
        check(Path(arg))
        print()
