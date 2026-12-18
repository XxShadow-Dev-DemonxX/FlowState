# Front sheet with totals for each account and charts of money in/out and balances,
# plus the daily balances sheet the line chart is drawn from

from decimal import Decimal

from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.axis import DateAxis
from openpyxl.chart.data_source import AxDataSource, StrRef
from openpyxl.worksheet.worksheet import Worksheet

from statement_generator import summary, transfers
from statement_generator.dates import date_text
from statement_generator.excel import styles
from statement_generator.model import Statement

TOTALS_COLUMNS = [
    ("Account", 30),
    ("Opening Balance", 16),
    ("Money In", 16),
    ("Money Out", 16),
    ("Net", 16),
    ("Closing Balance", 16),
]
MONEY_IN_COLOUR = "5B8C5A"
MONEY_OUT_COLOUR = "B5533C"
CHART_WIDTH = 20  # cm, about the width of the tables
CHART_HEIGHT = 8.5
CHART_ROWS = 18  # rows to leave for each chart


def _write_row(ws, row, values, bold=False):
    for col, value in enumerate(values, start=1):
        cell = ws.cell(row, col, value)
        cell.border = styles.CELL_BORDER
        if bold:
            cell.font = styles.HEADER_FONT
        if col == 1:
            styles.as_text(cell)
        else:
            cell.number_format = styles.CURRENCY_FORMAT


def _write_header(ws, row, headers):
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row, col, header)
        cell.font = styles.HEADER_FONT
        cell.border = styles.CELL_BORDER


def _tidy(chart):
    # openpyxl leaves these unset, and Excel then hides the axes, gives every point
    # its own colour, and draws the title and legend over the chart
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.varyColors = False
    chart.title.overlay = False
    chart.legend.position = "b"
    chart.legend.overlay = False
    chart.y_axis.number_format = "$#,##0"
    chart.width, chart.height = CHART_WIDTH, CHART_HEIGHT


def write_summary_sheet(ws: Worksheet, statements: list[Statement], balances: Worksheet) -> None:
    first, last = summary.overall_range(statements)
    ws["A1"] = "Summary"
    ws["A1"].font = styles.TITLE_FONT
    ws["A2"] = f"{date_text(first)} to {date_text(last)}"
    for col, (_, width) in enumerate(TOTALS_COLUMNS, start=1):
        ws.column_dimensions[ws.cell(1, col).column_letter].width = width

    # Totals for each account, and all of them together if there's more than one
    row = 4
    _write_header(ws, row, [header for header, _ in TOTALS_COLUMNS])
    totals = [summary.account_totals(s) for s in statements]
    pairs = transfers.own_transfers(statements)
    moved = sum((into.amount for _, into in pairs), Decimal(0))
    rows = totals + ([summary.combined_totals(totals, moved)] if len(totals) > 1 else [])
    for i, t in enumerate(rows):
        row += 1
        _write_row(ws, row, [t.name, t.opening, t.money_in, t.money_out, t.net, t.closing],
                   bold=i == len(totals))
    if len(totals) > 1:
        row += 1
        note = (f"${moved:,.2f} moved between these accounts is left out of the All accounts row and the bar chart."
                if pairs else "No transfers between these accounts were found.")
        ws.cell(row, 1, note).font = styles.NOTE_FONT

    # Charts, then the money in/out table the bar chart is drawn from
    weekly = summary.is_weekly(statements)
    charts_row = row + 2
    table_row = charts_row + 2 * CHART_ROWS
    _write_header(ws, table_row, ["Week Starting" if weekly else "Month", "Money In", "Money Out", "Net"])
    periods = summary.periods(transfers.leave_out(statements, pairs))
    for i, p in enumerate(periods, start=1):
        _write_row(ws, table_row + i, [p.label, p.money_in, p.money_out, p.net])

    bar = BarChart()
    bar.type = "col"
    bar.title = f"Money in and out by {'week' if weekly else 'month'}"
    bar.add_data(Reference(ws, min_col=2, max_col=3, min_row=table_row, max_row=table_row + len(periods)),
                 titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=1, min_row=table_row + 1, max_row=table_row + len(periods)))
    for series, colour in zip(bar.series, (MONEY_IN_COLOUR, MONEY_OUT_COLOUR)):
        # The labels are text, but openpyxl links them as numbers
        series.cat = AxDataSource(strRef=StrRef(f=series.cat.numRef.f))
        series.graphicalProperties.solidFill = colour
        series.graphicalProperties.line.solidFill = colour
    bar.gapWidth = 60
    _tidy(bar)
    ws.add_chart(bar, f"A{charts_row}")

    line = LineChart()
    line.title = "Balance at the end of each day"
    days = balances.max_row - 1
    line.add_data(Reference(balances, min_col=2, max_col=balances.max_column, min_row=1, max_row=days + 1),
                  titles_from_data=True)
    line.y_axis.crossAx = 500
    line.x_axis = DateAxis(crossAx=100)
    line.x_axis.number_format = "dd mmm" if weekly else "mmm yyyy"
    # A label each week or each month, so they don't crowd
    line.x_axis.majorUnit = 7 if weekly else 1
    line.x_axis.majorTimeUnit = "days" if weekly else "months"
    line.set_categories(Reference(balances, min_col=1, min_row=2, max_row=days + 1))
    for series in line.series:
        series.smooth = False
        series.graphicalProperties.line.width = 22000  # EMU, about 1.75pt
    _tidy(line)
    ws.add_chart(line, f"A{charts_row + CHART_ROWS}")

    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def write_balances_sheet(ws: Worksheet, statements: list[Statement]) -> None:
    labels = [s.account.label for s in statements]
    _write_header(ws, 1, ["Date", *labels])
    ws.column_dimensions["A"].width = 14
    for col, label in enumerate(labels, start=2):
        styles.as_text(ws.cell(1, col))
        ws.column_dimensions[ws.cell(1, col).column_letter].width = max(16, len(label) + 2)

    for row, (day, values) in enumerate(summary.daily_balances(statements), start=2):
        ws.cell(row, 1, day).number_format = styles.DATE_FORMAT
        for col, value in enumerate(values, start=2):
            ws.cell(row, col, value).number_format = styles.CURRENCY_FORMAT
    ws.freeze_panes = "B2"
