"""Local web page (Flask), served on 127.0.0.1 only: product list, product page with the comparison,
the checked AI answer (or the facts-only fallback), the 2027 outlook and the first-run settings pop-up."""
from __future__ import annotations

import csv
import re
import io
import secrets
import threading
from decimal import Decimal
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, session, url_for

from .. import dataset, evidence, settings as cfg
from ..ai import graph as ai

_lock = threading.Lock()
_state: dict = {"key": None, "ds": None, "error": None}


def sample_dirs() -> tuple[Path, Path]:
    base = cfg.program_dir() / "sample_data"
    return base / "sap_exports", base / "company_excel"


def get_dataset(s: cfg.Settings):
    key = (s.exports_dir, s.company_dir)
    with _lock:
        if _state["key"] != key:
            try:
                _state.update(key=key, ds=dataset.load(Path(s.exports_dir), Path(s.company_dir)), error=None)
            except Exception as e:  # shown on the page in plain words
                _state.update(key=key, ds=None, error=f"The data folders could not be read: {e}")
        return _state["ds"], _state["error"]


def folder_summary(path: str, kind: str) -> tuple[bool, str]:
    p = Path(path)
    if not path or not p.is_dir():
        return False, "This folder does not exist."
    if kind == "exports":
        need = ["SAP_EXPORT_BOM.csv", "SAP_EXPORT_COSTED_BOM.csv", "SAP_EXPORT_PRICE_CONDITIONS.csv", "SE16_LFA1.txt", "SE16_MARA.txt", "SE16_TCURR.txt"]
        missing = [n for n in need if not (p / n).exists()]
        return (not missing), ("Found all 6 SAP export files." if not missing else f"Missing: {', '.join(missing)}")
    pl = list((p / "price_lists").glob("PriceList_*.xlsx")) if (p / "price_lists").is_dir() else []
    ob = list((p / "Old Product Bom").glob("OldBOM_*.xlsx")) if (p / "Old Product Bom").is_dir() else []
    ok = bool(pl and ob)
    return ok, f"Found {len(pl)} price lists and {len(ob)} old product BOM files." if ok else "Expected the folders 'price_lists' and 'Old Product Bom' with Excel files."


def cost_bridge(pack, top: int = 7) -> dict:
    """The cost bridge: FY2025 cost, each item's push up or down (largest first, the rest grouped),
    today's cost. Positions are percentages of an axis that starts just below the lowest running total,
    so a 6 % change is visible; the page says where the axis starts."""
    old, new = Decimal(pack.old_cost), Decimal(pack.new_cost)
    moved = sorted([l for l in pack.lines if Decimal(l.contribution) != 0], key=lambda l: abs(Decimal(l.contribution)), reverse=True)
    steps = [{"label": f"{l.item} {l.item_description or ''}".strip(), "value": Decimal(l.contribution), "anchor": l.item} for l in moved[:top]]
    rest = moved[top:]
    if rest:
        steps.append({"label": f"{len(rest)} other items", "value": sum((Decimal(l.contribution) for l in rest), Decimal(0)), "anchor": None})
    running, points = old, [old]
    for st in steps:
        st["start"] = running
        running += st["value"]
        st["end"] = running
        points.append(running)
    lo, hi = min(points + [new]), max(points + [new])
    span = (hi - lo) or Decimal(1)
    axis_min = lo - span * Decimal("0.6")
    axis_max = hi + span * Decimal("0.08")
    pct = lambda v: float((v - axis_min) / (axis_max - axis_min) * 100)
    rows = [{"kind": "total", "label": "FY2025 costing", "left": 0.0, "width": pct(old), "value": old}]
    for st in steps:
        a, b = sorted((st["start"], st["end"]))
        rows.append({"kind": "up" if st["value"] > 0 else "down", "label": st["label"], "anchor": st["anchor"],
                     "left": pct(a), "width": max(pct(b) - pct(a), 0.4), "value": st["value"]})
    rows.append({"kind": "total", "label": "Current SAP costing", "left": 0.0, "width": pct(new), "value": new})
    return {"rows": rows, "axis_min": axis_min.quantize(Decimal("0.01"))}


