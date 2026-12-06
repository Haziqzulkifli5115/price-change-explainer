"""The explanation workflow, as a LangGraph state graph:

  build_input (code) -> check_cache (code) -> check_budget (code) -> call_llm -> verify (code)
     verify ok            -> answer
     verify failed once   -> call_llm again, told the problems
     failed twice / timeout / error / budget -> fallback (the facts only, no AI)

The AI only writes words. Numbers and sources come from the evidence pack; the verifier checks every
fact id and quote before anything is shown."""
from __future__ import annotations

import datetime as dt
import json
import re
import time
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, TypedDict

from ..evidence import Pack
from ..settings import Settings, data_dir, program_dir
from . import prices
from .verify import verify

OVERALL_S = 30.0


def load_prompt() -> tuple[str, str]:
    text = (program_dir() / "prompts" / "explain_v1.md").read_text(encoding="utf-8")
    head, body = text.split("---", 1)
    return head.split(":", 1)[1].strip(), body.strip()


def ai_input(pack: Pack) -> dict:
    """Only the fields the AI needs: no prices, no file paths, no people."""
    return {
        "product": pack.product, "description": pack.description,
        "direction": "up" if Decimal(pack.change) > 0 else "down" if Decimal(pack.change) < 0 else "same",
        "lines": [{"item": l.item, "description": l.item_description, "direction": l.direction, "fact_ids": l.fact_ids}
                  for l in pack.lines if l.direction != "same"],
        "facts": [{"id": f.id, "kind": f.kind, "item": f.item, "item_description": f.item_description,
                   "supplier_name": f.supplier_name, "currency": f.currency if f.kind == "fx" else None,
                   "direction": f.direction, "reason_text": f.reason_text, "reason_quality": f.reason_quality,
                   "flags": f.flags} for f in pack.facts],
        # Warnings without their file references: the AI needs the problem, not the path.
        "warnings": [re.sub(r"\s*\[[^\]]*\]$", "", w) for w in pack.warnings],
    }


def log_path() -> Path:
    import sys
    base = data_dir() if getattr(sys, "frozen", False) else program_dir()
    p = base / "logs" / "ai-calls.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def spent_today_usd() -> Decimal:
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date().isoformat()
    total = Decimal(0)
    p = log_path()
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if str(d.get("time_myt", "")).startswith(today):
                total += Decimal(str(d.get("cost_usd", "0")))
    return total


_CACHE: dict[str, dict] = {}


class State(TypedDict, total=False):
    pack: Any
    request_id: str
    started: float
    prompt_version: str
    system: str
    user: str
    answer: dict | None
    problems: list[str]
    attempts: list[dict]
    outcome: str
    status: str
    message: str | None
    cached: bool


@dataclass
class ExplainResult:
    outcome: str  # answer | fallback
    status: str  # ok | cache_hit | verify_failed | timeout | error | cost_cap | not_configured
    message: str | None
    answer: dict | None
    pack: Pack
    model: str
    prompt_version: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: str = "0"
    latency_ms: int = 0
    attempts: int = 0
    request_id: str = ""
    problems: list[list[str]] = field(default_factory=list)


FALLBACK = {
    "not_configured": "No AI key is set: showing the facts only. Open Settings to add your key.",
    "cost_cap": "Today's AI budget is used up: showing the facts only.",
    "timeout": "The AI took too long: showing the facts only.",
    "verify_failed": "The AI's answer did not match the data, so it is not shown: showing the facts only.",
    "error": "The AI service is not available right now: showing the facts only.",
    "auth": "The AI key was rejected. Open Settings and check your key: showing the facts only.",
    "quota": "The AI account has no credits left: showing the facts only.",
}


def _classify(err: Exception) -> tuple[str, bool]:
    """(status, retry?) Retries only on rate limits, server errors and network errors."""
    text = f"{type(err).__name__} {err}".lower()
    code = getattr(err, "status_code", None)
    if "insufficient_quota" in text or "no credits" in text or "quota" in text:
        return "quota", False
    if code == 401 or "authentication" in text or "incorrect api key" in text:
        return "auth", False
    if "timeout" in text or "timed out" in text:
        return "timeout", True
    if code in (429, 500, 502, 503, 504) or "connection" in text or "ratelimit" in text:
        return "error", True
    return "error", False


