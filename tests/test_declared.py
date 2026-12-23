"""Potenze dichiarate dagli operatori (issue #5): idoneità, calibrazione sul residuo, caso Noviglio."""
import json
from pathlib import Path

import pytest

from pipeline import analysis, declared, osm
from pipeline.config import DECLARED, HOURS_PER_YEAR, Assumptions
from pipeline.estimate import estimate

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
A = Assumptions()
CI = 300.0
SCEN, AGE = DECLARED["reference_date"], DECLARED["max_age_days"]


def row(**kw):
    base = {"osm_id": "w1", "it_mw": 10.0, "power_kind": "it", "value_type": "installata", "perimeter": "edificio",
            "pue": None, "reference_date": "2025-12-31", "published_date": "2026-02-01",
            "source_url": "https://example.org/x", "source_title": "t", "quote": "q", "read_at": "2026-12-16", "note": ""}
    return {**base, **kw}


# ---------- idoneità ----------

@pytest.mark.parametrize("changes, kind, reason", [
    ({}, "building", ""),
    ({"perimeter": "campus"}, "campus", ""),
    ({"perimeter": "campus"}, "point", ""),
    ({"value_type": "obiettivo"}, "building", "obiettivo_di_progetto"),
    ({"value_type": "autorizzata"}, "building", "potenza_autorizzata"),
    ({"value_type": "a_regime"}, "building", "potenza_a_regime"),
    ({"power_kind": "elettrica"}, "building", "non_potenza_it"),
    ({"perimeter": "fase"}, "campus", "perimetro_diverso"),           # una fase usata per l'intero campus
    ({"perimeter": "edificio"}, "campus", "perimetro_diverso"),       # un edificio usato per l'intero campus
    ({"perimeter": "fase"}, "point", "perimetro_diverso"),
    ({"perimeter": ""}, "building", "perimetro_non_indicato"),
    ({"reference_date": ""}, "building", "data_non_indicata"),        # fonte senza data
    ({"reference_date": "2026-06-30"}, "building", "data_successiva"),
    ({"reference_date": "2024-06-30"}, "building", "data_troppo_vecchia"),
    ({"source_url": "http://example.org/x"}, "building", "fonte_non_valida"),
    ({"source_url": "javascript:alert(1)"}, "building", "fonte_non_valida"),
    ({"it_mw": None}, "building", "valore_non_valido"),
    ({"pue": 0.9}, "building", "pue_non_valido"),
    ({}, None, "sito_non_trovato"),
])
def test_eligibility(changes, kind, reason):
    assert declared.eligibility(row(**changes), kind, SCEN, AGE) == reason


def test_parse_and_attach_keep_the_reason_and_prefer_the_eligible_row():
    rows = declared.parse((FIXTURES / "declared_sintetico.csv").read_text(encoding="utf-8"))
    assert len(rows) == 7 and rows[0]["it_mw"] == 20.0 and rows[5]["pue"] == 1.3
    per_site, unmatched = declared.attach({"w945724439": "campus"}, rows, SCEN, AGE)
    assert per_site["w945724439"]["status"] == "used" and per_site["w945724439"]["it_mw"] == 30.0
    assert [u["osm_id"] for u in unmatched] == ["w1"]
    only_bad, _ = declared.attach({"w945724439": "campus"}, rows[:5], SCEN, AGE)
    assert only_bad["w945724439"] == {**only_bad["w945724439"], "status": "excluded", "reason": "perimetro_diverso"}


# ---------- calibrazione: i tre casi ----------

def sites():
    return [
        osm.Site("w1", 45.0, 9.0, "building", 10000.0, 1.0, "A", "X"),     # 8 MW da geometria
        osm.Site("w2", 45.1, 9.1, "building", 5000.0, 1.0, "B", "Y"),      # 4 MW
        osm.Site("w3", 45.2, 9.2, "campus", 50000.0, None, "C", "Z"),      # 12 MW
    ]


def used(**mw):
    return {i: {**row(osm_id=i, it_mw=v, perimeter="campus" if i == "w3" else "edificio"), "status": "used", "reason": None}
            for i, v in mw.items()}


def by_id(features):
    return {f["properties"]["id"]: f["properties"] for f in features}


def test_without_declared_nothing_changes():
    f0, s0 = estimate(sites(), CI, A, 100.0)
    f1, s1 = estimate(sites(), CI, A, 100.0, declared={})
    assert f0 == f1 and s0 == s1 and s1["declared_power"]["sites_used"] == 0
    assert sum(p["it_mw"]["central"] for p in by_id(f1).values()) == pytest.approx(100.0, abs=0.01)


def test_some_declared_only_the_residual_is_calibrated():
    f, s = estimate(sites(), CI, A, 100.0, declared=used(w1=40.0))
    p = by_id(f)
    assert p["w1"]["it_mw"] == {"low": 36.0, "central": 40.0, "high": 44.0}        # dato accettato, non riscalato
    assert p["w1"]["confidence"] == "alta"
    # il residuo (100 - 40) si ripartisce fra w2 e w3 in proporzione alla geometria (4 : 12)
    assert p["w2"]["it_mw"]["central"] == pytest.approx(15.0, abs=0.01)
    assert p["w3"]["it_mw"]["central"] == pytest.approx(45.0, abs=0.01)
    assert sum(x["it_mw"]["central"] for x in p.values()) == pytest.approx(100.0, abs=0.01)
    assert s["declared_power"] == {"sites_used": 1, "it_mw": 40.0, "residual_it_mw": 60.0, "exceeds_national_total": False}
    assert s["calibration_factor_k"] == pytest.approx(60 / 16, abs=1e-3)


