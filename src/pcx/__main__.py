"""Command line.
  python -m pcx clean [OUT_DIR]        clean the legacy files into usable CSV data (+ issues.csv)
  python -m pcx check                  re-costing reproduces SAP and FY2025 for every product
  python -m pcx explain 200001         comparison + AI explanation in the terminal
  python -m pcx serve                  start the local web page and open the browser
Folders come from the settings (PCX_EXPORTS_DIR / PCX_COMPANY_DIR, .env or the settings file)."""
from __future__ import annotations

import socket
import sys
import threading
import webbrowser
from pathlib import Path

from . import costing, dataset, evidence, settings as cfg


def _ds(s: cfg.Settings) -> dataset.Dataset:
    if not (s.exports_dir and s.company_dir):
        sys.exit("Set PCX_EXPORTS_DIR and PCX_COMPANY_DIR (see .env.example), or run `python -m pcx serve` and use Settings.")
    for name, folder in (("PCX_EXPORTS_DIR", s.exports_dir), ("PCX_COMPANY_DIR", s.company_dir)):
        if not Path(folder).is_dir():
            sys.exit(f"{name} points to a folder that does not exist: {folder}\nFix it in .env (or in the page's Settings).")
    return dataset.load(Path(s.exports_dir), Path(s.company_dir))


def free_port(start: int) -> int:
    for p in range(start, start + 50):
        with socket.socket() as so:
            if so.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("no free port")


def main(argv: list[str]) -> int:
    s = cfg.load()
    cmd = argv[0] if argv else "serve"
    if cmd == "clean":
        ds = _ds(s)
        out = Path(argv[1] if len(argv) > 1 else "output/clean")
        counts = dataset.write_clean(ds, out)
        for k, v in counts.items():
            print(f"{k:24} {v:5} rows")
        from collections import Counter
        for t, n in sorted(Counter(i.type for i in ds.issues).items()):
            print(f"issue {t:28} {n}")
        print(f"Written to {out}")
        return 0
    if cmd == "check":
        ds = _ds(s)
        bad = 0
        for p in sorted(ds.bom):
            for c in costing.reproduction_checks(ds, p):
                print(f"{p} {'OK ' if c['ok'] else 'BAD'} {c['check']}: expected {c['expected']}, got {c['got']}")
                bad += not c["ok"]
        return 1 if bad else 0
    if cmd == "explain":
        from .ai import graph as ai
        ds = _ds(s)
        pack = evidence.build(ds, argv[1])
        print(f"{pack.product} {pack.description}: {pack.old_cost} -> {pack.new_cost} MYR ({pack.change}, {pack.change_pct}%)")
        res = ai.explain(pack, s)
        print(f"\nOutcome: {res.outcome} ({res.status}) {res.message or ''}")
        if res.answer:
            print("\n" + res.answer["summary"])
            for t in res.answer["themes"]:
                print(f"\n[{t['theme']}] {t['explanation']}")
                for fid in t["fact_ids"]:
                    it = next((i for i in res.answer["items"] if i["fact_id"] == fid), None)
                    f = next(x for x in pack.facts if x.id == fid)
                    words = f'"{it["quote"]}"' if it and it.get("quote") else "no reason recorded" if f.kind != "fx" else "exchange rate"
                    print(f"  {fid} {f.item} {f.supplier_name or f.currency or ''}: {words} [{f.source}]")
        print(f"\nModel {res.model}, prompt {res.prompt_version}, tokens {res.tokens_in}/{res.tokens_out}, USD {res.cost_usd}, {res.latency_ms} ms, attempts {res.attempts}")
        return 0 if res.outcome == "answer" else 2
    if cmd == "serve":
        from waitress import serve
        from .web.app import create_app
        port = free_port(s.port)
        url = f"http://127.0.0.1:{port}/"
        print(f"Price change explainer running at {url}  (close this window to stop)")
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
        serve(create_app(), host="127.0.0.1", port=port, threads=8)
        return 0
    print(__doc__)
    return 1


def cli() -> None:
    raise SystemExit(main(sys.argv[1:]))


if __name__ == "__main__":
    cli()