ACRONYMS = {"PC", "PP", "PCB", "LED", "NTC", "ABS", "LDPE", "SS", "MYR", "USD", "EUR", "CNY", "SDN", "BHD", "JSC", "CO", "LTD"}
SPECIAL = {"GMBH": "GmbH"}


def nice_name(text) -> str:
    """'PC TRANSPARENT LID' -> 'PC Transparent Lid', 'SLOW COOKER 3.5L' -> 'Slow Cooker 3.5L',
    'TRIAC BTA16' -> 'Triac BTA16'. Words with digits and known abbreviations stay in capitals."""
    if not text:
        return ""
    words = []
    for w in str(text).split():
        core = w.strip("().,")
        if core.upper() in SPECIAL:
            words.append(SPECIAL[core.upper()])
        elif any(ch.isdigit() for ch in w) or core.upper() in ACRONYMS:
            words.append(w.upper())
        else:
            words.append(re.sub(r"[A-Za-z]+", lambda m: m.group(0).capitalize(), w.lower()))
    return " ".join(words)


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.jinja_env.filters["nice"] = nice_name
    app.secret_key = secrets.token_hex(32)
    app.config.update(MAX_CONTENT_LENGTH=16 * 1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict")

    @app.before_request
    def local_only_and_csrf():
        if request.remote_addr not in ("127.0.0.1", "::1"):
            abort(403)
        session.setdefault("csrf", secrets.token_urlsafe(24))
        if request.method == "POST" and request.headers.get("X-CSRF") != session["csrf"] and request.form.get("csrf") != session["csrf"]:
            abort(403)

    @app.after_request
    def headers(resp: Response):
        resp.headers.update({
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
        return resp

    @app.context_processor
    def common():
        return {"csrf": session.get("csrf", "")}

    @app.route("/")
    def index():
        s = cfg.load()
        if not s.configured:
            return redirect(url_for("setup"))
        ds, err = get_dataset(s)
        if err:
            return render_template("error.html", message=err), 500
        rows = []
        for p in sorted(ds.bom):
            ob = ds.old_boms.get(p)
            new = ds.costed_totals.get(p)
            old = ob.total_material if ob else None
            pct = (new - old) / old * 100 if old and new is not None else None
            rows.append({"code": p, "description": ds.product_description(p), "old": old, "new": new,
                         "change": (new - old) if old and new is not None else None, "pct": pct})
        rows.sort(key=lambda r: r["pct"] if r["pct"] is not None else Decimal(-999), reverse=True)
        top = max((abs(r["pct"]) for r in rows if r["pct"] is not None), default=Decimal(1)) or Decimal(1)
        for r in rows:
            r["bar"] = float(abs(r["pct"]) / top * 100) if r["pct"] is not None else 0
        return render_template("index.html", rows=rows, issues=len(ds.issues), s=s, costing_date=ds.costing_date)

    @app.route("/product/<code>")
    def product(code: str):
        s = cfg.load()
        ds, err = get_dataset(s)
        if err or ds is None:
            return render_template("error.html", message=err or "No data."), 500
        if code not in ds.bom or code not in ds.old_boms:
            abort(404)
        pack = evidence.build(ds, code)
        facts = {f.id: f for f in pack.facts}
        lines = sorted([l for l in pack.lines if l.direction != "same"], key=lambda l: Decimal(l.contribution), reverse=True)
        return render_template("product.html", pack=pack, facts=facts, lines=lines, bridge=cost_bridge(pack), outlook=evidence.outlook_2027(ds, code),
                               D=Decimal, s=s)

    @app.post("/api/explain/<code>")
    def explain(code: str):
        s = cfg.load()
        ds, err = get_dataset(s)
        if err or ds is None or code not in ds.bom:
            abort(404)
        res = ai.explain(evidence.build(ds, code), s)
        return jsonify({"outcome": res.outcome, "status": res.status, "message": res.message, "answer": res.answer,
                        "model": res.model, "tokens_in": res.tokens_in, "tokens_out": res.tokens_out,
                        "cost_usd": res.cost_usd, "latency_ms": res.latency_ms, "prompt_version": res.prompt_version})

    @app.route("/product/<code>.csv")
    def product_csv(code: str):
        s = cfg.load()
        ds, _ = get_dataset(s)
        if ds is None or code not in ds.bom:
            abort(404)
        pack = evidence.build(ds, code)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["item", "description", "direction", "old unit cost", "new unit cost", "contribution MYR", "share %",
                    "supplier", "old price", "new price", "currency", "effective", "supplier's words", "reason quality", "source"])
        safe = dataset._csv_safe
        for l in pack.lines:
            for fid in l.fact_ids or [None]:
                f = next((x for x in pack.facts if x.id == fid), None)
                w.writerow([safe(x) for x in [l.item, l.item_description, l.direction, l.old_unit_cost, l.new_unit_cost, l.contribution,
                            l.share_pct, f and f.supplier_name, f and f.old_price, f and f.new_price, f and f.currency,
                            f and f.effective_date, f and f.reason_text, f and f.reason_quality, f and f.source]])
        return Response(buf.getvalue(), mimetype="text/csv", headers={"Content-Disposition": f"attachment; filename=price-change-{code}.csv"})

    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        s = cfg.load()
        message, checks = None, {}
        if request.method == "POST":
            f = request.form
            use_sample = f.get("use_sample") == "1"
            exp, comp = (str(x) for x in sample_dirs()) if use_sample else (f.get("exports", "").strip(), f.get("company", "").strip())
            ok1, m1 = folder_summary(exp, "exports")
            ok2, m2 = folder_summary(comp, "company")
            checks = {"exports": m1, "company": m2}
            key = f.get("api_key", "").strip() or s.api_key
            if ok1 and ok2 and key:
                values = {"PCX_EXPORTS_DIR": exp, "PCX_COMPANY_DIR": comp, "LLM_API_KEY": key,
                          "LLM_MODEL": f.get("model", "").strip() or s.model}
                cfg.save(values)
                return redirect(url_for("index"))
            message = "Please fix the items below." if key else "Enter your AI key and press Test key first."
        return render_template("setup.html", s=s, message=message, checks=checks)

    @app.post("/api/test-key")
    def test_key():
        key = (request.get_json(silent=True) or {}).get("api_key", "").strip() or cfg.load().api_key
        model = (request.get_json(silent=True) or {}).get("model", "").strip() or cfg.load().model
        if not key:
            return jsonify({"ok": False, "message": "Enter a key first."})
        try:
            from langchain_openai import ChatOpenAI
            s = cfg.load()
            kw = {"base_url": s.base_url} if s.base_url else {}
            ChatOpenAI(model=model, api_key=key, timeout=15, max_retries=0, max_tokens=5, **kw).invoke("Reply with OK")
            return jsonify({"ok": True, "message": "The key works."})
        except Exception as e:  # noqa: BLE001
            text = str(e).lower()
            why = "no credits on this account" if "quota" in text or "credit" in text else "the key was rejected" if "401" in text or "api key" in text else "the AI service could not be reached"
            return jsonify({"ok": False, "message": f"The key test failed: {why}."})

    @app.post("/api/pick-folder")
    def pick_folder():
        """Opens the system folder dialog on this computer (the server is the user's own PC)."""
        try:
            import tkinter
            from tkinter import filedialog
            root = tkinter.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.askdirectory(title="Choose the folder")
            root.destroy()
        except Exception:  # noqa: BLE001 - no display: the user types the path instead
            path = ""
        return jsonify({"path": path})

    @app.errorhandler(404)
    def not_found(_):
        return render_template("error.html", message="That product or page does not exist."), 404

    @app.errorhandler(413)
    def too_large(_):
        return render_template("error.html", message="The request is too large."), 413

    return app
