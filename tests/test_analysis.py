"""Analisi dei risultati (issue #22): ogni funzione su valori noti, senza rete."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from pipeline import analysis, osm
from pipeline.config import ANALYSIS, HOURS_PER_YEAR, Assumptions
from pipeline.estimate import estimate

FIXTURES = Path(__file__).parent / "fixtures"
A = Assumptions()
CI = 300.0


def feat(i, mw, op="", kind="building", conf="media", lon=10.0, lat=45.0, fp=1000, low=None, high=None):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {"id": i, "operator": op, "kind": kind, "confidence": conf, "footprint_m2": fp,
                           "it_mw": {"low": mw / 2 if low is None else low, "central": mw, "high": mw * 2 if high is None else high},
                           "tco2_y": {"low": 0, "central": mw * 1000, "high": 0}}}


def t(mw, k):
    """t CO2/anno di una potenza IT con carico e PUE sul valore k: la formula di docs/riferimenti/calcolo.md."""
    lf, pue = getattr(A.load_factor, k), getattr(A.pue, k)
    return mw * lf * pue * HOURS_PER_YEAR * CI / 1000


# ---------- somme ----------

def test_subtotal_follows_the_national_rule():
    fs = [feat("w1", 10), feat("w2", 30)]
    cal = analysis.subtotal(fs, A, CI, calibrated=True)
    assert cal["it_mw"] == {"low": 40.0, "central": 40.0, "high": 40.0}         # la potenza della somma è un dato
    assert cal["tco2_y"]["low"] == pytest.approx(t(40, "low"), abs=1)
    assert cal["tco2_y"]["high"] == pytest.approx(t(40, "high"), abs=1)
    unc = analysis.subtotal(fs, A, CI, calibrated=False)
    assert unc["it_mw"] == {"low": 20.0, "central": 40.0, "high": 80.0}         # si sommano anche basso e alto
    assert unc["tco2_y"]["low"] == pytest.approx(t(20, "low"), abs=1)
    assert unc["tco2_y"]["central"] == pytest.approx(t(40, "central"), abs=1)


@pytest.mark.parametrize("calibrated", [True, False])
def test_groups_add_up_to_the_total_and_keep_unattributed(calibrated):
    fs = [feat("w1", 10, "Aruba S.p.A."), feat("w2", 30, "ARUBA spa"), feat("w3", 5, ""), feat("w4", 7, "Equinix")]
    groups = analysis.group(fs, lambda p: analysis.normalize_operator(p["operator"]), a=A, ci_g_kwh=CI, calibrated=calibrated)
    assert [(g["key"], g["sites"]) for g in groups] == [("aruba", 2), ("equinix", 1), (analysis.UNATTRIBUTED, 1)]
    total = analysis.subtotal(fs, A, CI, calibrated)
    sums = {k: sum(g["tco2_y"][k] for g in groups) for k in ("low", "central", "high")}
    assert sums["central"] == pytest.approx(total["tco2_y"]["central"], abs=len(groups))
    if calibrated:       # i gruppi non possono stare tutti al minimo o al massimo insieme (issue #115)
        assert sums["low"] < total["tco2_y"]["low"] and sums["high"] > total["tco2_y"]["high"]
    else:
        assert [sums[k] for k in ("low", "high")] == pytest.approx([total["tco2_y"][k] for k in ("low", "high")], abs=len(groups))
    assert sum(g["share"] for g in groups) == pytest.approx(1.0, abs=1e-3)


# ---------- operatori ----------

@pytest.mark.parametrize("raw, key", [
    ("Aruba S.p.A.", "aruba"), ("aruba spa", "aruba"), ("ARUBA s.r.l", "aruba"),
    ("Équinix, Inc.", "equinix"), ("Data4 Italia", "data4 italia"), ("e-shelter", "e shelter"),
    ("Telco", "telco"), ("", ""), (None, ""), ("中国电信", "中国电信"), ("中国联通", "中国联通"), ("Теле2®", "теле2"),
])
def test_normalize_operator(raw, key):
    assert analysis.normalize_operator(raw) == key


def test_operator_label_is_the_most_frequent_spelling():
    fs = [feat("w1", 1, "Aruba S.p.A."), feat("w2", 1, "Aruba S.p.A."), feat("w3", 1, "ARUBA spa")]
    (g,) = analysis.group(fs, lambda p: analysis.normalize_operator(p["operator"]), analysis._operator_label)
    assert g["label"] == "Aruba S.p.A." and g["sites"] == 3


# ---------- regioni ----------

REGIONS = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "properties": {"region": "Quadrata"},
     "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
                                                     [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]]]}},
    {"type": "Feature", "properties": {"region": "Isole"},
     "geometry": {"type": "MultiPolygon", "coordinates": [[[[20, 0], [21, 0], [21, 1], [20, 1], [20, 0]]],
                                                          [[[30, 0], [31, 0], [31, 1], [30, 1], [30, 0]]]]}},
]}


@pytest.mark.parametrize("lon, lat, region", [
    (1, 1, "Quadrata"), (5, 5, ""),          # nel foro: fuori
    (30.5, 0.5, "Isole"), (50, 50, ""),
])
def test_region_of(lon, lat, region):
    assert analysis.region_of(lon, lat, REGIONS) == region


def test_sites_outside_every_region_are_unattributed():
    fs = [feat("w1", 10, lon=1, lat=1), feat("w2", 5, lon=50, lat=50)]
    where = {f["properties"]["id"]: analysis.region_of(*f["geometry"]["coordinates"], REGIONS) for f in fs}
    groups = analysis.group(fs, lambda p: where[p["id"]])
    assert [(g["key"], g["sites"]) for g in groups] == [("Quadrata", 1), (analysis.UNATTRIBUTED, 1)]


def test_italian_regions_file_has_twenty_regions():
    fc = json.loads((Path(analysis.__file__).parent / "boundaries" / "regions_IT.geojson").read_text(encoding="utf-8"))
    assert len({f["properties"]["region"] for f in fc["features"]}) == 20
    assert analysis.region_of(9.19, 45.46, fc) == "Lombardia"                 # Milano
    assert analysis.region_of(12.50, 41.90, fc) == "Lazio"                    # Roma


# ---------- concentrazione ----------

def test_concentration():
    fs = [feat(f"w{i}", mw) for i, mw in enumerate([50, 30, 10, 5, 5])]
    assert analysis.concentration(fs, 2) == {"top": 2, "sites": 5, "share": 0.8}
    assert analysis.concentration([], 10)["share"] == 0.0


# ---------- sensibilità ----------

def sites():
    return [
        osm.Site("w1", 45.0, 9.0, "building", 2000.0, 2.0, "A", "X"),
        osm.Site("w2", 45.1, 9.1, "campus", 10000.0, None, "B", "Y"),
        osm.Site("n3", 45.2, 9.2, "point", 0.0, None, "C", ""),
    ]


def test_sensitivity_one_assumption_at_a_time():
    rows = {r["param"]: r for r in analysis.sensitivity(sites(), CI, A, national_mw=50.0)}
    assert set(rows) == set(analysis.SENSITIVITY_PARAMS)
    cal = rows["density_kw_m2"]["calibrated"]
    # con la calibrazione la densità sposta solo la ripartizione, non il totale
    assert cal["low"]["tco2_y"] == pytest.approx(cal["high"]["tco2_y"], rel=1e-4)
    assert cal["low"]["share_by_kind"]["point"] > cal["high"]["share_by_kind"]["point"]
    # il carico sposta il totale in proporzione al suo valore
    lf = rows["load_factor"]["calibrated"]
    assert lf["low"]["tco2_y"] / lf["central"]["tco2_y"] == pytest.approx(A.load_factor.low / A.load_factor.central, rel=1e-4)
    # senza calibrazione la densità sposta il totale; la copertura del campus usa la forbice di config.py
    unc = rows["density_kw_m2"]["uncalibrated"]
    assert unc["low"]["tco2_y"] < unc["central"]["tco2_y"] < unc["high"]["tco2_y"]
    assert (rows["campus_coverage"]["low"], rows["campus_coverage"]["high"]) == ANALYSIS["campus_coverage_bounds"]


def test_central_sensitivity_reading_matches_the_estimate_with_a_documented_maximum():
    """Issue #197: anche qui il massimo è il valore alto, non quello centrale."""
    from pipeline.estimate import estimate
    from pipeline.osm import Site
    sites = [Site(osm_id=i, lat=45.0, lon=9.0, kind=k, footprint_m2=m2, levels=1, name="", operator="")
             for i, k, m2 in (("w1", "building", 40_000.0), ("w2", "building", 10_000.0), ("n1", "point", 0.0))]
    cap = {"w1": {"status": "excluded", "cap": True, "it_mw": 30.0, "value_type": "a_regime", "pue": None}}
    a = Assumptions()
    feats, s = estimate(sites, 300.0, a, 60.0, declared=cap)
    p = {f["properties"]["id"]: f["properties"] for f in feats}
    assert p["w1"]["it_mw"] == {"low": 6.0, "central": 16.0, "high": 30.0}
    share = sum(p[i]["tco2_y"]["central"] for i in ("w1", "w2")) / (sum(x["tco2_y"]["central"] for x in p.values())
        + s["unattributed_it_mw"] * a.load_factor.central * a.pue.central * 8760 * 0.3)
    for row in analysis.sensitivity(sites, 300.0, a, 60.0, declared=cap):
        assert row["calibrated"]["central"]["share_by_kind"]["building"] == pytest.approx(share, abs=0.001), row["param"]


