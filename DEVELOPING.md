# Developing

Python **3.10 or later** (CI uses 3.12), Windows PowerShell.

```powershell
git clone https://github.com/Haziqzulkifli5115/price-change-explainer.git
cd price-change-explainer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # also installs this project (pip install -e .), so `python -m pcx` works
Copy-Item .env.example .env     # your key and the two legacy folders (or sample_data\sap_exports, sample_data\company_excel)
```

| Command | What it does |
| --- | --- |
| `python -m pytest -q` | all tests, on `sample_data/`, **no real AI calls** (a scripted fake model), free |
| `python -m pcx clean` | cleans the legacy files into `output/clean/*.csv` and `issues.csv` |
| `python -m pcx check` | re-costing reproduces SAP and FY2025 for every product |
| `python -m pcx explain 200001` | comparison + AI explanation in the terminal |
| `python -m pcx serve` | local web page on http://127.0.0.1:8765 |
| `python -m pcx.evaluate [--model gpt-5.6-luna]` | evaluation on the unseen products, writes `submission/eval-results-*.md` |
| `python sample_data/make_sample.py "<legacy folder>"` | rebuilds `sample_data/` (products 200001, 200004, 200009) |

## Build the installer

On Windows: `pyinstaller installer\pcx.spec --noconfirm --distpath dist --workpath build`, then
`"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\pcx.iss /DMyVersion=1.0.0` →
`dist\PriceChangeExplainer-Setup-1.0.0.exe`. Automatically: push a tag (`git tag v1.0.0; git push origin v1.0.0`)
and `.github/workflows/release.yml` builds it on a Windows runner and attaches it to the Release.
Test it on a clean Windows PC with no Python.

## Where things live

| To change | Edit |
| --- | --- |
| Prompt | `prompts/explain_v1.md` (new version = new file) |
| Cleaning of the legacy files | `src/pcx/sap.py`, `src/pcx/excel.py`, `src/pcx/dataset.py` |
| Remark quality rules | `src/pcx/remarks.py` |
| Costing rule | `src/pcx/costing.py` |
| Comparison and evidence pack | `src/pcx/evidence.py` |
| AI workflow, verifier, prices | `src/pcx/ai/graph.py`, `verify.py`, `prices.py` |
| Page | `src/pcx/web/` |
| Settings | `src/pcx/settings.py`, `.env.example` |
| Installer | `installer/` |

Work on a branch, commit small, never commit `.env`, keys, `dist/` or company files. Before pushing, both must print nothing:
`git ls-files | Select-String -Pattern '(^|/)\.env$'` and `git grep -n -I -E "sk-[A-Za-z0-9_-]{20,}"`.
