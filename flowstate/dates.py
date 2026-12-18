from datetime import date

# Month names hardcoded so output doesn't depend on the system language
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def date_text(d: date) -> str:
    # e.g. 01 Jul 2025
    return f"{d.day:02d} {MONTHS[d.month - 1]} {d.year}"
