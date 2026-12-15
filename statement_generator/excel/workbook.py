"""Assemble the output workbook."""

from pathlib import Path

from openpyxl import Workbook

from statement_generator.excel.statement_sheet import write_statement_sheet
from statement_generator.model import Statement


def write_workbook(statements: list[Statement], path: str | Path) -> Path:
    path = Path(path)
    wb = Workbook()
    wb.remove(wb.active)
    for statement in statements:
        write_statement_sheet(wb.create_sheet(statement.account.label), statement)
    wb.save(path)
    return path