def test_declared_above_national_total_are_kept_and_flagged():
    f, s = estimate(sites(), CI, A, 50.0, declared=used(w1=30.0, w3=40.0))
    p = by_id(f)
    assert (p["w1"]["it_mw"]["central"], p["w3"]["it_mw"]["central"]) == (30.0, 40.0)   # mai riscalati verso il basso
    assert p["w2"]["it_mw"]["central"] == pytest.approx(4.0, abs=0.01)                  # resta alla geometria
    assert s["declared_power"]["exceeds_national_total"] is True and s["calibration_factor_k"] == 1.0


def test_declared_pue_replaces_the_assumed_one_in_site_and_total():
    d = used(w1=40.0)
    d["w1"]["pue"] = 1.25
    f, s = estimate(sites(), CI, A, 100.0, declared=d)
    w1 = by_id(f)["w1"]
    lf = A.load_factor
    assert w1["mwh_y"]["central"] == pytest.approx(40 * lf.central * 1.25 * HOURS_PER_YEAR, abs=1)
    assert w1["mwh_y"]["low"] == pytest.approx(36 * lf.low * 1.25 * HOURS_PER_YEAR, abs=1)
    # la somma dell'analisi (e della pagina) dà lo stesso totale del riepilogo
    tot = analysis.subtotal(f, A, CI, calibrated=True)["tco2_y"]
    for k in ("low", "central", "high"):
        assert tot[k] / 1e6 == pytest.approx(s["total_mtco2_y"][k], abs=0.01)


# ---------- Noviglio ----------

def run(tmp_path, monkeypatch, declared_file):
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    s = run_mod.run("IT", 609, tmp_path, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json", declared_file=declared_file)
    sites_fc = json.loads((tmp_path / "sites_IT.geojson").read_text(encoding="utf-8"))
    return s, by_id(sites_fc["features"])


def test_noviglio_project_target_caps_but_does_not_replace_the_estimate(tmp_path, monkeypatch):
    """Il dato pubblico reale di Noviglio è un obiettivo di progetto del 2022 (48 MW+ per l'intero campus): non
    sostituisce la stima, ma la limita dall'alto (Fase A). La parte tolta resta non attribuita, non va agli altri."""
    base, p0 = run(tmp_path / "senza", monkeypatch, None)
    s, p = run(tmp_path / "con", monkeypatch, ROOT / "data_reference" / "declared_power.csv")
    n = p["w945724439"]
    assert n["declared"]["status"] == "excluded" and n["declared"]["reason"] == "obiettivo_di_progetto"
    assert n["declared"]["cap"] is True and n["confidence"] == "bassa"
    before = p0["w945724439"]["it_mw"]["central"]
    assert before > 100 and n["it_mw"]["central"] == 48.0                                # 116 MW stimati, tetto 48
    assert n["it_mw"]["high"] / n["it_mw"]["central"] == pytest.approx(before and p0["w945724439"]["it_mw"]["high"] / before, rel=1e-3)
    c = n["calibration"]
    assert c["capped_at_mw"] == 48 and c["cap_value_type"] == "obiettivo" and c["calibrated_mw"] == pytest.approx(before, abs=0.01)
    assert c["geometry_mw"] * c["factor"] == pytest.approx(c["calibrated_mw"], rel=1e-3)
    # anche l'Eni Green Data Center ha un tetto documentato (30 MW «fino a», issue #70): gli altri siti non cambiano
    eni = p["w1361440709"]
    assert eni["it_mw"]["central"] == 30.0 and eni["calibration"]["cap_value_type"] == "a_regime"
    assert all(p[i]["it_mw"] == p0[i]["it_mw"] for i in p if i not in ("w945724439", "w1361440709"))
    eni_before = p0["w1361440709"]["it_mw"]["central"]
    assert s["unattributed_it_mw"] == pytest.approx(before - 48 + eni_before - 30, abs=0.1)
    assert s["sites_capped"] == ["w1361440709", "w945724439"]
    assert s["total_it_mw"] == base["total_it_mw"]
    # le emissioni cambiano di poco: i MW tolti ai siti con tetto usano l'intensità nazionale (issue #14)
    assert s["total_mtco2_y"]["central"] == pytest.approx(base["total_mtco2_y"]["central"], abs=0.02)
    assert s["declared_power"]["sites_used"] == 0
    excluded = {x["osm_id"]: x for x in s["declared_power"]["excluded"]}
    assert excluded["w945724439"] == {"osm_id": "w945724439", "reason": "obiettivo_di_progetto",
                                      "source_url": "https://www.compassdatacenters.com/it/news/milan/"}
    assert excluded["w1361440709"]["reason"] == "potenza_a_regime"
    assert any(src["name"].startswith("Potenze IT dichiarate") for src in s["sources"])    # il tetto usa la fonte


def test_synthetic_installed_value_replaces_the_estimate_and_calibrates_the_residual(tmp_path, monkeypatch):
    s, p = run(tmp_path, monkeypatch, FIXTURES / "declared_sintetico.csv")
    n = p["w945724439"]
    assert n["declared"]["status"] == "used" and n["it_mw"]["central"] == 30.0 and n["confidence"] == "alta"
    assert sum(x["it_mw"]["central"] for x in p.values()) == pytest.approx(609.0, abs=0.1)
    assert s["declared_power"]["residual_it_mw"] == 579.0
    assert [u["osm_id"] for u in s["declared_power"]["unmatched"]] == ["w1"]
    assert any(src["name"].startswith("Potenze IT dichiarate") for src in s["sources"])


def test_every_declared_row_has_an_https_source():
    rows = declared.parse((ROOT / "data_reference" / "declared_power.csv").read_text(encoding="utf-8"))
    assert rows and all(declared.URL_RE.match(r["source_url"]) and r["quote"] for r in rows)
