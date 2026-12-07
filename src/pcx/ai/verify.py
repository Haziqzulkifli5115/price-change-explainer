"""Checks the AI's answer against the evidence pack BEFORE anything is shown. An empty problem list means
verified. This is what stops invented reasons, invented numbers and obeyed prompt injections."""
from __future__ import annotations

import re

from ..evidence import Pack
from .vocabulary import ALLOWED_STEMS, words

DIGIT = re.compile(r"\d")
URL_OR_HTML = re.compile(r"(https?://|www\.|<[a-z/!])", re.I)
MAX = {"summary": 900, "explanation": 500, "comment": 300, "theme": 60, "warning": 400}


def verify(answer: dict | None, pack: Pack) -> list[str]:
    if not isinstance(answer, dict):
        return ["the answer is not a JSON object"]
    problems: list[str] = []
    facts = {f.id: f for f in pack.facts}
    supplier_ids = {f.id for f in pack.facts if f.kind == "supplier_price_change"}
    blank_ids = {f.id for f in pack.facts if f.kind == "supplier_price_change" and f.reason_quality == "blank"}

    # Words that only a supplier used: allowed inside an exact quote, never in the AI's own text.
    names = set()
    for f in pack.facts:
        for t in (f.item_description, f.supplier_name, f.currency, f.item):
            names.update(words(t))
    names.update(words(pack.description))
    supplier_words = {w for f in pack.facts for w in words(f.reason_text)} - ALLOWED_STEMS - names

    def text_ok(where: str, s, limit: int):
        if not isinstance(s, str):
            problems.append(f"{where}: not text")
            return
        if DIGIT.search(re.sub(r"\b[EW]\d+\b", "", s)):  # fact ids like E12 are references, not numbers
            problems.append(f"{where}: contains digits (numbers must come from the application)")
        if URL_OR_HTML.search(s):
            problems.append(f"{where}: contains a link or HTML")
        if len(s) > limit:
            problems.append(f"{where}: too long")
        leaked = sorted(set(words(s)) & supplier_words)
        if leaked:
            problems.append(f"{where}: uses {', '.join(leaked[:5])}, found only in supplier text (only allowed inside a quote)")

    text_ok("summary", answer.get("summary"), MAX["summary"])
    themed: set[str] = set()
    for i, t in enumerate(answer.get("themes") or []):
        text_ok(f"theme {i + 1} name", t.get("theme"), MAX["theme"])
        text_ok(f"theme {i + 1}", t.get("explanation"), MAX["explanation"])
        for fid in t.get("fact_ids") or []:
            if fid not in facts:
                problems.append(f"theme {i + 1}: unknown fact id {fid}")
            themed.add(fid)
    covered: set[str] = set()
    for it in answer.get("items") or []:
        fid = it.get("fact_id")
        if fid not in facts:
            problems.append(f"items: unknown fact id {fid}")
            continue
        covered.add(fid)
        text_ok(f"{fid} comment", it.get("comment"), MAX["comment"])
        q = it.get("quote")
        if q is not None:
            reason = facts[fid].reason_text
            if fid in blank_ids or not reason:
                problems.append(f"{fid}: a quote was given but no reason is recorded")
            elif not isinstance(q, str) or not q.strip() or q not in reason:
                problems.append(f"{fid}: the quote is not the supplier's exact words")
    unexplained = set(answer.get("unexplained_fact_ids") or [])
    for fid in unexplained - set(facts):
        problems.append(f"unexplained: unknown fact id {fid}")
    for fid in sorted(blank_ids):
        if fid not in unexplained:
            problems.append(f"{fid}: no reason is recorded, so it must be listed as unexplained")
        if fid in themed and not any(True for t in answer.get("themes") or [] if fid in (t.get("fact_ids") or []) and "no reason" in str(t.get("theme", "")).lower()):
            problems.append(f"{fid}: a fact with no reason was given a reason theme")
    for fid in sorted(supplier_ids - covered - unexplained):
        problems.append(f"{fid}: a supplier price change is not covered")
    for i, w in enumerate(answer.get("warnings") or []):
        text_ok(f"warning {i + 1}", w, MAX["warning"])
    if pack.warnings and not answer.get("warnings"):
        problems.append("the data warnings were not mentioned")
    return problems
