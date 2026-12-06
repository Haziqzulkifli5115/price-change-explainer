"""Parsers for the SAP downloads in the exports folder. By pattern, not by line number: data rows
start with a 10- or 18-digit code; repeated page headers, underlines and '*' total lines are skipped."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
import datetime as dt

from .files import read_text
from .values import code6, sap_date, sap_number, tcurr_date

CODE18 = re.compile(r"^\d{18}$")
CODE10 = re.compile(r"^\d{10}$")


@dataclass(frozen=True)
class BomLine:
    product: str
    position: str
    component: str
    qty: Decimal
    uom: str
    source: str  # "SAP_EXPORT_BOM.csv line 7"


@dataclass(frozen=True)
class CostedLine:
    product: str
    position: str
    component: str
    qty: Decimal
    unit_cost: Decimal
    value: Decimal


@dataclass(frozen=True)
class Condition:
    vendor: str
    material: str
    price_2dp: Decimal  # as printed (rounded to 2 decimals by the export)
    currency: str
    per: int
    valid_from: dt.date
    valid_to: dt.date
    source: str


@dataclass(frozen=True)
class Rate:
    currency: str
    valid_from: dt.date
    rate: Decimal  # MYR per 1 unit of currency


def _rows(path: Path):
    for no, line in enumerate(read_text(path), 1):
        cells = [c.strip() for c in line.split(";")]
        yield no, cells


def bom(path: Path) -> list[BomLine]:
    out = []
    for no, c in _rows(path):
        if len(c) >= 7 and CODE18.match(c[0]) and CODE18.match(c[3]):
            out.append(BomLine(code6(c[0]), c[2], code6(c[3]), sap_number(c[5]), c[6], f"{path.name} line {no}"))
    return out


def costed_bom(path: Path) -> tuple[list[CostedLine], dict[str, Decimal]]:
    lines, totals = [], {}
    for _no, c in _rows(path):
        if len(c) >= 9 and CODE18.match(c[0]) and CODE18.match(c[3]):
            lines.append(CostedLine(code6(c[0]), c[2], code6(c[3]), sap_number(c[5]), sap_number(c[7]), sap_number(c[8])))
        elif c and c[0] == "*" and len(c) > 8:
            m = re.search(r"Material cost (\d{18})", ";".join(c))
            if m:
                totals[code6(m.group(1))] = sap_number(c[8])
    return lines, totals


def conditions(path: Path) -> list[Condition]:
    out = []
    for no, c in _rows(path):
        if len(c) >= 10 and CODE10.match(c[0]) and CODE18.match(c[2]):
            out.append(Condition(c[0], code6(c[2]), sap_number(c[4]), c[5].upper(), int(sap_number(c[6])),
                                 sap_date(c[8]), sap_date(c[9]), f"{path.name} line {no}"))
    return out


def _se16(path: Path) -> list[dict[str, str]]:
    lines = read_text(path)
    header_at = next(i for i, l in enumerate(lines[:10]) if "\t" in l)
    head = [h.strip() for h in lines[header_at].split("\t")]
    return [dict(zip(head, (x.strip() for x in l.split("\t")))) for l in lines[header_at + 1:] if l.strip()]


def vendors(path: Path) -> dict[str, dict[str, str]]:
    """LIFNR -> {name, country, city, currency}."""
    return {r["LIFNR"]: {"name": r["NAME1"], "country": r["LAND1"], "city": r["ORT01"], "currency": r["WAERS"]}
            for r in _se16(path) if CODE10.match(r.get("LIFNR", ""))}


def materials(path: Path) -> dict[str, dict[str, str]]:
    return {code6(r["MATNR"]): {"type": r["MTART"], "group": r["MATKL"], "description": r["MAKTX"], "uom": r["MEINS"]}
            for r in _se16(path) if CODE18.match(r.get("MATNR", ""))}


def rates(path: Path) -> list[Rate]:
    out = []
    for r in _se16(path):
        if r.get("TCURR") != "MYR":
            continue
        ff, tf = Decimal(r.get("FFACT") or "1"), Decimal(r.get("TFACT") or "1")
        out.append(Rate(r["FCURR"], tcurr_date(r["GDATU"]), Decimal(r["UKURS"]) * tf / ff))
    return out
