"""The conversion pipeline: export files in, one workbook out.

Nothing here is stored anywhere except the workbook the user asked for.
"""

from pathlib import Path

from statement_generator.excel import write_workbook
from statement_generator.excel.statement_sheet import date_text
from statement_generator.model import Statement
from statement_generator.parsers import parse_file


def default_filename(statements: list[Statement]) -> str:
    first = statements[0]
    return f"{date_text(first.start)} to {date_text(first.end)} Financial Statement.xlsx"


def convert_files(paths: list[str | Path], output_dir: str | Path) -> Path:
    """Parse every file, then write one workbook into output_dir. Returns the workbook's path."""
    statements = [parse_file(path) for path in paths]
    return write_workbook(statements, Path(output_dir) / default_filename(statements))