def test_sensitivity_without_reference_has_no_calibrated_reading():
    rows = analysis.sensitivity(sites(), CI, A, national_mw=None)
    assert all("calibrated" not in r and "uncalibrated" in r for r in rows)


# ---------- controlli ----------

def test_checks():
    lim = {"raw_mw_max": 60.0, "footprint_m2_max": 50_000, "near_sites_m": 25.0}
    fs = [
        feat("w1", 200, "Op", fp=80_000, lon=9.0, lat=45.0),      # 200 MW calibrati con k=2: 100 MW da geometria
        feat("w2", 10, "", lon=9.0002, lat=45.0),                 # a ~16 m da w1, senza operatore
        feat("w3", 10, "Op", lon=9.0006, lat=45.0),               # a ~47 m da w1: non segnalato
    ]
    got = {(c["check"], c["id"], c.get("other")) for c in analysis.checks(fs, k=2.0, limits=lim)}
    assert got == {("raw_mw_high", "w1", None), ("footprint_large", "w1", None),
                   ("operator_missing", "w2", None), ("sites_close", "w1", "w2")}


# ---------- confronto ----------

def test_compare_with_previous_run():
    before = {"features": [feat("w1", 10), feat("w2", 10), feat("w3", 10), feat("w9", 0)]}
    now = [feat("w1", 11), feat("w2", 20), feat("w4", 5), feat("w9", 1)]
    c = analysis.compare(before, now, 0.25)
    assert c["new"] == ["w4"] and c["gone"] == ["w3"]
    assert [(x["id"], x["change"]) for x in c["changed"]] == [("w2", 1.0), ("w9", None)]   # +10% non segnalato
    assert analysis.compare(None, now, 0.25) is None


