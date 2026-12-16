import os
import re
from pathlib import Path

from openpyxl import Workbook

from statement_generator.excel.statement_sheet import write_statement_sheet
from statement_generator.excel.summary_sheet import write_balances_sheet, write_summary_sheet
from statement_generator.model import Statement

SUMMARY_TITLE = "Summary"
BALANCES_TITLE = "Daily Balances"


def sheet_title(label: str, used: set[str]) -> str:
    # Excel sheet names: max 31 characters, none of []:*?/\ and unique (ignoring case)
    base = re.sub(r"[\[\]:*?/\\]", "-", label).strip("' ") or "Account"
    title, n = base[:31], 2
    while title.lower() in used:
        suffix = f" ({n})"
        title, n = base[:31 - len(suffix)] + suffix, n + 1
    used.add(title.lower())
    return title


def write_workbook(statements: list[Statement], path: str | Path) -> Path:
    path = Path(path)
    wb = Workbook()
    wb.remove(wb.active)
    # Summary first, the account sheets, then the data for the balance chart
    used = {SUMMARY_TITLE.lower(), BALANCES_TITLE.lower()}
    summary = wb.create_sheet(SUMMARY_TITLE)
    for statement in statements:
        write_statement_sheet(wb.create_sheet(sheet_title(statement.account.label, used)), statement)
    balances = wb.create_sheet(BALANCES_TITLE)
    write_balances_sheet(balances, statements)
    write_summary_sheet(summary, statements, balances)

    # Save next to the target first so a failed save never leaves a half-written file
    temp = path.with_name(f"~{path.stem}.tmp")
    try:
        wb.save(temp)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return path
