"""Parsers for the company's own Excel files: 49 price lists in 4 layouts, and 12 Old Product Bom
workbooks. Cell values are read as data only: formulas are never evaluated and links never followed."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import openpyxl

from .files import check
from .values import code6, excel_date, excel_price, price_unit, safe_text

YELLOW = "FFF2CC"

# Header names per layout -> our field names. Detected by matching the header row in the first 12 rows.
LAYOUTS = {
    "A": {"date": "effective", "supplier": "supplier", "cur": "currency", "price": "price", "why": "remark"},
    "B": {"eff. date": "effective", "supplier name": "supplier", "origin": "origin", "ccy": "currency",
          "uom qty": "per", "unit price": "price", "supplier remarks": "remark", "recv": "received"},
    "C": {"supplier": "supplier", "local/os": "origin", "effective": "effective", "cur": "currency", "per": "per",
          "old price": "old_price", "new price": "price", "reason (supplier)": "remark", "date rec'd": "received"},
    "D": {"date": "effective", "vendor": "supplier", "curr": "currency", "before": "old_price", "after": "price",
          "remarks": "remark"},
}
SIGNATURE = {"A": {"why"}, "B": {"supplier remarks"}, "C": {"reason (supplier)"}, "D": {"remarks", "vendor"}}


@dataclass
class PriceRow:
    item: str
    supplier_raw: str
    origin_raw: str | None
    is_fixed_supplier: bool
    effective: dt.date
    currency: str | None
    per: int | None
    price: Decimal | None
    old_price: Decimal | None
    remark: str | None  # EXACT original words (control characters removed), never rewritten
    pending_reply: bool
    received: dt.date | None
    file: str
    sheet: str
    row: int
    layout: str
    vendor: str | None = None  # LIFNR, filled by the supplier mapping
    problems: list[str] = field(default_factory=list)

    @property
    def source(self) -> str:
        return f"{self.file}, sheet {self.sheet}, row {self.row}"


def _norm(v) -> str:
    return str(v).strip().lower() if v is not None else ""


def _open(path: Path):
    check(path)
    # Not read_only: the yellow fill is needed. data_only is irrelevant (no formulas are evaluated by openpyxl).
    return openpyxl.load_workbook(path, read_only=False, data_only=False)


def detect_layout(rows: list[tuple]) -> tuple[str, int]:
    for i, r in enumerate(rows[:12]):
        names = {_norm(x) for x in r if x is not None}
        for layout, sig in SIGNATURE.items():
            if sig <= names and set(LAYOUTS[layout]) <= names:
                return layout, i
    raise ValueError("no known price-list header in the first 12 rows")


def price_list(path: Path) -> list[PriceRow]:
    m = re.match(r"PriceList_(\d{6})_", path.name)
    if not m:
        raise ValueError(f"{path.name}: not a PriceList_<item>_*.xlsx file")
    item = m.group(1)
    wb = _open(path)
    ws = wb.worksheets[0]
    cells = list(ws.iter_rows())
    values = [tuple(c.value for c in r) for r in cells]
    layout, h = detect_layout(values)
    head = [_norm(x) for x in values[h]]
    col = {LAYOUTS[layout][name]: head.index(name) for name in LAYOUTS[layout]}
    out: list[PriceRow] = []
    last_supplier, last_origin = None, None
    for idx in range(h + 1, len(cells)):
        r = values[idx]
        get = lambda f: r[col[f]] if f in col and col[f] < len(r) else None
        if all(v is None or str(v).strip() == "" for v in r):
            continue
        first = str(r[0]).strip() if r[0] is not None else ""
        if first.startswith("---"):
            continue  # year separator
        if get("supplier"):
            last_supplier = str(get("supplier")).strip()
            last_origin = safe_text(get("origin")) if "origin" in col else None
        effective = excel_date(get("effective"))
        if effective is None or not last_supplier:
            continue
        row_no = idx + 1
        problems = []

        def parse(fn, v, name):
            try:
                return fn(v)
            except ValueError as e:
                problems.append(f"{name}: {e}")
                return None

        origin = last_origin if layout == "C" else (safe_text(get("origin")) if "origin" in col else None)
        fill = cells[idx][col["price"]].fill
        rgb = (fill.fgColor.rgb or "") if fill is not None and fill.fgColor is not None else ""
        out.append(PriceRow(
            item=item, supplier_raw=last_supplier, origin_raw=origin,
            is_fixed_supplier=bool(origin and "fixed" in origin.lower()),
            effective=effective,
            currency=(str(get("currency")).strip().upper() if get("currency") else None),
            per=parse(price_unit, get("per"), "per") if "per" in col else None,
            price=parse(excel_price, get("price"), "price"),
            old_price=parse(excel_price, get("old_price"), "old price") if "old_price" in col else None,
            remark=safe_text(get("remark")),
            pending_reply=isinstance(rgb, str) and rgb.upper().endswith(YELLOW),
            received=excel_date(get("received")) if "received" in col else None,
            file=path.name, sheet=ws.title, row=row_no, layout=layout, problems=problems,
        ))
    return out


@dataclass
class OldSupplierPrice:
    supplier_raw: str
    origin: str | None
    currency: str
    price: Decimal
    per: int
    myr_per_unit: Decimal
    row: int
    vendor: str | None = None


@dataclass
class OldBomLine:
    product: str
    position: str
    component: str
    description: str | None
    qty: Decimal
    uom: str
    unit_cost: Decimal
    ext_cost: Decimal
    suppliers: list[OldSupplierPrice]
    file: str
    sheet: str
    row: int


@dataclass
class OldBom:
    product: str
    description: str | None
    costing_date: dt.date
    total_material: Decimal
    labour: Decimal | None
    overhead: Decimal | None
    total_product: Decimal | None
    lines: list[OldBomLine]
    file: str


def old_bom(path: Path) -> OldBom:
    wb = _open(path)
    ws = wb["Costing FY2025"]
    rows = [tuple(c.value for c in r) for r in ws.iter_rows()]
    product = code6(rows[1][2])
    description = safe_text(rows[1][5])
    costing_date = excel_date(rows[2][6])
    h = next(i for i, r in enumerate(rows[:12]) if _norm(r[0]) == "item" and _norm(r[1]) == "part no")
    lines: list[OldBomLine] = []
    totals: dict[str, Decimal] = {}
    dec = lambda v: Decimal(str(v)) if v is not None else None
    for i in range(h + 1, len(rows)):
        r = rows[i]
        a = str(r[0]).strip() if r[0] is not None else ""
        if re.fullmatch(r"\d{4}", a):
            lines.append(OldBomLine(product, a, code6(r[1]), safe_text(r[2]), dec(r[3]), str(r[4]).strip(),
                                    dec(r[11]), dec(r[12]), [], path.name, ws.title, i + 1))
        upper = a.upper()
        if upper.startswith("TOTAL MATERIAL COST"):
            totals["material"] = dec(r[12])
        elif upper.startswith("ASSEMBLY LABOUR"):
            totals["labour"] = dec(r[12])
        elif upper.startswith("FACTORY OVERHEAD"):
            totals["overhead"] = dec(r[12])
        elif upper.startswith("TOTAL PRODUCT COST"):
            totals["product"] = dec(r[12])
        if r[5] and lines and (re.fullmatch(r"\d{4}", a) or a == ""):
            lines[-1].suppliers.append(OldSupplierPrice(str(r[5]).strip(), safe_text(r[6]), str(r[7]).strip().upper(),
                                                        dec(r[8]), int(r[9]), dec(r[10]), i + 1))
    return OldBom(product, description, costing_date, totals["material"], totals.get("labour"),
                  totals.get("overhead"), totals.get("product"), lines, path.name)
