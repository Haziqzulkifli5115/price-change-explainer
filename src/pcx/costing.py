"""How SAP costs a BOM (worked out from CS03 and the exports; docs/data-notes.md section 3):
for each component take every vendor's condition valid on the costing date, convert to MYR per unit
(price x rate / per, rate = latest TCURR on or before the date), take the simple average rounded
half-up to 5 decimals (unit cost); value = qty x unit cost rounded half-up to 4; material cost = sum of
values. Decimal arithmetic everywhere. One quirk (see line_value): SAP's stored values came from binary
floating point, so an exact tie at the 5th decimal goes the way the binary product lies."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from .dataset import Dataset, PriceCondition
from .values import round_half_up


@dataclass
class VendorPrice:
    vendor: str
    currency: str
    price: Decimal
    per: int
    rate: Decimal
    rate_date: dt.date
    myr_per_unit: Decimal
    condition: PriceCondition


@dataclass
class CostLine:
    position: str
    component: str
    qty: Decimal
    vendors: list[VendorPrice]
    unit_cost: Decimal  # rounded to 5
    unit_cost_exact: Decimal
    value: Decimal  # rounded to 4


@dataclass
class Costing:
    product: str
    date: dt.date
    lines: list[CostLine]
    material_cost: Decimal
    errors: list[str]


def line_value(qty: Decimal, unit_cost: Decimal) -> Decimal:
    """qty x unit cost, half-up to 4 decimals. For an exact tie (…5 at the 5th decimal) SAP's float
    arithmetic decides: 1 x 0.93595 is stored as 0.93594999… and shows 0.9359. The float product is used
    ONLY to break such ties; this reproduces every SAP and FY2025 line value."""
    exact = qty * unit_cost
    scaled = exact * 10000
    if scaled - scaled.to_integral_value(rounding="ROUND_FLOOR") == Decimal("0.5"):
        return round_half_up(Decimal(float(qty) * float(unit_cost)), 4)
    return round_half_up(exact, 4)


def rate_on(ds: Dataset, currency: str, day: dt.date) -> tuple[Decimal, dt.date | None]:
    if currency == "MYR":
        return Decimal(1), None
    cands = [r for r in ds.rates if r.currency == currency and r.valid_from <= day]
    if not cands:
        raise ValueError(f"no {currency} rate on or before {day}")
    best = max(cands, key=lambda r: r.valid_from)
    return best.rate, best.valid_from


def valid_conditions(ds: Dataset, item: str, day: dt.date) -> list[PriceCondition]:
    return [c for c in ds.conditions if c.material == item and c.valid_from <= day <= c.valid_to]


def cost_product(ds: Dataset, product: str, day: dt.date) -> Costing:
    lines, errors = [], []
    total = Decimal(0)
    for b in ds.bom.get(product, []):
        vps = []
        for c in valid_conditions(ds, b.component, day):
            try:
                rate, rdate = rate_on(ds, c.currency, day)
            except ValueError as e:
                errors.append(str(e))
                continue
            vps.append(VendorPrice(c.vendor, c.currency, c.price, c.per, rate, rdate, c.price * rate / c.per, c))
        if not vps:
            errors.append(f"{b.component}: no valid price on {day}")
            continue
        exact = sum((v.myr_per_unit for v in vps), Decimal(0)) / len(vps)
        value = line_value(b.qty, round_half_up(exact, 5))
        total += value
        lines.append(CostLine(b.position, b.component, b.qty, sorted(vps, key=lambda v: v.vendor),
                              round_half_up(exact, 5), exact, value))
    return Costing(product, day, lines, total, errors)


FY2025_DATE = dt.date(2025, 12, 31)


def reproduction_checks(ds: Dataset, product: str) -> list[dict]:
    """The re-costing must give SAP's current cost and last year's frozen material cost exactly."""
    out = []
    cur = cost_product(ds, product, ds.costing_date)
    sap_total = ds.costed_totals.get(product)
    out.append({"check": f"Re-costing on {ds.costing_date:%d.%m.%Y} = SAP costed BOM", "expected": sap_total,
                "got": cur.material_cost, "ok": sap_total == cur.material_cost})
    ob = ds.old_boms.get(product)
    if ob:
        old = cost_product(ds, product, ob.costing_date)
        out.append({"check": f"Re-costing on {ob.costing_date:%d.%m.%Y} = Old Product Bom total material cost",
                    "expected": ob.total_material, "got": old.material_cost, "ok": ob.total_material == old.material_cost})
    return out
