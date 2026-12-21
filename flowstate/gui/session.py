# What the window shows and does, without any window code so it can be tested.
# Everything goes to the page as plain lists and dicts, with money in cents

from collections import Counter
from decimal import Decimal
from pathlib import Path

from flowstate import summary, transfers
from flowstate.answers import Answers
from flowstate.categories import (
    Sorted,
    add_category,
    category_names,
    category_totals,
    delete_category,
    keep_guess,
    move,
    payee_name,
    payee_totals,
    questions,
    rename_category,
    single_key,
    sort_transactions,
    way,
)
from flowstate.checks import check_statement
from flowstate.combine import combine
from flowstate.convert import default_filename, save_workbook
from flowstate.dates import date_text
from flowstate.errors import StatementError
from flowstate.model import Notice, Statement
from flowstate.parsers import parse_bytes

UNDO_LIMIT = 50


def cents(amount: Decimal) -> int:
    return int((amount * 100).to_integral_value())


class Session:
    def __init__(self, answers: Answers):
        self.answers = answers
        self.files: dict[bytes, Statement] = {}
        self.statements: list[Statement] = []
        self.notices: list[Notice] = []
        self.items: list[Sorted] = []
        self.undo: list[tuple[str, tuple]] = []  # (what was done, the answers before it), newest last

    def _change(self, done: str, change, *args) -> None:
        # Makes a change to the saved answers that can be undone
        before = self.answers.copy()
        change(*args)
        self.undo = [*self.undo[-(UNDO_LIMIT - 1):], (done, before)]
        self._sort()

    def undo_last(self) -> None:
        if not self.undo:
            raise StatementError("There's nothing to undo.")
        self.answers.put_back(self.undo[-1][1])
        self.undo.pop()
        self._sort()

    def _name(self, w: str, category: str) -> str:
        return category_names(w, self.answers).get(category, category)

    def add_files(self, files: list[tuple[str, bytes]]) -> None:
        # All or nothing, so a bad file doesn't change what's already showing
        added = {data: parse_bytes(data, name) for name, data in files if data not in self.files}
        if files and self.files and not added:
            raise StatementError("Those files are already loaded.")
        loaded = {**self.files, **added}
        if not loaded:
            raise StatementError("No files were selected.")
        self.statements, merge_notices = combine(list(loaded.values()))
        self.files = loaded
        self.notices = [n for s in loaded.values() for n in check_statement(s)] + merge_notices
        self._sort()

    def start_again(self) -> None:
        self.files, self.statements, self.notices, self.items = {}, [], [], []

    def move(self, index: int, category: str, whole_payee: bool) -> None:
        item = self.items[index]
        what = payee_name(item.transaction) if whole_payee else "one transaction"
        self._change(f"moving {what} to {self._name(way(item.transaction), category)}",
                     move, item, category, self.answers, whole_payee)

    def keep_guess(self, index: int) -> None:
        item = self.items[index]
        self._change(f"keeping the guess for {payee_name(item.transaction)}", keep_guess, item, self.items, self.answers)

    def add_category(self, way: str, name: str) -> None:
        self._change(f"adding {' '.join(name.split())}", add_category, name, way, self.answers)

    def rename_category(self, way: str, category: str, name: str) -> None:
        self._change(f"renaming {self._name(way, category)}", rename_category, category, name, way, self.answers)

    def delete_category(self, way: str, category: str) -> None:
        self._change(f"deleting {self._name(way, category)}", delete_category, category, way, self.answers)

    def forget_answers(self) -> None:
        self._change("forgetting your answers", self.answers.clear)

    def save_excel(self, path: str | Path) -> None:
        save_workbook(self.statements, Path(path))

    def filename(self) -> str:
        return default_filename(self.statements)

    def _sort(self) -> None:
        self.items = sort_transactions(self.statements, self.answers)

    def view(self) -> dict:
        if not self.statements:
            return {"loaded": False}
        pairs = transfers.own_transfers(self.statements)
        own = {id(t) for pair in pairs for t in pair}
        moved = sum((into.amount for _, into in pairs), Decimal(0))
        totals = [summary.account_totals(s) for s in self.statements]
        position = {id(item): i for i, item in enumerate(self.items)}
        days = summary.daily_balances(self.statements)
        daily = {day: [0, 0] for day, _ in days}  # money in and out, without transfers between these accounts
        for item in self.items:
            t = item.transaction
            if id(t) not in own:
                daily[t.date][t.amount < 0] += abs(cents(t.amount))

        flows = [self._flow(summary.combined_totals(totals, moved),
                            [i for i in self.items if id(i.transaction) not in own])]
        flows += [self._flow(t, [i for i in self.items if i.account == s.account])
                  for t, s in zip(totals, self.statements)]

        first, last = summary.overall_range(self.statements)
        periods = {(s.start, s.end) for s in self.statements}
        return {
            "loaded": True,
            "period": f"{date_text(first)} to {date_text(last)}",
            "combined": flows[0],
            "accounts": flows[1:],
            "moved": cents(moved),
            "periods": [f"{s.account.label}: {date_text(s.start)} to {date_text(s.end)}" for s in self.statements]
            if len(periods) > 1 else [],
            "notices": [str(n) for n in self.notices],
            "balances": [[day.isoformat(), date_text(day), [None if b is None else cents(b) for b in values]]
                         for day, values in days],
            "daily": list(daily.values()),
            "transactions": [self._transaction(i, item, id(item.transaction) in own)
                             for i, item in enumerate(self.items)],
            "questions": [{
                "payee": q.payee, "way": q.way, "cents": cents(q.total), "count": len(q.items),
                "memo": q.items[0].transaction.memo, "index": position[id(q.items[0])],
            } for q in questions(self.items)],
            "categories": {w: self._categories(w) for w in ("in", "out")},
            "undo": self.undo[-1][0] if self.undo else "",
            "remembered": sum(map(len, self.answers.payees.values())) + len(self.answers.single),
        }

    def _categories(self, w: str) -> list[dict]:
        used = Counter(i.category for i in self.items if way(i.transaction) == w)
        return [{"id": c, "name": name, "count": used[c]} for c, name in category_names(w, self.answers).items()]

    def _flow(self, totals: summary.Totals, items: list[Sorted]) -> dict:
        by_category = category_totals(items)
        net = cents(totals.net)
        return {
            "name": totals.name, "opening": cents(totals.opening), "in": cents(totals.money_in),
            "out": cents(totals.money_out), "net": net, "closing": cents(totals.closing),
            "income": [[c, cents(a)] for c, a in by_category["in"].items()],
            "spending": [[c, cents(a)] for c, a in by_category["out"].items()],
            "payees": {w: {c: [[name, cents(a), count, memo] for name, a, count, memo in payees] for c, payees in found.items()}
                       for w, found in payee_totals(items).items()},
            # Whatever makes both sides of the diagram the same size
            "from_balance": max(-net, 0), "left_over": max(net, 0),
        }

    def _transaction(self, index: int, item: Sorted, own: bool) -> dict:
        t = item.transaction
        return {
            "index": index, "date": date_text(t.date), "day": t.date.isoformat(), "payee": t.payee, "memo": t.memo,
            "name": payee_name(t), "account": item.account.label, "way": way(t), "cents": cents(t.amount),
            "category": item.category, "source": item.source, "own": own,
            "single": single_key(item.account, t) is not None, "account_index": self._account_index(item),
        }

    def _account_index(self, item: Sorted) -> int:
        return next(i for i, s in enumerate(self.statements) if s.account == item.account)
