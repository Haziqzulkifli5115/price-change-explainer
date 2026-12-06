"""Small, pure parsers for the messy values in the legacy files (see docs/data-notes.md)."""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal, InvalidOperation

CURRENCIES = ("MYR", "USD", "EUR", "CNY")


def sap_number(text: str | None) -> Decimal | None:
    """SAP list number: comma decimal, dot thousands, trailing minus. '1.000' -> 1000, '3,45-' -> -3.45."""
    if text is None:
        return None
    s = str(text).strip()
    if not s:
        return None
    neg = s.endswith("-")
    s = s.rstrip("-").replace(".", "").replace(",", ".")
    try:
        v = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"not a SAP number: {text!r}") from None
    return -v if neg else v


def sap_date(text: str) -> dt.date:
    """'01.12.2026' -> date. '31.12.9999' stays a valid (far future) date."""
    return dt.datetime.strptime(text.strip(), "%d.%m.%Y").date()


def tcurr_date(gdatu: str) -> dt.date:
    """SAP stores TCURR dates inverted: real date = 99999999 - GDATU (e.g. 79738998 -> 2026-10-01)."""
    return dt.datetime.strptime(str(99999999 - int(gdatu.strip())), "%Y%m%d").date()


def code6(text: str) -> str:
    """'000000000000200001' -> '200001'; '100005' or 100005 -> '100005'."""
    s = str(text).strip()
    if s.endswith(".0"):
        s = s[:-2]
    digits = s.lstrip("0") or "0"
    return digits.zfill(6)[-6:] if len(digits) <= 6 else digits[-6:]


def excel_date(value) -> dt.date | None:
    """Real Excel date, text 'dd/mm/yyyy' or text 'dd-Mon-yy' (all day-first). Anything else -> None."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        s = value.strip()
        for fmt in ("%d/%m/%Y", "%d-%b-%y", "%d.%m.%Y", "%Y-%m-%d"):
            try:
                return dt.datetime.strptime(s, fmt).date()
            except ValueError:
                pass
    return None


_PREFIX = re.compile(r"^\s*(MYR|USD|EUR|CNY)\s+", re.I)


def excel_price(value) -> Decimal | None:
    """Number, or text like 'MYR 1.15' / 'CNY 3.74' (prefix stripped). Blank -> None.
    Text is never evaluated: a cell such as '=HYPERLINK(...)' is rejected, not run."""
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return Decimal(str(value))
    s = _PREFIX.sub("", str(value)).strip().replace(",", "")
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValueError(f"not a price: {value!r}") from None


def price_unit(value) -> int | None:
    """'pc' / 1 -> 1; 100; 1000; '1.000' -> 1000. Blank -> None (take it from SAP)."""
    if value is None or str(value).strip() == "":
        return None
    s = str(value).strip().lower()
    if s in ("pc", "pcs", "ea", "1", "1.0"):
        return 1
    s = s.replace(".000", "000").replace(",", "")
    try:
        n = int(float(s))
    except ValueError:
        raise ValueError(f"not a price unit: {value!r}") from None
    if n not in (1, 100, 1000):
        raise ValueError(f"unexpected price unit: {value!r}")
    return n


def round_half_up(v: Decimal, places: int) -> Decimal:
    from decimal import ROUND_HALF_UP
    return v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def safe_text(value) -> str | None:
    """Cell text for display or the AI: trimmed, control characters removed. Never evaluated."""
    if value is None:
        return None
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(value))
    return s if s.strip() else None
