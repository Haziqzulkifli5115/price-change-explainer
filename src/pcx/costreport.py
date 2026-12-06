"""Summarises logs/ai-calls.jsonl for submission/cost_estimate.md.   python -m pcx.costreport"""
import json
from collections import defaultdict
from decimal import Decimal

from .ai.graph import log_path
from .ai.prices import PRICES

rows = [json.loads(l) for l in log_path().read_text(encoding="utf-8").splitlines() if l.strip()]
agg = defaultdict(lambda: [0, 0, 0, Decimal(0), 0])
for r in rows:
    a = agg[(r["model"], r["status"])]
    a[0] += 1; a[1] += r["tokens_in"]; a[2] += r["tokens_out"]; a[3] += Decimal(r["cost_usd"]); a[4] += r["latency_ms"]
print(f"{len(rows)} logged calls\nmodel | status | calls | avg in | avg out | avg USD | avg ms")
for (m, s), (n, ti, to, c, ms) in agg.items():
    print(f"{m} | {s} | {n} | {ti // n} | {to // n} | {c / n:.6f} | {ms // n}")
ok = [r for r in rows if r["status"] == "ok"]
if ok:
    ti = sum(r["tokens_in"] for r in ok) / len(ok); to = sum(r["tokens_out"] for r in ok) / len(ok)
    pi, po = PRICES.get(ok[0]["model"], (None, None))
    if pi is not None:
        per = (Decimal(str(ti)) * pi + Decimal(str(to)) * po) / 1_000_000
        print(f"\nok questions {len(ok)}: avg {ti:.0f} in / {to:.0f} out; USD {per:.6f} per question; 200/month = USD {per * 200:.4f}")
