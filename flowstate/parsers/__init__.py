# Each bank has its own parser module - parse_file works out which one to use

from pathlib import Path

from flowstate.errors import StatementFormatError
from flowstate.model import Statement
from flowstate.parsers import asb

# (detector, parser) for each supported bank
_PARSERS = [
    (asb.looks_like_asb, asb.parse_text),
]


def parse_file(path: str | Path) -> Statement:
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as e:
        raise StatementFormatError(path.name, f"couldn't open the file ({e.strerror or e}).") from None
    return parse_bytes(data, path.name)


def parse_bytes(data: bytes, name: str) -> Statement:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise StatementFormatError(name, "this isn't a text/CSV file.") from None

    first_lines = text.splitlines()[:20]
    for detect, parse in _PARSERS:
        if detect(first_lines):
            return parse(text, name)
    raise StatementFormatError(name, "this isn't a bank export format we recognise (currently: ASB account CSV).")
