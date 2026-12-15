"""Shared spreadsheet styling."""

from openpyxl.styles import Border, Font, PatternFill, Side

HEADER_FONT = Font(bold=True)
STRIPE_FILL = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
_THIN = Side(style="thin", color="000000")
CELL_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
CURRENCY_FORMAT = "$#,##0.00"