# ---------- esecuzione e API ----------

def test_run_writes_analysis_and_api_serves_it(tmp_path, monkeypatch):
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    dump = FIXTURES / "overpass_IT_2026-12-13.json"
    s = run_mod.run("IT", 609, tmp_path, overpass_json=dump)
    rep = json.loads((tmp_path / "analysis_IT.json").read_text(encoding="utf-8"))
    total_mt = {k: v / 1e6 for k, v in rep["total"]["tco2_y"].items()}
    assert total_mt == pytest.approx(s["total_mtco2_y"], abs=0.01)                # stessa regola del riepilogo
    for key in ("by_operator", "by_kind", "by_confidence", "by_region"):
        assert sum(g["sites"] for g in rep[key]) == s["sites"] == 71
        assert sum(g["tco2_y"]["central"] for g in rep[key]) == pytest.approx(rep["mapped"]["tco2_y"]["central"], abs=len(rep[key]))
    assert rep["compared_with_previous"] is None
    assert any(src["name"].startswith("Natural Earth") for src in s["sources"])  # nuovo dato esterno nel riepilogo
    assert {r["param"] for r in rep["sensitivity"]} == set(analysis.SENSITIVITY_PARAMS)

    # seconda esecuzione sugli stessi dati: nessun sito nuovo, sparito o cambiato
    run_mod.run("IT", 609, tmp_path, overpass_json=dump)
    again = json.loads((tmp_path / "analysis_IT.json").read_text(encoding="utf-8"))["compared_with_previous"]
    assert again == {"new": [], "gone": [], "changed": [], "min_change": ANALYSIS["change_min"]}

    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/it/analysis")
        assert r.status_code == 200 and r.json()["country"] == "IT"
        assert c.get("/api/countries/FR/analysis").status_code == 404


def test_estimate_and_analysis_agree_without_calibration():
    fs, summ = estimate(sites(), CI, A, None)
    tot = analysis.subtotal(fs, A, CI, calibrated=False)
    for k in ("low", "central", "high"):
        assert tot["it_mw"][k] == pytest.approx(summ["total_it_mw"][k], abs=0.05)
        assert tot["tco2_y"][k] == pytest.approx(t(summ["total_it_mw"][k], k), rel=0.01)
