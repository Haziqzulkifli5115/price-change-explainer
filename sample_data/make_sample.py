"""Cuts a small sample from the legacy folders (SUBMISSION.md 3.6), by script, never by hand:
products 200001, 200004 and 200009 only, with only their items, vendors, price lists and old BOM files.
Excel files are copied unchanged; text files keep every non-data line (headers, page breaks, totals)
and only the data rows of the chosen products / items / vendors. Products 200010-200012 are the
unseen evaluation set and are never included.

    python sample_data/make_sample.py "<legacy folder containing exports and company_files>"
"""
import re
import shutil
import sys
from pathlib import Path

PRODUCTS = {"200001", "200004", "200009"}
src = Path(sys.argv[1])
here = Path(__file__).parent
out_exp, out_co = here / "sap_exports", here / "company_excel"
for d in (out_exp, out_co / "price_lists", out_co / "Old Product Bom"):
    d.mkdir(parents=True, exist_ok=True)
read = lambda p: p.read_text(encoding="cp1252", errors="replace").splitlines(keepends=True)
six = lambda s: s.strip()[-6:]

bom = read(src / "exports" / "SAP_EXPORT_BOM.csv")
items = {six(l.split(";")[3]) for l in bom if re.match(r"^\d{18};", l) and six(l.split(";")[0]) in PRODUCTS}


def keep(lines, test):
    return [l for l in lines if not re.match(r"^\d{10,18}[;\t]", l) or test(l)]


def keep_total(lines):
    # drop the '*' subtotal lines of products that are not in the sample
    return [l for l in lines if not (l.startswith("*") and re.search(r"(\d{18})", l) and six(re.search(r"(\d{18})", l).group(1)) not in PRODUCTS and re.search(r"0000200\d{3}", l))]


for name in ("SAP_EXPORT_BOM.csv", "SAP_EXPORT_COSTED_BOM.csv"):
    lines = keep(read(src / "exports" / name), lambda l: six(l.split(";")[0]) in PRODUCTS)
    (out_exp / name).write_text("".join(keep_total(lines)), encoding="cp1252")
conds = keep(read(src / "exports" / "SAP_EXPORT_PRICE_CONDITIONS.csv"), lambda l: six(l.split(";")[2]) in items)
vendors = {l.split(";")[0] for l in conds if re.match(r"^\d{10};", l)}
(out_exp / "SAP_EXPORT_PRICE_CONDITIONS.csv").write_text("".join(conds), encoding="cp1252")
(out_exp / "SE16_LFA1.txt").write_text("".join(keep(read(src / "exports" / "SE16_LFA1.txt"), lambda l: l.split("\t")[0] in vendors)), encoding="cp1252")
(out_exp / "SE16_MARA.txt").write_text("".join(keep(read(src / "exports" / "SE16_MARA.txt"), lambda l: six(l.split("\t")[0]) in items | PRODUCTS)), encoding="cp1252")
shutil.copyfile(src / "exports" / "SE16_TCURR.txt", out_exp / "SE16_TCURR.txt")
for f in (src / "company_files" / "price_lists").glob("PriceList_*.xlsx"):
    if f.name[10:16] in items:
        shutil.copyfile(f, out_co / "price_lists" / f.name)
for f in (src / "company_files" / "Old Product Bom").glob("OldBOM_FY2025_*.xlsx"):
    if f.name[14:20] in PRODUCTS:
        shutil.copyfile(f, out_co / "Old Product Bom" / f.name)
print(f"sample: {len(PRODUCTS)} products, {len(items)} items, {len(vendors)} vendors")
