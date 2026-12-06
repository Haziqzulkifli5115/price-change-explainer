"""Loads and cleans every legacy file into one in-memory dataset, with provenance on each record, and
records every problem as an issue instead of hiding or fixing it silently.

Rule: SAP wins. Costing uses the SAP price condition. The Excel row with the same item, vendor and
effective date only supplies the full-precision price (the SAP export rounds to 2 decimals) when it
rounds to the SAP value; otherwise the SAP value is used and the difference is an issue."""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path

from . import excel, sap
from .remarks import quality
from .values import round_half_up


@dataclass
class Issue:
    type: str
    item: str | None
    vendor: str | None
    message: str
    source: str | None


@dataclass
class PriceCondition:
    vendor: str
    material: str
    price: Decimal  # full precision
    price_source: str  # 'excel' | 'sap'
    currency: str
    per: int
    valid_from: dt.date
    valid_to: dt.date
    sap_source: str
    excel_row: excel.PriceRow | None


@dataclass
class Dataset:
    exports_dir: Path
    company_dir: Path
    bom: dict[str, list[sap.BomLine]]
    costed: dict[str, list[sap.CostedLine]]
    costed_totals: dict[str, Decimal]
    costing_date: dt.date
    conditions: list[PriceCondition]
    rates: list[sap.Rate]
    vendors: dict[str, dict[str, str]]
    materials: dict[str, dict[str, str]]
    price_rows: list[excel.PriceRow]
    old_boms: dict[str, excel.OldBom]
    issues: list[Issue] = field(default_factory=list)

    def product_description(self, product: str) -> str | None:
        return self.materials.get(product, {}).get("description")

    def vendor_name(self, lifnr: str | None) -> str | None:
        return self.vendors.get(lifnr or "", {}).get("name")


def supplier_map(vendors: dict[str, dict[str, str]]):
    """Excel has names only, in long, short or cut forms ('Ho Chi'). The first word is unique among the
    SAP vendors, so it maps every known name to its LIFNR. Unknown names map to None (flagged)."""
    by_first = {v["name"].split()[0].upper(): k for k, v in vendors.items()}

    def find(name: str | None) -> str | None:
        if not name or not name.split():
            return None
        return by_first.get(name.split()[0].upper())
    return find


def load(exports_dir: Path, company_dir: Path) -> Dataset:
    exports_dir, company_dir = Path(exports_dir), Path(company_dir)
    issues: list[Issue] = []
    bom_lines = sap.bom(exports_dir / "SAP_EXPORT_BOM.csv")
    costed_lines, totals = sap.costed_bom(exports_dir / "SAP_EXPORT_COSTED_BOM.csv")
    conds = sap.conditions(exports_dir / "SAP_EXPORT_PRICE_CONDITIONS.csv")
    vendors = sap.vendors(exports_dir / "SE16_LFA1.txt")
    materials = sap.materials(exports_dir / "SE16_MARA.txt")
    rates = sap.rates(exports_dir / "SE16_TCURR.txt")
    head = (exports_dir / "SAP_EXPORT_COSTED_BOM.csv").read_text(encoding="cp1252", errors="replace")
    import re
    m = re.search(r"Costing date:\s*(\d{2}\.\d{2}\.\d{4})", head)
    costing_date = dt.datetime.strptime(m.group(1), "%d.%m.%Y").date() if m else dt.date.today()

    find = supplier_map(vendors)
    price_rows: list[excel.PriceRow] = []
    for f in sorted((company_dir / "price_lists").glob("PriceList_*.xlsx")):
        try:
            rows = excel.price_list(f)
        except Exception as e:  # a malformed file is reported, the others still load
            issues.append(Issue("unreadable_file", None, None, f"{f.name}: {e}", f.name))
            continue
        for r in rows:
            r.vendor = find(r.supplier_raw)
            if r.vendor is None:
                issues.append(Issue("unknown_supplier", r.item, None,
                                    f"'{r.supplier_raw}' is not a SAP vendor (kept, flagged)", r.source))
            if r.pending_reply:
                issues.append(Issue("pending_reply", r.item, r.vendor, f"no reply yet from {r.supplier_raw} ({r.remark or 'no remark'})", r.source))
            if r.item not in materials:
                issues.append(Issue("unknown_item", r.item, r.vendor, f"item {r.item} is not in SAP (MARA)", r.source))
            for p in r.problems:
                issues.append(Issue("unparseable_value", r.item, r.vendor, p, r.source))
        price_rows.extend(rows)

    old_boms: dict[str, excel.OldBom] = {}
    for f in sorted((company_dir / "Old Product Bom").glob("OldBOM_FY2025_*.xlsx")):
        try:
            ob = excel.old_bom(f)
        except Exception as e:
            issues.append(Issue("unreadable_file", None, None, f"{f.name}: {e}", f.name))
            continue
        for line in ob.lines:
            for s in line.suppliers:
                s.vendor = find(s.supplier_raw)
        old_boms[ob.product] = ob

    # Full-precision prices: the Excel row with the same item, vendor and effective date.
    by_key = {(r.item, r.vendor, r.effective): r for r in price_rows if r.vendor and r.price is not None}
    conditions: list[PriceCondition] = []
    sap_keys = set()
    for c in conds:
        r = by_key.get((c.material, c.vendor, c.valid_from))
        sap_keys.add((c.material, c.vendor, c.valid_from))
        if r is not None and round_half_up(r.price, 2) == c.price_2dp:
            conditions.append(PriceCondition(c.vendor, c.material, r.price, "excel", c.currency, c.per, c.valid_from, c.valid_to, c.source, r))
        else:
            conditions.append(PriceCondition(c.vendor, c.material, c.price_2dp, "sap", c.currency, c.per, c.valid_from, c.valid_to, c.source, r))
            if r is not None:
                issues.append(Issue("excel_sap_price_mismatch", c.material, c.vendor,
                                    f"Excel {r.price} {r.currency} from {r.effective:%d.%m.%Y} does not match SAP {c.price_2dp} ({c.source}); SAP used", r.source))

    # Excel price changes that never reached SAP (a different price with no SAP condition on that date).
    for r in price_rows:
        if not r.vendor or r.price is None or r.effective > costing_date or (r.item, r.vendor, r.effective) in sap_keys:
            continue
        running = next((c for c in conditions if c.material == r.item and c.vendor == r.vendor and c.valid_from <= r.effective <= c.valid_to), None)
        if running is not None and round_half_up(r.price, 2) != round_half_up(running.price, 2):
            issues.append(Issue("excel_change_not_in_sap", r.item, r.vendor,
                                f"Excel {r.price} {r.currency} from {r.effective:%d.%m.%Y} is not in SAP; SAP still has {running.price}. Remark: \"{r.remark or ''}\"", r.source))

    bom: dict[str, list[sap.BomLine]] = {}
    for b in bom_lines:
        bom.setdefault(b.product, []).append(b)
    costed: dict[str, list[sap.CostedLine]] = {}
    for c in costed_lines:
        costed.setdefault(c.product, []).append(c)
    return Dataset(exports_dir, company_dir, bom, costed, totals, costing_date, conditions, rates, vendors,
                   materials, price_rows, old_boms, issues)


