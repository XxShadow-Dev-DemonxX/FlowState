"""Bank export parsers. Each bank gets its own module; `parse_file` picks the right one."""

from pathlib import Path

from statement_generator.errors import StatementFormatError
from statement_generator.model import Statement
from statement_generator.parsers import asb

# (detector, parser) pairs, tried in order. Add other banks here.
_PARSERS = [
    (asb.looks_like_asb, asb.parse_text),
]


def parse_file(path: str | Path) -> Statement:
    path = Path(path)
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
    except UnicodeDecodeError:
        raise StatementFormatError(path.name, "this isn't a text/CSV file.") from None

    first_lines = text.splitlines()[:20]
    for detect, parse in _PARSERS:
        if detect(first_lines):
            return parse(text, path.name)
    raise StatementFormatError(path.name, "this isn't a bank export format we recognise (currently: ASB account CSV).")
