"""Errors carrying messages that are safe and useful to show to the user."""


class StatementError(Exception):
    """Base class for problems the user can understand and act on."""


class StatementFormatError(StatementError):
    """A file isn't in a format we recognise, or a line in it can't be read."""

    def __init__(self, source_name: str, message: str, line: int | None = None):
        self.source_name = source_name
        self.line = line
        where = f"{source_name}, line {line}" if line else source_name
        super().__init__(f"{where}: {message}")
