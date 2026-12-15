from dataclasses import dataclass
from datetime import date
from pathlib import Path

from statement_generator.checks import check_statement
from statement_generator.combine import combine
from statement_generator.errors import OutputExistsError, StatementError
from statement_generator.excel import write_workbook
from statement_generator.model import Notice, Statement
from statement_generator.parsers import parse_file

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass
class Result:
    path: Path
    statements: list[Statement]
    notices: list[Notice]


def date_text(d: date) -> str:
    # e.g. 01 Jul 2025 - month names hardcoded so it doesn't depend on the system language
    return f"{d.day:02d} {_MONTHS[d.month - 1]} {d.year}"


def default_filename(statements: list[Statement]) -> str:
    start = min(s.start for s in statements)
    end = max(s.end for s in statements)
    return f"{date_text(start)} to {date_text(end)} Financial Statement.xlsx"


def convert_files(paths: list[str | Path], output_dir: str | Path, overwrite: bool = False) -> Result:
    if not paths:
        raise StatementError("No files were selected.")

    # Read everything before writing anything, so a bad file means no half-made workbook
    parsed = [parse_file(path) for path in paths]
    notices = [n for s in parsed for n in check_statement(s)]
    statements, merge_notices = combine(parsed)

    path = Path(output_dir) / default_filename(statements)
    if path.exists() and not overwrite:
        raise OutputExistsError(path)
    try:
        write_workbook(statements, path)
    except PermissionError:
        raise StatementError(f"Couldn't save \"{path.name}\". If it's open in Excel, close it and try again.") from None
    except OSError as e:
        raise StatementError(f"Couldn't save \"{path.name}\": {e.strerror or e}") from None

    return Result(path, statements, notices + merge_notices)