def write_clean(ds: Dataset, out_dir: Path) -> dict[str, int]:
    """The cleaned data as plain CSV files (the 'usable data' of the clean step), each row with its source."""
    out_dir.mkdir(parents=True, exist_ok=True)

    def write(name: str, rows: list[dict]):
        with open(out_dir / name, "w", newline="", encoding="utf-8") as f:
            if not rows:
                f.write("")
                return
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            for r in rows:
                w.writerow({k: _csv_safe(v) for k, v in r.items()})

    counts = {}
    rows = [dict(product=b.product, position=b.position, component=b.component, qty=b.qty, uom=b.uom, source=b.source)
            for lines in ds.bom.values() for b in lines]
    write("bom.csv", rows); counts["bom.csv"] = len(rows)
    rows = [dict(vendor=c.vendor, vendor_name=ds.vendor_name(c.vendor), material=c.material, price=c.price,
                 price_source=c.price_source, currency=c.currency, per=c.per, valid_from=c.valid_from,
                 valid_to=c.valid_to, sap_source=c.sap_source) for c in ds.conditions]
    write("price_conditions.csv", rows); counts["price_conditions.csv"] = len(rows)
    rows = [dict(item=r.item, supplier=r.supplier_raw, vendor=r.vendor or "", effective=r.effective, currency=r.currency,
                 per=r.per or "", price=r.price if r.price is not None else "", remark=r.remark or "",
                 remark_quality=quality(r.remark), pending_reply=r.pending_reply, file=r.file, sheet=r.sheet,
                 row=r.row, layout=r.layout) for r in ds.price_rows]
    write("price_list_rows.csv", rows); counts["price_list_rows.csv"] = len(rows)
    rows = [dict(product=ob.product, position=l.position, component=l.component, qty=l.qty, unit_cost=l.unit_cost,
                 ext_cost=l.ext_cost, file=l.file, sheet=l.sheet, row=l.row) for ob in ds.old_boms.values() for l in ob.lines]
    write("old_bom_lines.csv", rows); counts["old_bom_lines.csv"] = len(rows)
    rows = [dict(currency=r.currency, valid_from=r.valid_from, rate=r.rate) for r in ds.rates]
    write("fx_rates.csv", rows); counts["fx_rates.csv"] = len(rows)
    rows = [asdict(i) for i in ds.issues]
    write("issues.csv", rows); counts["issues.csv"] = len(rows)
    return counts


def _csv_safe(v):
    """CSV injection guard: a text cell starting with = + - @ gets a leading apostrophe."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v
