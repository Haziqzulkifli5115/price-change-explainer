from decimal import Decimal

from pcx import costing, dataset, evidence


def test_sample_loads_with_provenance(ds):
    assert sorted(ds.bom) == ["200001", "200004", "200009"]
    assert all(r.file and r.sheet and r.row for r in ds.price_rows)
    assert {r.layout for r in ds.price_rows} == {"A", "B", "C", "D"}
    assert any(i.type == "unknown_supplier" for i in ds.issues)  # flagged, not dropped
    assert any(r.vendor is None for r in ds.price_rows)


def test_full_precision_price_and_sap_wins(ds):
    # 4-decimal prices come from Excel when they round to SAP's 2-decimal value
    assert any(c.price_source == "excel" and c.price != c.price.quantize(Decimal("0.01")) for c in ds.conditions)
    srcs = {c.price_source for c in ds.conditions}
    assert srcs <= {"excel", "sap"} and "excel" in srcs


def test_recosting_reproduces_sap_and_fy2025(ds):
    for p in ds.bom:
        for check in costing.reproduction_checks(ds, p):
            assert check["ok"], check
    lines = {l.position: l for l in ds.costed["200001"]}
    for l in costing.cost_product(ds, "200001", ds.costing_date).lines:
        assert (l.unit_cost, l.value) == (lines[l.position].unit_cost, lines[l.position].value)


def test_worked_example_100005(ds):
    line = next(l for l in costing.cost_product(ds, "200001", ds.costing_date).lines if l.component == "100005")
    assert line.unit_cost == Decimal("0.70012")


def test_parts_add_up_and_blanks_unexplained(ds):
    for p in ds.bom:
        pack = evidence.build(ds, p)
        assert sum(Decimal(l.contribution) for l in pack.lines) == Decimal(pack.change)
        for l in pack.lines:
            parts = sum(Decimal(x) for x in (l.price_effect, l.fx_effect, l.mix_effect, l.rounding_effect))
            assert abs(parts - Decimal(l.contribution)) <= Decimal("0.0002")
        assert all(f.source for f in pack.facts)
    pack = evidence.build(ds, "200001")
    assert pack.change == "3.5791"
    assert any(f.reason_quality == "blank" for f in pack.facts)


def test_clean_writes_csv_with_formula_guard(ds, tmp_path):
    counts = dataset.write_clean(ds, tmp_path)
    assert counts["price_list_rows.csv"] == len(ds.price_rows)
    assert dataset._csv_safe("=1+1") == "'=1+1"
