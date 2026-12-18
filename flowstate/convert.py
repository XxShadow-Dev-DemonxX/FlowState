from dataclasses import dataclass
from pathlib import Path

from flowstate.checks import check_statement
from flowstate.combine import combine
from flowstate.dates import date_text
from flowstate.errors import OutputExistsError, StatementError
from flowstate.excel import write_workbook
from flowstate.model import Notice, Statement
from flowstate.parsers import parse_file


@dataclass
class Result:
    path: Path
    statements: list[Statement]
    notices: list[Notice]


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
    save_workbook(statements, path)
    return Result(path, statements, notices + merge_notices)


def save_workbook(statements: list[Statement], path: Path) -> None:
    try:
        write_workbook(statements, path)
    except PermissionError:
        raise StatementError(f"Couldn't save \"{path.name}\". If it's open in Excel, close it and try again.") from None
    except OSError as e:
        raise StatementError(f"Couldn't save \"{path.name}\": {e.strerror or e}") from None
