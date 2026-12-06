"""Remark quality rules: is a supplier's reason usable, blank, vague or doubtful?
Kept in one place so the rules are easy to explain and to extend."""
from __future__ import annotations

import re

BLANK = {"", "-", "--", "n/a", "na", "nil", "none", "same"}
VAGUE = {
    "price up", "increase", "increased", "see email", "tbc", "supplier to revert", "general cost increase",
    "cost up across the board", "supplier said cost up", "chasing, no reply yet", "price increase",
    "cost increase", "price revision", "adjustment", "price adjustment",
}
SAYS_UNCHANGED = re.compile(r"\b(unchanged|same as last year|no change)\b", re.I)
SAYS_DOWN = re.compile(r"\b(discount|reduc|lower|down|promo|better price|cheaper|competitive)", re.I)
SAYS_UP = re.compile(r"\b(up|increase|increment|higher|surge|surcharge|naik|tariff|duty)", re.I)


def quality(text: str | None) -> str:
    """'blank' | 'vague' | 'doubtful' (item manager's trailing '?') | 'ok'."""
    if text is None:
        return "blank"
    t = text.strip()
    if t.lower() in BLANK:
        return "blank"
    if t.endswith("?"):
        return "doubtful"
    if t.lower().rstrip(".!") in VAGUE:
        return "vague"
    return "ok"


def contradicts(text: str | None, direction: str) -> bool:
    """True when the words say the opposite of what the price did (e.g. 'Volume discount' on an increase)."""
    if not text:
        return False
    if direction in ("up", "down") and SAYS_UNCHANGED.search(text):
        return True
    if direction == "up" and SAYS_DOWN.search(text) and not SAYS_UP.search(text):
        return True
    if direction == "down" and SAYS_UP.search(text) and not SAYS_DOWN.search(text):
        return True
    return False
