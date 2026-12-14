"""End-to-end test: every error planted in the demo delivery must be found,
and nothing planted may be missed. Run with:  python -m pytest -q
"""
from pathlib import Path
import sys
import warnings

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

from gp_crs import detect  # noqa: E402
from gp_mapping import suggest_mapping  # noqa: E402
from gp_pipeline import run_check  # noqa: E402
from gp_readers import read_delivery  # noqa: E402
from gp_reference import load_compact  # noqa: E402
from gp_rules import load_rulebook  # noqa: E402

DATA = ROOT


@pytest.fixture(scope="module")
def setup():
    rb = load_rulebook()
    ref = load_compact(DATA / "referens_tumba.gpkg")
    facit = pd.read_csv(DATA / "demo_facit.csv")
    raw = read_delivery(DATA / "demo_leverans_botkyrka.gpkg").combined()
    crs = detect(raw, ref.links, rb["crs_candidates"])
    m = suggest_mapping(raw, rb)
    res = run_check(raw, ref, rb, crs["best"], {k: v["column"] for k, v in m.items()})
    return rb, ref, facit, crs, m, res


def test_crs_detected(setup):
    _, _, _, crs, _, _ = setup
    assert crs["declared"] is None
    assert crs["best"] == 3011


def test_mapping(setup):
    _, _, _, _, m, _ = setup
    assert m["nattyp"]["column"] == "TYP"
    assert m["gatunamn"]["column"] == "GATA"
    assert m["vaghallartyp"]["column"] == "HUVUDMAN"


EXPECT_QA = {
    "glapp": "glapp", "overshoot": "overshoot", "dubblett": "dubblett", "spik": "spik",
    "kort_lank": "kort_lank", "korsning_utan_nod": "korsning_utan_nod",
    "saknar_vaghallare": "saknat_attribut", "saknar_gatunamn": "saknat_attribut",
    "ogiltigt_varde": "ogiltigt_varde",
}


def test_every_planted_qa_error_found(setup):
    _, _, facit, _, _, res = setup
    e = res.errors
    for _, f in facit.iterrows():
        if f.typ not in EXPECT_QA:
            continue
        check = EXPECT_QA[f.typ]
        hit = e[(e.kontroll == check) & (e.objekt.str.contains(f.objekt_id, regex=False) |
                                         e.meddelande.str.contains(f.objekt_id, regex=False))]
        assert len(hit), f"Planterat fel hittades inte: {f.typ} på {f.objekt_id}"


def test_changes_found(setup):
    _, _, facit, _, _, res = setup
    feats = res.cmp.features.set_index("OBJEKT")
    for _, f in facit.iterrows():
        if f.typ == "ny_vag":
            assert feats.loc[f.objekt_id, "status"] == "ny"
        if f.typ == "andrad_geometri":
            assert feats.loc[f.objekt_id, "status"] == "andrad_geometri"
        if f.typ in ("andrat_namn", "andrad_vaghallare"):
            assert feats.loc[f.objekt_id, "n_andringar"] >= 1
        if f.typ == "hastighet_info":
            assert "Hastighetsgräns" in feats.loc[f.objekt_id, "andringar"]
    assert len(res.cmp.removed) >= 1


def test_low_false_positives(setup):
    _, _, facit, _, _, res = setup
    planted = set(facit.objekt_id)
    fel = res.errors[res.errors.niva == "fel"]
    unexpected = [o for o in fel.objekt if not any(p in o for p in planted)]
    assert len(unexpected) <= 2, unexpected
    feats = res.cmp.features
    new_unplanted = feats[(feats.status != "befintlig") & ~feats.OBJEKT.isin(planted)]
    assert len(new_unplanted) == 0, new_unplanted.OBJEKT.tolist()


def test_registration_rows(setup):
    _, _, _, _, _, res = setup
    reg = res.cmp.registration
    assert {"ELEMENT_ID", "START_MEASURE", "END_MEASURE", "DIRECTION", "atgard"} <= set(reg.columns)
    changed = reg[reg.atgard == "ändra värde"]
    assert len(changed) >= 2
    assert changed.START_MEASURE.between(0, 1).all() and changed.END_MEASURE.between(0, 1).all()


def test_dxf_reads_and_maps_network_type():
    rb = load_rulebook()
    raw = read_delivery(DATA / "demo_leverans_botkyrka.dxf").combined()
    m = suggest_mapping(raw, rb)
    assert m["nattyp"]["column"] == "CAD_LAGER"


def test_fixes_make_demo_registration_ready(setup):
    from gp_fix import FixOptions, apply_fixes
    from gp_pipeline import check_std
    rb, ref, facit, _, _, res = setup
    fixed, log = apply_fixes(res.std, ref, res.cmp, rb, FixOptions(), res.aoi)
    after = check_std(fixed, ref, rb, True, res.aoi)
    assert after.summary["fel"] == 0, after.errors[after.errors.niva == "fel"][["kontroll", "objekt"]]
    actions = set(log.atgard)
    for a in ["spik borttagen", "dubblett borttagen", "overshoot kapad", "glapp anslutet",
              "kort länk borttagen", "värde från NVDB"]:
        assert a in actions, a
    # every logged change has a method, so it can be reported to the supplier
    assert log.metod.notna().all()


def test_manual_values_on_new_roads():
    from gp_fix import FixOptions, apply_fixes, manual_candidates
    from gp_pipeline import check_std
    rb = load_rulebook()
    ref = load_compact(DATA / "referens_tumba.gpkg")
    raw = read_delivery(DATA / "demo_leverans_botkyrka.dxf").combined()
    m = suggest_mapping(raw, rb)
    res = run_check(raw, ref, rb, 3011, {k: v["column"] for k, v in m.items()})
    fixed, _ = apply_fixes(res.std, ref, res.cmp, rb, FixOptions(), res.aoi)
    mid = check_std(fixed, ref, rb, True, res.aoi)
    cand = manual_candidates(mid.errors, fixed, rb)
    assert len(cand) >= 1
    manual = {(r.objekt, r.attribut): ("Kommun" if r.attribut == "vaghallartyp" else
                                       "Gång- och cykelbana" if r.attribut == "gcm_typ" else "Asfalt")
              for r in cand.itertuples()}
    fixed2, log2 = apply_fixes(res.std, ref, res.cmp, rb, FixOptions(manual=manual), res.aoi)
    after = check_std(fixed2, ref, rb, True, res.aoi)
    assert after.summary["fel"] == 0
    assert (log2.metod == "manuell").sum() == len(manual)
