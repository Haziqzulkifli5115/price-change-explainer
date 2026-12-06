"""Compares last year's costing (FY2025, 31.12.2025) with SAP's current one, line by line, and builds the
EVIDENCE PACK: the only thing the AI ever sees. Every number is computed here, in code.

Each line's change splits exactly into:
  price effects  one per supplier price step, at the new FX rate: qty x (new - old price) / per x rate / n
  FX effects     one per currency: qty x old price / per x (new rate - old rate) / n
  supplier mix   suppliers added or removed (n changes)
  rounding       SAP's 5/4-decimal rounding
so the parts add up to the line's contribution, and the lines add up to the product's change."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict, dataclass, field
from decimal import Decimal

from .costing import FY2025_DATE, Costing, CostLine, cost_product, rate_on, reproduction_checks
from .dataset import Dataset
from .remarks import contradicts, quality
from .values import round_half_up

D0 = Decimal(0)
q4 = lambda d: str(round_half_up(d, 4))


@dataclass
class Fact:
    id: str
    kind: str  # supplier_price_change | supplier_added | supplier_removed | fx
    item: str
    item_description: str | None
    supplier_code: str | None = None
    supplier_name: str | None = None
    currency: str | None = None
    old_price: str | None = None
    new_price: str | None = None
    per: int | None = None
    effective_date: str | None = None
    direction: str | None = None
    old_rate: str | None = None
    new_rate: str | None = None
    myr_effect: str = "0"
    reason_text: str | None = None  # EXACT original words; untrusted data
    reason_quality: str | None = None
    source: str | None = None  # file, sheet, row
    flags: list[str] = field(default_factory=list)


@dataclass
class Line:
    position: str
    item: str
    item_description: str | None
    qty: str
    old_unit_cost: str
    new_unit_cost: str
    delta: str
    contribution: str
    share_pct: str | None
    direction: str
    price_effect: str
    fx_effect: str
    mix_effect: str
    rounding_effect: str
    fact_ids: list[str]
    explained: bool


@dataclass
class Pack:
    product: str
    description: str | None
    old_date: str
    new_date: str
    old_cost: str
    new_cost: str
    change: str
    change_pct: str
    lines: list[Line]
    facts: list[Fact]
    warnings: list[str]
    checks: list[dict]

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, ensure_ascii=False, default=str)

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.to_json().encode()).hexdigest()


def _per_unit(price: Decimal, per: int) -> Decimal:
    return price / per


def build(ds: Dataset, product: str, old_date: dt.date = FY2025_DATE, new_date: dt.date | None = None) -> Pack:
    new_date = new_date or ds.costing_date
    old, new = cost_product(ds, product, old_date), cost_product(ds, product, new_date)
    old_lines = {l.position: l for l in old.lines}
    change = new.material_cost - old.material_cost
    facts: list[Fact] = []
    lines: list[Line] = []
    desc = lambda item: ds.materials.get(item, {}).get("description")

    for nl in new.lines:
        ol = old_lines.get(nl.position)
        if ol is None:
            continue
        contribution = nl.value - ol.value
        exact = nl.qty * (nl.unit_cost_exact - ol.unit_cost_exact)
        ov = {v.vendor: v for v in ol.vendors}
        nv = {v.vendor: v for v in nl.vendors}
        common = sorted(set(ov) & set(nv))
        n_new, n_old = len(nv), len(ov)
        ids: list[str] = []
        price_eff = fx_eff = D0
        explained = False

        if n_new == n_old and set(ov) == set(nv):
            for vcode in common:
                o, n = ov[vcode], nv[vcode]
                po, pn = _per_unit(o.price, o.per), _per_unit(n.price, n.per)
                if pn != po:
                    # one fact per price step between the two dates, each with its own remark
                    steps = sorted([c for c in ds.conditions if c.material == nl.component and c.vendor == vcode
                                    and old_date < c.valid_from <= new_date], key=lambda c: c.valid_from)
                    prev = po
                    for st in steps or [n.condition]:
                        sp = _per_unit(st.price, st.per)
                        eff = nl.qty * (sp - prev) * n.rate / n_new
                        prev = sp
                        row = st.excel_row
                        remark = row.remark if row else None
                        direction = "up" if eff > 0 else "down" if eff < 0 else "none"
                        flags = []
                        if contradicts(remark, direction):
                            flags.append("remark_contradicts_change")
                        if st.price_source == "sap" and row is not None:
                            flags.append("excel_sap_price_mismatch")
                        if any(i.type == "excel_change_not_in_sap" and i.item == nl.component and i.vendor == vcode for i in ds.issues):
                            flags.append("excel_change_not_in_sap")
                        f = Fact(id=f"E{len(facts) + 1}", kind="supplier_price_change", item=nl.component,
                                 item_description=desc(nl.component), supplier_code=vcode, supplier_name=ds.vendor_name(vcode),
                                 currency=n.currency, old_price=str(o.price), new_price=str(st.price), per=n.per,
                                 effective_date=str(st.valid_from), direction=direction, myr_effect=q4(eff),
                                 reason_text=remark, reason_quality=quality(remark),
                                 source=row.source if row else st.sap_source, flags=flags)
                        facts.append(f)
                        ids.append(f.id)
                        price_eff += eff
                        explained = explained or f.reason_quality == "ok"
                # FX effect (same vendors): old price at the new minus the old rate
            by_ccy: dict[str, Decimal] = {}
            rates: dict[str, tuple] = {}
            for vcode in common:
                o, n = ov[vcode], nv[vcode]
                if n.currency != "MYR" and n.rate != o.rate:
                    by_ccy[n.currency] = by_ccy.get(n.currency, D0) + nl.qty * _per_unit(o.price, o.per) * (n.rate - o.rate) / n_new
                    rates[n.currency] = (o.rate, n.rate)
            for ccy, eff in sorted(by_ccy.items()):
                f = Fact(id=f"E{len(facts) + 1}", kind="fx", item=nl.component, item_description=desc(nl.component),
                         currency=ccy, old_rate=str(rates[ccy][0]), new_rate=str(rates[ccy][1]),
                         direction="up" if eff > 0 else "down", myr_effect=q4(eff),
                         source=f"SE16_TCURR.txt: {ccy} rate valid {old_date:%d.%m.%Y} vs {new_date:%d.%m.%Y}")
                facts.append(f)
                ids.append(f.id)
                fx_eff += eff
            mix = D0
        else:
            for vcode in sorted(set(nv) - set(ov)) + sorted(set(ov) - set(nv)):
                added = vcode in nv
                v = nv[vcode] if added else ov[vcode]
                f = Fact(id=f"E{len(facts) + 1}", kind="supplier_added" if added else "supplier_removed",
                         item=nl.component, item_description=desc(nl.component), supplier_code=vcode,
                         supplier_name=ds.vendor_name(vcode), currency=v.currency, new_price=str(v.price) if added else None,
                         old_price=None if added else str(v.price), per=v.per, source=v.condition.sap_source)
                facts.append(f)
                ids.append(f.id)
            mix = exact
        rounding = contribution - (price_eff + fx_eff + (mix if not (n_new == n_old and set(ov) == set(nv)) else D0))
        mix_eff = mix if not (n_new == n_old and set(ov) == set(nv)) else D0
        if contribution == 0 and not ids:
            direction = "same"
        else:
            direction = "up" if contribution > 0 else "down" if contribution < 0 else "same"
        only_fx = price_eff == 0 and fx_eff != 0
        lines.append(Line(nl.position, nl.component, desc(nl.component), str(nl.qty), str(ol.unit_cost), str(nl.unit_cost),
                          str(nl.unit_cost - ol.unit_cost), str(contribution),
                          str(round_half_up(contribution / change * 100, 1)) if change else None, direction,
                          q4(price_eff), q4(fx_eff), q4(mix_eff), q4(rounding), ids,
                          explained or only_fx or direction == "same"))

    checks = reproduction_checks(ds, product)
    warnings = [f"Reproduction check failed: {c['check']} (expected {c['expected']}, got {c['got']})" for c in checks if not c["ok"]]
    items = {l.component for l in ds.bom.get(product, [])}
    for i in ds.issues:
        if i.item in items and i.type in ("excel_sap_price_mismatch", "excel_change_not_in_sap"):
            warnings.append(f"{i.type}: item {i.item}, {ds.vendor_name(i.vendor) or i.vendor}: {i.message} [{i.source}]")
    for f in facts:
        if "remark_contradicts_change" in f.flags:
            warnings.append(f"{f.id}: the remark \"{f.reason_text}\" from {f.supplier_name} does not match a price that went {f.direction}")
    if old.errors or new.errors:
        warnings += [f"Costing error: {e}" for e in old.errors + new.errors]
    pct = round_half_up(change / old.material_cost * 100, 2) if old.material_cost else D0
    return Pack(product, ds.product_description(product), str(old_date), str(new_date), str(old.material_cost),
                str(new.material_cost), str(change), str(pct), lines, facts, warnings,
                [{k: str(v) for k, v in c.items()} for c in checks])


def outlook_2027(ds: Dataset, product: str) -> list[dict]:
    """The 2027 quotes already received (computed, shown on the page): what is likely to change next."""
    items = {l.component for l in ds.bom.get(product, [])}
    out = []
    for r in ds.price_rows:
        if r.item in items and r.effective.year == 2027:
            cur = next((c for c in ds.conditions if c.material == r.item and c.vendor == r.vendor
                        and c.valid_from <= ds.costing_date <= c.valid_to), None)
            chg = None
            if cur and r.price is not None and cur.price:
                chg = str(round_half_up((r.price - cur.price) / cur.price * 100, 1))
            out.append({"item": r.item, "supplier": r.supplier_raw, "known_in_sap": r.vendor is not None,
                        "current": str(cur.price) if cur else None, "quote": str(r.price) if r.price is not None else None,
                        "currency": r.currency, "change_pct": chg, "remark": r.remark, "pending_reply": r.pending_reply,
                        "source": r.source})
    return out
