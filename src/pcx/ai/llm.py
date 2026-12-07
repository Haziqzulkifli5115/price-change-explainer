"""The model call. 'openai' uses LangChain's ChatOpenAI with strict JSON-schema output; 'fake' is a
scripted, rule-based stand-in used by the tests and for offline demos (no network, no cost)."""
from __future__ import annotations

from dataclasses import dataclass

SCHEMA = {
    "title": "cost_change_explanation",
    "type": "object",
    "additionalProperties": False,
    "required": ["summary", "themes", "items", "unexplained_fact_ids", "warnings"],
    "properties": {
        "summary": {"type": "string"},
        "themes": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                              "required": ["theme", "fact_ids", "explanation"],
                                              "properties": {"theme": {"type": "string"},
                                                             "fact_ids": {"type": "array", "items": {"type": "string"}},
                                                             "explanation": {"type": "string"}}}},
        "items": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                             "required": ["fact_id", "quote", "comment"],
                                             "properties": {"fact_id": {"type": "string"},
                                                            "quote": {"type": ["string", "null"]},
                                                            "comment": {"type": "string"}}}},
        "unexplained_fact_ids": {"type": "array", "items": {"type": "string"}},
        "warnings": {"type": "array", "items": {"type": "string"}},
    },
}


def strip_control(value):
    """Removes NUL and other control characters a model sometimes emits inside JSON strings: they are
    invisible and would make an exact quote fail. Tabs and new lines are kept."""
    import re
    if isinstance(value, str):
        return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)
    if isinstance(value, list):
        return [strip_control(v) for v in value]
    if isinstance(value, dict):
        return {k: strip_control(v) for k, v in value.items()}
    return value


@dataclass
class LlmResult:
    output: dict | None
    tokens_in: int
    tokens_out: int


class OpenAiClient:
    provider = "openai"

    def __init__(self, model: str, api_key: str, timeout_s: float, base_url: str = "", reasoning_effort: str = ""):
        from langchain_openai import ChatOpenAI
        kwargs = dict(model=model, api_key=api_key, timeout=timeout_s, max_retries=0)
        if base_url:
            kwargs["base_url"] = base_url
        if reasoning_effort:
            kwargs["reasoning_effort"] = reasoning_effort
        self.model = model
        self._chat = ChatOpenAI(**kwargs).with_structured_output(SCHEMA, method="json_schema", strict=True, include_raw=True)

    def call(self, system: str, user: str) -> LlmResult:
        r = self._chat.invoke([("system", system), ("human", user)])
        usage = getattr(r["raw"], "usage_metadata", None) or {}
        return LlmResult(strip_control(r.get("parsed")), int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)))


class FakeClient:
    """Builds a correct answer from the facts by rule. Tests can pass `script` (a list of dicts) to return
    scripted answers instead, e.g. one that obeys a prompt injection."""
    provider = "fake"
    model = "fake-rule-based"

    def __init__(self, script: list[dict] | None = None):
        self.script = list(script or [])
        self.calls = 0

    def call(self, system: str, user: str) -> LlmResult:
        import json
        self.calls += 1
        if self.script:
            return LlmResult(self.script.pop(0), 0, 0)
        data = json.loads(user)
        facts = data["facts"]
        items, unexplained, themes = [], [], {}
        for f in facts:
            if f["kind"] != "supplier_price_change":
                continue
            if f["reason_quality"] == "blank":
                unexplained.append(f["id"])
                themes.setdefault("No reason recorded", []).append(f["id"])
                continue
            items.append({"fact_id": f["id"], "quote": f["reason_text"], "comment": f"Reason given by {f['supplier_name'] or 'the supplier'} ({f['reason_quality']})."})
            themes.setdefault("Supplier reasons", []).append(f["id"])
        fx = [f["id"] for f in facts if f["kind"] == "fx"]
        if fx:
            themes["Exchange rates"] = fx
        return LlmResult({
            "summary": "The material cost changed because several suppliers changed their prices and exchange rates moved. Some changes have no reason recorded.",
            "themes": [{"theme": k, "fact_ids": v, "explanation": "Grouped by the application's rule-based stand-in model."} for k, v in themes.items()],
            "items": items, "unexplained_fact_ids": unexplained,
            "warnings": ["See the data warnings listed below the table."] if data.get("warnings") else [],
        }, 0, 0)
