"""Potenze dichiarate dagli operatori (issue #5): idoneità, calibrazione sul residuo, caso Noviglio."""
import json
from pathlib import Path

import pytest

from pipeline import analysis, declared, osm
from pipeline.config import DECLARED, HOURS_PER_YEAR, SCENARIOS, Assumptions
from pipeline.estimate import estimate

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
A = Assumptions()
CI = 300.0
SCEN, AGE = DECLARED["reference_date"], DECLARED["max_age_days"]


def row(**kw):
    base = {"osm_id": "w1", "it_mw": 10.0, "power_kind": "it", "value_type": "installata", "perimeter": "edificio",
            "pue": None, "reference_date": "2025-12-31", "published_date": "2026-02-01",
            "source_url": "https://example.org/x", "source_title": "t", "quote": "q", "read_at": "2026-12-16", "note": "",
            "bound_kind": "non_noto", "scope_check": "", "scope_note": "", "scope_note_en": "", "scope_source_url": ""}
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
    ({"power_kind": "non_indicata"}, "building", "potenza_non_indicata"),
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
    monkeypatch.setattr(run_mod, "SERVICE_FILE", tmp_path / "assente.csv")     # siti non in funzione: li prova test_service.py
    s = run_mod.run("IT", 609, tmp_path, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json", declared_file=declared_file)
    sites_fc = json.loads((tmp_path / "sites_IT.geojson").read_text(encoding="utf-8"))
    return s, by_id(sites_fc["features"])


NOVIGLIO, ENI, CINECA = "w945724439", "w1361440709", "n10648561696"
REAL = ROOT / "data_reference" / "declared_power.csv"


def test_an_announced_minimum_never_limits_the_estimate(tmp_path, monkeypatch):
    """«48MW+» è un obiettivo di progetto e un minimo (issue #103): la fonte resta visibile, la stima non cambia."""
    base, p0 = run(tmp_path / "senza", monkeypatch, None)
    limits = tmp_path / "limiti.csv"       # senza le potenze installate, che spostano di poco la calibrazione di tutti
    rows = REAL.read_text(encoding="utf-8").splitlines(True)
    limits.write_text("".join(ln for ln in rows if ",it,installata," not in ln), encoding="utf-8")
    s, p = run(tmp_path / "con", monkeypatch, limits)
    n, d = p[NOVIGLIO], p[NOVIGLIO]["declared"]
    assert n["it_mw"] == p0[NOVIGLIO]["it_mw"] and n["tco2_y"] == p0[NOVIGLIO]["tco2_y"] and n["confidence"] == "bassa"
    assert (d["status"], d["reason"], d["cap"], d["cap_reason"], d["bound_kind"]) == (
        "excluded", "obiettivo_di_progetto", False, "minimo_annunciato", "inferiore")
    assert d["it_mw"] == 48.0 and "48MW+" in d["quote"] and n["calibration"]["capped_at_mw"] is None
    # Eni: «fino a 30MW» è un massimo, verificato: è il valore alto, e la forbice tiene le sue proporzioni (issue #197)
    eni = p[ENI]
    free, scale = p0[ENI]["it_mw"], 30 / p0[ENI]["it_mw"]["high"]
    assert eni["it_mw"] == {k: pytest.approx(v * scale, abs=0.01) for k, v in free.items()} and eni["it_mw"]["high"] == 30.0
    assert eni["declared"]["cap"] is True and eni["declared"]["status"] == "excluded" and eni["confidence"] == "media"
    assert all(p[i]["it_mw"] == p0[i]["it_mw"] for i in p if i != ENI)
    assert s["sites_capped"] == [ENI] and s["total_it_mw"] == base["total_it_mw"]
    assert s["unattributed_it_mw"] == pytest.approx(free["central"] - eni["it_mw"]["central"], abs=0.1)
    assert s["unattributed_by_reason"] == {"documented_limits": s["unattributed_it_mw"]}
    assert sum(x["it_mw"]["central"] for x in p.values()) + s["unattributed_it_mw"] == pytest.approx(609, abs=0.1)
    dp = s["declared_power"]
    assert dp["sites_used"] == 0 and dp["rows"] == 10 and dp["schema"] == 2
    reasons = {x["osm_id"]: (x["reason"], x["cap"]) for x in dp["excluded"]}
    assert len(reasons) == 9 and reasons[NOVIGLIO] == ("obiettivo_di_progetto", False)
    assert [(i, r) for i, r in reasons.items() if r[1]] == [(ENI, ("potenza_a_regime", True))]
    assert any(src["name"].startswith("Potenze IT dichiarate") for src in s["sources"])


def test_the_48_mw_scenario_is_separate_from_the_estimate(tmp_path, monkeypatch):
    s, p = run(tmp_path, monkeypatch, REAL)
    an = json.loads((tmp_path / "analysis_IT.json").read_text(encoding="utf-8"))
    [sc] = an["scenarios"]
    assert (sc["id"], sc["version"], sc["kind"], sc["osm_id"]) == ("noviglio-48", 1, "ipotesi", NOVIGLIO)
    assert sc["baseline"]["it_mw"] == p[NOVIGLIO]["it_mw"] and sc["scenario"]["it_mw"]["central"] == 48.0
    assert sc["moved_mw"] == pytest.approx(p[NOVIGLIO]["it_mw"]["central"] - 48, abs=0.1)
    assert sc["scenario"]["unattributed_it_mw"] == pytest.approx(s["unattributed_it_mw"] + sc["moved_mw"], abs=0.11)
    assert sc["scenario"]["total_it_mw"] == s["total_it_mw"] == sc["baseline"]["total_it_mw"]
    # energia ed emissioni seguono la potenza dello scenario, con le stesse ipotesi
    for k in ("mwh_y", "tco2_y"):
        assert sc["scenario"][k]["central"] / sc["baseline"][k]["central"] == pytest.approx(
            48 / p[NOVIGLIO]["it_mw"]["central"], rel=1e-3)
    assert p[NOVIGLIO]["sensitivity"]["scenario_it_mw"] == sc["scenario"]["it_mw"]
    assert [i for i in p if "sensitivity" in p[i]] == [NOVIGLIO] and an["unattributed_it_mw"] == s["unattributed_it_mw"]


def reconciliation_sites():
    """Geometrie scelte perché, con 609 MW, Noviglio valga 116 MW, Eni 52 e gli altri 441 (issue #103, caso D)."""
    m2 = 1000 / A.density_kw_m2.central
    return [osm.Site(NOVIGLIO, 45.3, 9.0, "campus", 116 * m2 / A.campus_coverage, None, "N", ""),
            osm.Site(ENI, 45.1, 8.9, "building", 52 * m2, 1.0, "E", ""),
            osm.Site("w3", 45.2, 9.2, "building", 441 * m2, 1.0, "C", "Z")]


def test_baseline_and_scenario_reconcile_with_the_national_total():
    rows = [row(osm_id=NOVIGLIO, it_mw=48.0, value_type="obiettivo", perimeter="campus", bound_kind="inferiore"),
            row(osm_id=ENI, it_mw=30.0, value_type="a_regime", perimeter="campus", bound_kind="superiore",
                scope_check="verificato", scope_note="n", scope_note_en="n", scope_source_url="https://example.org/y")]
    st = reconciliation_sites()
    dec, _ = declared.attach({x.osm_id: x.kind for x in st}, rows, SCEN, AGE)
    f, s = estimate(st, CI, A, 609.0, declared=dec)
    p = by_id(f)
    for x in f:
        x["properties"]["verification"] = {"status": "coerente", "building": {"result": "compatibile"},
                                           "no2": {"result": "non_verificabile"}}
        x["properties"]["criticality"] = {"signals": [{"code": "combustione"}, {"code": "aria"}]}
    assert [round(p[i]["it_mw"]["central"], 2) for i in (NOVIGLIO, ENI, "w3")] == [116, 16, 441]
    assert s["unattributed_it_mw"] == 36.0
    before = json.dumps(s)
    [sc] = analysis.scenarios(SCENARIOS["IT"], st, f, s, CI, A, 609.0, declared=dec, no2_min_mw=20.0)
    assert sc["moved_mw"] == 68.0 and sc["scenario"]["unattributed_it_mw"] == 104.0
    assert sc["scenario"]["total_it_mw"]["central"] == 609.0 and json.dumps(s) == before      # la stima non si tocca
    # i segnali seguono la potenza dello scenario; l'aria attorno al sito non dipende dalla potenza
    assert sc["scenario"]["signals"] == ["combustione", "aria"]
    [high] = analysis.scenarios(SCENARIOS["IT"], st, f, s, CI, A, 609.0, declared=dec, no2_min_mw=50.0)
    assert high["scenario"]["signals"] == ["aria"]


def test_a_scenario_without_effect_is_not_published():
    st = reconciliation_sites()
    f, s = estimate(st, CI, A, 609.0)
    above = [{**SCENARIOS["IT"][0], "it_mw": 500.0}]
    assert analysis.scenarios(above, st, f, s, CI, A, 609.0) == []
    assert analysis.scenarios(SCENARIOS["IT"], st, f, s, CI, A, 609.0, excluded=frozenset({NOVIGLIO})) == []
    assert analysis.scenarios(SCENARIOS["IT"], st[1:], f[1:], s, CI, A, 609.0) == []
    assert analysis.scenarios(SCENARIOS["IT"], st, f, s, CI, A, None) == []         # senza un totale da ripartire


def test_without_a_national_total_a_maximum_only_lowers_the_estimate():
    st = reconciliation_sites()[1:2]                                                 # 52 MW dalla geometria
    dec, _ = declared.attach({ENI: "building"}, [{**cap_row(30.0), "osm_id": ENI}], SCEN, AGE)
    f, s = estimate(st, CI, A, None, declared=dec)
    assert s["unattributed_it_mw"] == 0 and s["unattributed_by_reason"] == {}
    assert s["total_it_mw"] == {"low": 6.0, "central": 16.0, "high": 30.0} == by_id(f)[ENI]["it_mw"]


def test_an_installed_power_replaces_the_standard_value_of_a_point(tmp_path, monkeypatch):
    """CINECA, Casalecchio di Reno: 1.850 kW IT installati nel 2025 (issue #126)."""
    s, p = run(tmp_path / "con", monkeypatch, REAL)
    c = p[CINECA]
    assert (c["declared"]["status"], c["declared"]["it_mw"], c["confidence"]) == ("used", 1.85, "alta")
    assert c["it_mw"] == {"low": 1.665, "central": 1.85, "high": 2.035}
    assert s["declared_power"]["sites_used"] == 4 and s["declared_power"]["rows"] == 14
    assert s["total_it_mw"]["central"] == 609                      # il resto del totale nazionale si ripartisce fra gli altri


def test_the_installed_powers_of_aruba_fall_on_the_right_buildings(tmp_path, monkeypatch):
    """Indicatori 2025 di Aruba: IT1, IT2 e il Data Center A di Roma. Il Data Center B non è nell'elenco e resta una stima."""
    _, p = run(tmp_path / "con", monkeypatch, REAL)
    for i, mw in (("w182828550", 2.0), ("w45840658", 1.2), ("w1269297686", 3.0)):
        d = p[i]["declared"]
        assert (d["status"], d["it_mw"], p[i]["it_mw"]["central"], p[i]["confidence"]) == ("used", mw, mw, "alta")
        assert "PD IT" in d["quote"] and d["scope_note"] and d["scope_note_en"]
    # sul Data Center A resta visibile anche la potenza a regime del campus, che non pesa
    assert [o["it_mw"] for o in p["w1269297686"]["declared"]["others"]] == [30.0]
    b = p["w1269297685"]
    assert b["declared"]["status"] == "excluded" and b["confidence"] == "media" and b["it_mw"]["central"] > 3


def test_old_rows_without_semantics_never_limit():
    text = REAL.read_text(encoding="utf-8")
    rows = declared.parse(text)
    old = "\n".join([",".join(declared.BASE_COLUMNS),
                     f"{ENI},30,it,a_regime,campus,,,2013-10-29,https://example.org/x,t,fino a 30MW,2026-12-23,"])
    [r] = declared.parse(old)
    assert r["bound_kind"] == "non_noto"
    per_site, _ = declared.attach({ENI: "building"}, [r], SCEN, AGE)
    assert per_site[ENI]["cap"] is False and per_site[ENI]["cap_reason"] == "massimo_non_dichiarato"
    kinds = {r["osm_id"]: r["bound_kind"] for r in rows}
    assert kinds[NOVIGLIO] == "inferiore" and [i for i, k in kinds.items() if k == "superiore"] == [ENI]


@pytest.mark.parametrize(("kind", "value", "reason"), [("non_indicata", "installata", "potenza_non_indicata"),
                                                       ("it", "non_indicato", "tipo_non_indicato")])
def test_what_the_source_does_not_say_never_enters_the_estimate(kind, value, reason):
    r = row(power_kind=kind, value_type=value, bound_kind="superiore", scope_check="verificato", scope_note="n",
            scope_note_en="n", scope_source_url="https://example.org/y")
    per_site, _ = declared.attach({r["osm_id"]: "building"}, [r], SCEN, AGE)
    d = per_site[r["osm_id"]]
    assert (d["status"], d["reason"], d["cap"]) == ("excluded", reason, False)
    assert d["cap_reason"] == ("tipo_non_ammesso" if kind == "it" else reason)      # mai «è una potenza elettrica»


def cap_row(mw, **kw):
    return row(it_mw=mw, value_type="a_regime", bound_kind="superiore", scope_check="verificato", scope_note="n",
               scope_note_en="n", scope_source_url="https://example.org/y", **kw)


def test_other_sources_are_kept_and_conflicting_maxima_are_not_chosen():
    phase = row(it_mw=20.0, perimeter="fase")
    per_site, _ = declared.attach({"w1": "building"}, [phase, cap_row(40.0)], SCEN, AGE)
    assert per_site["w1"]["it_mw"] == 40.0 and per_site["w1"]["cap"] is True            # non la prima riga, inutilizzabile
    assert [o["it_mw"] for o in per_site["w1"]["others"]] == [20.0]
    per_site, _ = declared.attach({"w1": "building"}, [cap_row(40.0), cap_row(30.0)], SCEN, AGE)
    assert per_site["w1"]["cap"] is False and per_site["w1"]["cap_reason"] == "massimi_in_conflitto"
    per_site, _ = declared.attach({"w1": "building"}, [cap_row(40.0), row(it_mw=25.0)], SCEN, AGE)
    assert per_site["w1"]["status"] == "used" and per_site["w1"]["it_mw"] == 25.0


def test_a_total_electrical_power_limits_but_never_replaces_the_estimate():
    """Issue #195: la potenza IT è una parte di quella elettrica totale."""
    r = row(power_kind="elettrica", bound_kind="puntuale", scope_check="verificato", scope_note="n", scope_note_en="n",
            scope_source_url="https://example.org/y")
    d = declared.attach({"w1": "building"}, [r], SCEN, AGE)[0]["w1"]
    assert (d["status"], d["reason"], d["cap"], d["cap_reason"]) == ("excluded", "non_potenza_it", True, None)


def test_the_power_of_acilia_is_shown_but_does_not_limit_until_a_person_checks_it():
    rows = declared.parse((ROOT / "data_reference" / "declared_power.csv").read_text(encoding="utf-8"))
    d = declared.attach({"r7129758": "building"}, rows, SCEN, AGE)[0]["r7129758"]
    assert (d["it_mw"], d["status"], d["cap"], d["cap_reason"]) == (10.0, "excluded", False, "tipo_non_indicato")
    checked = [{**r, "value_type": "installata", "scope_check": "verificato", "scope_source_url": r["source_url"]}
               for r in rows if r["osm_id"] == "r7129758"]
    assert declared.attach({"r7129758": "building"}, checked, SCEN, AGE)[0]["r7129758"]["cap"] is True


@pytest.mark.parametrize("cell", ["NaN", "inf", "-inf"])
def test_non_finite_power_is_refused(cell):
    [r] = declared.parse(",".join(declared.BASE_COLUMNS) + f"\nw1,{cell},it,installata,edificio,,2025-12-31,,https://example.org/x,t,q,,")
    assert r["it_mw"] is None and declared.eligibility(r, "building", SCEN, AGE) == "valore_non_valido"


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


def test_a_real_power_enters_the_estimate_only_after_a_person_checked_it():
    """Una riga che sostituisce la stima porta `verificato`: lo scrive una persona, non chi ha trovato la fonte."""
    rows = [r for r in declared.parse(REAL.read_text(encoding="utf-8"))
            if (r["power_kind"], r["value_type"]) == ("it", "installata")]
    assert rows and [r["osm_id"] for r in rows if r["scope_check"] != "verificato"] == []


def test_a_refuted_site_does_not_use_its_declared_power():
    """Smentito dal satellite: potenza zero, affidabilità non alta, e la scheda non dice che il dato è stato usato."""
    per_site = {"w1": {"status": "used", "reason": None, "cap": False, "cap_reason": None, "it_mw": 10.0, "pue": None},
                "w2": {"status": "used", "reason": None, "cap": False, "cap_reason": None, "it_mw": 5.0, "pue": None}}
    out = declared.refute(per_site, {"w1"})
    assert out["w1"]["status"] == "excluded" and out["w1"]["reason"] == "sito_smentito" and not out["w1"]["cap"]
    assert out["w2"] == per_site["w2"] and per_site["w1"]["status"] == "used"
    for lang in ("it", "en"):
        texts = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert "declaredReason.sito_smentito" in texts
