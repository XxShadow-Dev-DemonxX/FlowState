class StatementError(Exception):
    # Errors with messages that can be shown straight to the user
    pass


class StatementFormatError(StatementError):
    # File isn't in a format we can read, or has a bad line

    def __init__(self, source_name: str, message: str, line: int | None = None):
        self.source_name = source_name
        self.line = line
        where = f"{source_name}, line {line}" if line else source_name
        super().__init__(f"{where}: {message}")


class OutputExistsError(StatementError):
    def __init__(self, path):
        self.path = path
        super().__init__(f"\"{path.name}\" already exists.")
