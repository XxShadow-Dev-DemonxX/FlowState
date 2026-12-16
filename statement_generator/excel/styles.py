from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

HEADER_FONT = Font(bold=True)
TITLE_FONT = Font(bold=True, size=14)
NOTE_FONT = Font(italic=True, color="595959")
STRIPE_FILL = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
_THIN = Side(style="thin", color="000000")
CELL_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
TOP = Alignment(vertical="top")
TOP_WRAP = Alignment(vertical="top", wrap_text=True)
CURRENCY_FORMAT = "$#,##0.00"
DATE_FORMAT = "dd mmm yyyy"


def as_text(cell):
    # Text from a bank file is never treated as a formula - someone could put
    # "=HYPERLINK(...)" in a payment reference
    if isinstance(cell.value, str):
        cell.data_type = "s"