def build_graph(client, settings: Settings):
    from langgraph.graph import END, StateGraph

    def build_input(s: State) -> State:
        version, system = load_prompt()
        return {"prompt_version": version, "system": system,
                "user": json.dumps(ai_input(s["pack"]), ensure_ascii=False), "attempts": [], "problems": []}

    def check_cache(s: State) -> State:
        key = f"{s['pack'].hash}|{s['prompt_version']}|{client.model if client else settings.model}"
        if key in _CACHE:
            return {"answer": _CACHE[key], "outcome": "answer", "status": "cache_hit", "cached": True}
        return {"cached": False}

    def check_budget(s: State) -> State:
        if client is None:
            return {"outcome": "fallback", "status": "not_configured", "message": FALLBACK["not_configured"]}
        if spent_today_usd() >= Decimal(str(settings.daily_cost_cap_usd)):
            return {"outcome": "fallback", "status": "cost_cap", "message": FALLBACK["cost_cap"]}
        return {}

    def call_llm(s: State) -> State:
        user = s["user"]
        if s.get("problems"):
            user += "\n\nYour previous answer was rejected for these problems; fix them:\n- " + "\n- ".join(s["problems"][:20])
        attempts = list(s.get("attempts") or [])
        tries = 0
        while True:
            if time.monotonic() - s["started"] > OVERALL_S:
                return {"outcome": "fallback", "status": "timeout", "message": FALLBACK["timeout"], "attempts": attempts}
            t0 = time.monotonic()
            try:
                r = client.call(s["system"], user)
                attempts.append({"tokens_in": r.tokens_in, "tokens_out": r.tokens_out, "ms": int((time.monotonic() - t0) * 1000), "problems": [], "error": None})
                return {"answer": r.output, "attempts": attempts}
            except Exception as e:  # noqa: BLE001 - every failure must end in the fallback
                status, retry = _classify(e)
                msg = str(e).replace(settings.api_key, "[key]") if settings.api_key else str(e)
                attempts.append({"tokens_in": 0, "tokens_out": 0, "ms": int((time.monotonic() - t0) * 1000), "problems": [], "error": msg[:300]})
                tries += 1
                if not retry or tries > settings.max_retries:
                    return {"outcome": "fallback", "status": status if status in FALLBACK else "error", "message": FALLBACK.get(status, FALLBACK["error"]), "attempts": attempts}
                time.sleep(min(2 ** tries, 4))

    def check(s: State) -> State:
        problems = verify(s.get("answer"), s["pack"])
        attempts = list(s["attempts"])
        attempts[-1] = {**attempts[-1], "problems": problems}
        if not problems:
            _CACHE[f"{s['pack'].hash}|{s['prompt_version']}|{client.model}"] = s["answer"]
            return {"problems": [], "outcome": "answer", "status": "ok", "attempts": attempts}
        if len(attempts) >= 2:
            return {"problems": problems, "outcome": "fallback", "status": "verify_failed", "message": FALLBACK["verify_failed"], "attempts": attempts}
        return {"problems": problems, "attempts": attempts}

    def answer(s: State) -> State:
        return {}

    def fallback(s: State) -> State:
        return {"answer": None}

    g = StateGraph(State)
    for name, fn in [("build_input", build_input), ("check_cache", check_cache), ("check_budget", check_budget),
                     ("call_llm", call_llm), ("verify", check), ("answer", answer), ("fallback", fallback)]:
        g.add_node(name, fn)
    g.set_entry_point("build_input")
    g.add_edge("build_input", "check_cache")
    g.add_conditional_edges("check_cache", lambda s: "answer" if s.get("cached") else "check_budget", ["answer", "check_budget"])
    g.add_conditional_edges("check_budget", lambda s: "fallback" if s.get("outcome") == "fallback" else "call_llm", ["fallback", "call_llm"])
    g.add_conditional_edges("call_llm", lambda s: "fallback" if s.get("outcome") == "fallback" else "verify", ["fallback", "verify"])
    g.add_conditional_edges("verify", lambda s: {"answer": "answer", "fallback": "fallback"}.get(s.get("outcome") or "", "call_llm"),
                            ["answer", "fallback", "call_llm"])
    g.add_edge("answer", END)
    g.add_edge("fallback", END)
    return g.compile()


def make_client(settings: Settings):
    from .llm import FakeClient, OpenAiClient
    if settings.provider == "fake":
        return FakeClient()
    if not settings.api_key:
        return None
    return OpenAiClient(settings.model, settings.api_key, settings.timeout_s, settings.base_url, settings.reasoning_effort)


def explain(pack: Pack, settings: Settings, client=None, log: bool = True) -> ExplainResult:
    client = client if client is not None else make_client(settings)
    graph = build_graph(client, settings)
    rid = str(uuid.uuid4())
    t0 = time.monotonic()
    s = graph.invoke({"pack": pack, "request_id": rid, "started": t0})
    model = client.model if client else settings.model
    attempts = s.get("attempts") or []
    tin = sum(a["tokens_in"] for a in attempts)
    tout = sum(a["tokens_out"] for a in attempts)
    cost = prices.cost_usd(model, tin, tout) if client and client.provider != "fake" else Decimal(0)
    res = ExplainResult(outcome=s.get("outcome") or "fallback", status=s.get("status") or "error", message=s.get("message"),
                        answer=s.get("answer") if s.get("outcome") == "answer" else None, pack=pack, model=model,
                        prompt_version=s.get("prompt_version", ""), tokens_in=tin, tokens_out=tout, cost_usd=str(cost),
                        latency_ms=int((time.monotonic() - t0) * 1000), attempts=len(attempts), request_id=rid,
                        problems=[a.get("problems", []) for a in attempts])
    if log:
        record = {"time_myt": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds"),
                  "request_id": rid, "product": pack.product, "prompt_version": res.prompt_version, "provider": getattr(client, "provider", settings.provider),
                  "model": model, "status": res.status, "outcome": res.outcome, "tokens_in": tin, "tokens_out": tout,
                  "cost_usd": str(cost), "latency_ms": res.latency_ms, "evidence_hash": pack.hash, "attempts": attempts,
                  "input": json.loads(s.get("user", "{}") or "{}"), "output": res.answer}
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    return res
