"""Turn a workbook into plain data so its contents and styling can be compared in tests."""

import datetime
import decimal
import json
from pathlib import Path

from openpyxl import load_workbook


def _plain(value):
    if isinstance(value, (datetime.date, datetime.datetime)):
        return {"date": value.isoformat()}
    if isinstance(value, decimal.Decimal):
        return {"decimal": str(value)}
    return value


def _cell(cell):
    border = cell.border
    return {
        "value": _plain(cell.value),
        # An empty cell may be stored as "no value" or "empty string"; Excel shows both the same.
        "type": cell.data_type if cell.value is not None else None,
        "number_format": cell.number_format,
        "bold": bool(cell.font.b),
        "fill": cell.fill.fgColor.rgb if cell.fill.fill_type else None,
        "border": [border.left.style, border.right.style, border.top.style, border.bottom.style],
        "wrap": bool(cell.alignment.wrap_text),
    }


def snapshot(path):
    """Return a JSON-serialisable description of every sheet, cell and column width."""
    wb = load_workbook(path)
    try:
        sheets = []
        for ws in wb.worksheets:
            sheets.append({
                "title": ws.title,
                "column_widths": {key: dim.width for key, dim in sorted(ws.column_dimensions.items())},
                "rows": [[_cell(c) for c in row] for row in ws.iter_rows()],
            })
        return {"sheets": sheets}
    finally:
        wb.close()


def load_golden(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_golden(data, path):
    """Write with one cell per line so the file stays readable and diffs cleanly."""
    sheets = []
    for sheet in data["sheets"]:
        rows = ",\n".join(
            "   [\n" + ",\n".join("    " + json.dumps(cell) for cell in row) + "\n   ]" for row in sheet["rows"]
        )
        sheets.append(
            f'  {{"title": {json.dumps(sheet["title"])},\n'
            f'   "column_widths": {json.dumps(sheet["column_widths"])},\n'
            f'   "rows": [\n{rows}\n  ]}}'
        )
    extras = "".join(f",\n {json.dumps(k)}: {json.dumps(v)}" for k, v in data.items() if k != "sheets")
    text = '{"sheets": [\n' + ",\n".join(sheets) + "\n ]" + extras + "\n}\n"
    assert json.loads(text) == data
    Path(path).write_text(text, encoding="utf-8")
