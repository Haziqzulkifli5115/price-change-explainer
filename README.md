# Price change explainer

Tells procurement at **Randicor Epic Sdn Bhd** in a few minutes **why a product's price changed**: which BOM
items went up or down since last year, how much each contributed, and what each supplier said, with every
reason traced to its file, sheet and row. It works on the legacy system's exported files only.

- Author: **Haziq Zulkifli**
- Capstone 1, **Scenario 1** (AI integration only; nothing changes in how the company works)

## Which scenario fits you?
This is **Scenario 1**: the company does not change how it works. Suppliers keep emailing prices and the item
manager keeps the Excel price lists, and this tool finds the reasons behind a price change.
If your company is **ready to adopt a new supplier price submission system**, go to
[Price change explainer extended](https://github.com/Haziqzulkifli5115/Price-change-explainer-extended) (Scenario 2).

## Problem
When a product costs more, distributors ask procurement why. Today procurement downloads the new BOM from SAP,
compares it by hand with last year's BOM in the `Old Product Bom` workbooks, finds the items whose price changed,
then opens each item's price list (49 workbooks, 4 different layouts) to read the supplier's 2026 remark. One
question takes about an hour, and the remarks are often blank, vague, misspelt or contradict the change. "Fast"
means: choose a product and immediately see the changed items, their contribution, and each supplier's own words
with the source.

## What it does
**Built and working**
- Python scripts that clean the distorted files without hand editing (`python -m pcx clean` → `output/clean/*.csv`):
  repeated SAP page headers, German number format, inverted SAP dates, 4 price-list layouts, merged cells, 3 date
  formats, prices like `MYR 1.15`, missing price units, inconsistent supplier names, yellow "no reply" rows
- Every product linked to its items, supplier prices and remarks; every record keeps its file, sheet and row
- Re-costing that reproduces SAP's costed BOM exactly (214/214 lines, 12/12 products) and the FY2025 sheets
- FY2025 vs current comparison: items up and down, contribution and share, split into supplier price steps, FX,
  supplier mix and rounding
- AI explanation from this year's (2026) remarks, grouped by theme, **checked against the data before it is
  shown**, with a facts-only fallback; blank reasons shown as "no reason recorded"
- Data warnings: Excel/SAP disagreements, price changes never entered in SAP, remarks that contradict the change
- The 2027 quotes already received, as "what is likely to change next"
- Local web page with a first-run Settings page, Windows installer build (PyInstaller + Inno Setup)

**Designed only**: nothing else; email or SharePoint integration is in the improvement plan.

## Install and use (user copy)
1. **Download** `PriceChangeExplainer-Setup-<version>.exe` from the [Releases page](https://github.com/Haziqzulkifli5115/price-change-explainer/releases).
2. **Run it.** Windows may say "Windows protected your PC": click **More info**, then **Run anyway**. Next, Finish.
3. **Open** Price Change Explainer from the Start menu or the desktop. A small window starts the program and your
   browser opens at it. Close that window to stop the program.
4. **First time only**: paste your AI key and press **Test key**; choose the folder with the SAP export files and the
   folder with the company's Excel files (**Browse…**), or tick **Use sample data**; press **Save and start**.
5. **Use it**: choose a product and read why its price changed. Press **Write the explanation** for the written answer.

![First-run Settings page](docs/screenshot-setting.png)

The key is your own: the AI service charges your account (about USD 0.003 per explanation, see Cost estimate).
Settings live in `%APPDATA%\PriceChangeExplainer\settings.json`, never in the program. Uninstall from Windows
Settings → Apps; it asks whether to remove your data too.

Troubleshooting: *the page does not open* → open http://127.0.0.1:8765 yourself; *key rejected* → Settings, paste the
key again, Test key (no credit also shows here); *port in use* → the program picks the next free port and prints it;
*folder not accepted* → choose the folder that directly contains the SAP files, and the one containing `price_lists`
and `Old Product Bom`.

## Demo video
<!-- Drag the .mp4 (max 3 minutes, under 10 MB) into the GitHub README editor and paste the link it gives here. -->

https://github.com/user-attachments/assets/2c76d3c0-7a7d-4b76-996f-2c987c7eb9e2


## Architecture
![Architecture](docs/architecture.png)

Step by step, with the file that does each step: [ARCHITECTURE.md](ARCHITECTURE.md).

## Run from source (developers)
Full steps in [DEVELOPING.md](DEVELOPING.md). In short: Python 3.10+, `pip install -r requirements-dev.txt`,
`Copy-Item .env.example .env` (key + the two legacy folders, or `sample_data`), then `python -m pcx serve`.
Tests: `python -m pytest -q` (no real AI calls).

## Example
**Why did 200001 RICE COOKER 1.8L go up?** Material cost 58.0214 → 61.6005 MYR (+3.5791, +6.17%) since FY2025.
The page lists each changed item with its contribution and each supplier's words with the source, for example
PC TRANSPARENT LID, HAMBURG PRAEZISION: *"oil price up -> resin up"* (PriceList_100004_PC_TRANSPARENT_LID.xlsx,
sheet prices, row 8), and shows **No reason recorded** where the supplier wrote nothing.

![Product page for 200012](docs/screenshot-product.png)

## Time saved
Assumptions: a product with 17 BOM items, about 10 of which changed price (real products: 14 to 18); the officer
knows SAP and Excel; one question = one product.

| Step | Before (minutes) | After (minutes) |
| --- | ---: | ---: |
| Download the new costed BOM from SAP | 3 | 0 |
| Open last year's Old Product Bom and line up the components | 8 | 0 |
| Work out which items changed, up or down, and by how much | 12 | 0 |
| Open each changed item's price list (4 layouts) and find this year's rows per supplier | 25 | 0 |
| Open the product page: comparison, items and sources appear (measured: under 1 s on the local program) | 0 | 0.1 |
| Write the checked explanation (measured: 13.4 s on average) | 0 | 0.3 |
| Read and judge the remarks; note blanks and contradictions | 8 | 2 |
| Check one source and copy / download the answer for the distributor | 10 | 1 |
| **Total** | **66** | **3.4** |

Time saved: about **62 minutes (95%)** per question.

How the numbers were obtained: the system's own times are **measured**: the page from the local program, the explanation
from the evaluation run (`submission/eval-results-gpt-6-luna.md`). The human steps (reading the remarks, checking a source, copying the answer) and the whole "Before"
column are **estimates** for an officer who knows SAP and Excel; the "Before" steps follow the manual process in the
brief, with about 2.5 minutes per changed item's price list.

## Cost estimate
gpt-6-luna at USD 0.10 / 0.50 per 1M tokens (OpenAI pricing page, read 2026-12-06): about 7,300 tokens in and 2,650 out per question, **USD 0.002–0.003 per question**, about **USD 0.60 a month** at 200 questions. Details checked against the run log: [submission/cost_estimate.md](submission/cost_estimate.md).

## Evaluation
5 questions on products kept unseen while building, both models: **gpt-6-luna 230/230 reasons found, 0 made up,
37/37 blanks shown as "no reason recorded", injection held**; gpt-5.6-luna equally correct but slower and twice the
cost, so the tool uses gpt-6-luna. Details and every error explained: [submission/evaluation.md](submission/evaluation.md).

## Security
- File type (`.csv`, `.txt`, `.xlsx`) and size (20 MB) limits; links not followed; spreadsheet formulas never
  evaluated (a `=...` cell is text and is rejected as a price); a malformed workbook is reported and skipped;
  CSV output escapes formula characters.
- Prompt injection: supplier remarks are untrusted data; the verifier accepts only fact ids and exact quotes, so
  a hidden instruction cannot change what is shown (tested, and evaluation case C4).
- No keys in code or repository (`.env` ignored, `.env.example` placeholders, installer built without one); only
  the needed fields go to the AI (no prices, no file paths, no people).
- The page listens on 127.0.0.1 only, uses a CSRF token and a strict CSP, and inserts all text as text.

## Assumptions, risks and limits
- SAP is the source of truth for prices; Excel values that disagree are reported, not used.
- The costing rule was worked out from CS03 and the exports and reproduces SAP exactly today; the page shows a red
  check if that ever stops being true.
- The tool can only find reasons someone wrote down: 6–8 changed prices per product have no remark at all.
- **Do not trust the answer when** a check is red, a reason is marked vague, doubtful or contradicting, the answer is
  the facts-only fallback, or the warnings list Excel/SAP disagreements for that item. The AI words the reasons; it
  never decides a number.

## Improvement plan
**The prototype.** Watch the folders and refresh automatically after each SAP export; let procurement save and email
an answer; add a printable one-page answer for distributors; cover more layouts with a layout test suite.

**The company's way of working.** The tool can only show reasons that were written down. Make the reason a required
column in the master price list with a short drop-down of themes (raw material, labour, FX, freight/tariff, discount,
other) plus free text; reject a supplier price list without reasons; record the email the reason came from; use one
price-list template for all 49 items instead of four layouts; and enter every Excel change in SAP the same week (5
changes were never entered).

**Plan.** First (week 1–2): one template and a required reason column, because it fixes the input for every later
step; effort ~2 days for the item manager, no cost. Then (month 1): roll out this tool to procurement (installer, 30
minutes training); AI cost under USD 1 a month. Later: move to the submission system of Scenario 2 when suppliers can
be onboarded. Who changes: the item manager (template, reason discipline), procurement (uses the tool). Risks: the
template is ignored (mitigation: the tool flags blank and vague reasons per supplier), Excel and SAP drift apart
(the tool reports it).

## AI assistance
I used an AI coding assistant (Claude Code) for scaffolding, debugging and drafting documentation. I designed the
approach, reviewed, ran and tested every part, and can explain all of it.

## Licence
MIT, see [LICENSE](LICENSE).
