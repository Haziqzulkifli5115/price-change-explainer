# Architecture and data flow

![Architecture](docs/architecture.png)

Diagram source: [docs/architecture.dot](docs/architecture.dot). Nothing in the legacy system changes:
suppliers keep emailing, the item manager keeps the Excel price lists, and the program only **reads**
the exported files. It never connects to the SAP database.

## What comes from the legacy system (read only)

| File | Used for |
| --- | --- |
| `exports/SAP_EXPORT_BOM.csv` | product → component lines and quantities |
| `exports/SAP_EXPORT_COSTED_BOM.csv` | SAP's current unit costs and material cost (must be reproduced) |
| `exports/SAP_EXPORT_PRICE_CONDITIONS.csv` | every vendor's price history, price unit, validity |
| `exports/SE16_LFA1.txt`, `SE16_MARA.txt`, `SE16_TCURR.txt` | vendors, materials, exchange rates |
| `company_files/price_lists/*.xlsx` | full-precision prices and the supplier remarks (2026 reasons, 2027 quotes) |
| `company_files/Old Product Bom/*.xlsx` | last year's (FY2025) costing per product |

## From the files to one answer

| # | Step | File |
| --- | --- | --- |
| 1 | Read and clean the SAP lists by pattern (page breaks, German numbers, inverted dates) | `src/pcx/sap.py`, `src/pcx/values.py` |
| 2 | Read the 49 price lists (4 layouts detected by header, merged cells filled down, 3 date forms, `MYR 1.15` prices, yellow = pending) and the 12 old BOMs (merged cells, one row per supplier) | `src/pcx/excel.py` |
| 3 | Map supplier names to SAP vendors (first word), take full-precision prices, SAP wins on disagreement, flag every issue; `python -m pcx clean` writes the usable data to CSV | `src/pcx/dataset.py` |
| 4 | Re-cost each product with SAP's rule and check it reproduces SAP today and the FY2025 sheet | `src/pcx/costing.py` |
| 5 | Compare FY2025 with today line by line; split each change into supplier price steps, FX, supplier mix and rounding; build the evidence pack (facts with the exact remark and file/sheet/row) | `src/pcx/evidence.py` |
| 6 | LangGraph: cache → daily budget → model (structured JSON) → verifier → answer, one retry, or facts-only fallback; every call logged | `src/pcx/ai/graph.py`, `llm.py`, `verify.py`, `prompts/explain_v1.md` |
| 7 | Show one answer per product: changed items, contributions, quotes with sources, warnings, 2027 outlook | `src/pcx/web/app.py`, `templates/product.html` |

## Where the AI is called and how its answer is checked

The AI is called from `src/pcx/ai/graph.py` only. It receives the facts' ids, items, supplier names,
directions, remark words and quality, and the warnings: **no prices, no file paths, no people**. The
verifier (`src/pcx/ai/verify.py`) rejects an answer when a fact id does not exist, a quote is not an exact
substring of that fact's remark, a blank reason is quoted or not listed as unexplained, a changed
supplier price is not covered, or the AI wrote digits (numbers always come from code). The page shows
numbers and sources from the evidence pack, and the AI's words only after they pass.

## Protection points

- **Key**: environment / `.env` (developers) or `%APPDATA%\PriceChangeExplainer\settings.json` (installed),
  never in the repository, the installer, the log or the page (the page only shows the last four characters).
- **Prompt injection**: remarks are a JSON string field marked untrusted in the prompt; anything the model
  says that is not a fact id or an exact quote is rejected (tested in `tests/test_ai.py`, evaluation case C4).
- **Files**: only `.csv`, `.txt`, `.xlsx`, at most 20 MB, links not followed; formulas are never evaluated
  (a `=...` cell is treated as text and rejected as a price); CSV output escapes formula characters.
- **Web page**: served on 127.0.0.1 only and refuses other addresses; CSRF token on every POST; CSP without
  inline scripts; all supplier and AI text inserted as text, never HTML.

## Two layouts

| | From source (developers) | Installed (Windows) |
| --- | --- | --- |
| Start | `python -m pcx serve` | Start-menu shortcut → `PriceChangeExplainer.exe` (bundled Python), opens the browser |
| Settings | `.env` / environment variables | first-run Settings page → `%APPDATA%\PriceChangeExplainer\settings.json` |
| Data | the folders in `.env`, or `sample_data/` | the folders chosen in Settings, or **Use sample data** (bundled, read only) |
| Files it writes | `output/clean/*.csv`, `logs/ai-calls.jsonl` | `%APPDATA%\PriceChangeExplainer\logs\ai-calls.jsonl` |
