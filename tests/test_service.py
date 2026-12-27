"""Siti non ancora in funzione alla data dello scenario (issue #140): zero solo con una fonte e il sì di una persona."""
import copy
import csv
import io
import json
from pathlib import Path

import pytest

from pipeline import analysis, carbon, cited, declared, export, report, service, zone
from pipeline import run as run_mod
from pipeline import workbook as wb
from pipeline.config import DECLARED, Assumptions
from pipeline.estimate import estimate
from pipeline.osm import Site

ROOT = Path(__file__).resolve().parent.parent
DUMP = ROOT / "tests" / "fixtures" / "overpass_IT_2026-12-13.json"
SCEN = "2025-12-31"
NOVIGLIO, ROMA_B = "w945724439", "w1269297685"
OPENED = {**dict.fromkeys(service.COLUMNS, ""), "osm_id": "a", "state": "aperto_dopo", "opened": "2026-09", "partial": "non_noto",
          "site_link": "certo", "source_url": "https://example.org/x", "source_title": "X", "quote": "inaugurato",
          "read_at": "2026-12-23", "checked_at": "2026-12-26", "note": "nota", "note_en": "note"}
WORKS = {**OPENED, "state": "in_costruzione", "opened": "", "state_date": "2026-06-08"}


def approved() -> str:
    """Il file vero con tutte le righe approvate: i test non dipendono da quando una persona dà il suo sì."""
    out = io.StringIO()
    w = csv.DictWriter(out, service.COLUMNS)
    w.writeheader()
    w.writerows({**r, "checked_at": "2026-12-26"} for r in service.parse(service_text()))
    return out.getvalue()


def service_text() -> str:
    return run_mod.SERVICE_FILE.read_text(encoding="utf-8")


@pytest.mark.parametrize(("row", "why"), [
    (OPENED, ""), (WORKS, ""),
    ({**OPENED, "checked_at": ""}, "non_verificato"),
    ({**OPENED, "quote": ""}, "fonte_non_valida"), ({**OPENED, "source_url": "http://example.org"}, "fonte_non_valida"),
    ({**OPENED, "opened": "2025-12"}, "aperto_prima"),            # lo stesso mese dello scenario: era già aperto
    ({**OPENED, "opened": "2026-01"}, ""),
    ({**OPENED, "opened": "2026"}, "data_non_indicata"), ({**OPENED, "opened": "2026-13"}, "data_non_indicata"),
    ({**WORKS, "state_date": "2025-12-30"}, "stato_troppo_vecchio"), ({**WORKS, "state_date": SCEN}, ""),
    ({**WORKS, "state_date": ""}, "data_non_indicata"),
    ({**OPENED, "partial": "si"}, "attivo_in_parte"), ({**OPENED, "partial": ""}, "riga_incompleta"),
    ({**OPENED, "site_link": ""}, "riga_incompleta"), ({**OPENED, "state": "boh"}, "stato_non_valido"),
])
def test_only_a_complete_and_approved_row_takes_a_site_out(row, why):
    assert service.why_counted(row, True, SCEN) == why
    idle, unused = service.attach(["a", "b"], [row], SCEN)
    assert (list(idle), [u["reason"] for u in unused]) == (([], [why]) if why else (["a"], []))


def test_an_unknown_site_and_two_rows_that_disagree_change_nothing():
    assert service.attach(["b"], [OPENED], SCEN) == ({}, [{"osm_id": "a", "reason": "sito_non_trovato"}])
    idle, unused = service.attach(["a"], [OPENED, {**OPENED, "opened": "2020-01"}], SCEN)
    assert idle == {} and [u["reason"] for u in unused] == ["fonti_in_conflitto", "aperto_prima"]


def test_when_the_scenario_moves_forward_the_site_comes_back_by_itself():
    assert service.attach(["a"], [OPENED], "2026-12-31")[0] == {}


def site(i, m2=1000):
    return Site(osm_id=i, name=i, operator="", kind="building", lon=9.0, lat=45.0, footprint_m2=m2, levels=1)


def test_the_power_goes_to_the_unattributed_share_and_the_other_sites_do_not_move():
    sites, a = [site("a", 3000), site("b"), site("c")], Assumptions()
    before, s0 = estimate(sites, 200, a, 100)
    after, s = estimate(sites, 200, a, 100, idle={"a"})
    was, now = ({f["properties"]["id"]: f["properties"] for f in x} for x in (before, after))
    assert was["b"] == now["b"] and was["c"] == now["c"]
    assert now["a"]["it_mw"] == now["a"]["tco2_y"] == {"low": 0, "central": 0, "high": 0} and now["a"]["calibration"] is None
    assert s["not_in_service_it_mw"] == {"a": 60.0} == {"a": was["a"]["it_mw"]["central"]}
    assert (s["unattributed_it_mw"], s["unattributed_by_reason"]) == (60.0, {"not_in_service": 60.0})
    assert s["total_it_mw"] == s0["total_it_mw"] and s["total_mtco2_y"] == s0["total_mtco2_y"]


def test_without_a_national_total_there_is_no_power_to_set_aside():
    _, s0 = estimate([site("b")], 200, Assumptions())
    _, s = estimate([site("a"), site("b")], 200, Assumptions(), idle={"a"})
    assert s["unattributed_it_mw"] == 0 and s["total_it_mw"] == s0["total_it_mw"]


def test_the_analysis_uses_the_same_exclusion():
    sites, a = [site("a", 3000), site("b")], Assumptions()
    kw = {"idle": frozenset({"a"})}
    rows = analysis.sensitivity(sites, 200, a, 100, **kw)
    _, s = estimate(sites, 200, a, 100, **kw)
    pue = next(r for r in rows if r["param"] == "pue")
    assert pue["calibrated"]["central"]["tco2_y"] / 1e6 == pytest.approx(s["total_mtco2_y"]["central"], abs=0.006)
    # il sito fuori dal calcolo non pesa sulla quota degli altri: senza `idle` resterebbe il più grande
    ref = analysis.concentration(estimate(sites, 200, a, 100, **kw)[0], analysis.ANALYSIS["top_n"])["share"]
    assert all(r["calibrated"]["central"]["top_share"] == ref for r in rows)
    assert rows != analysis.sensitivity(sites, 200, a, 100)
    feats, _ = estimate(sites, 200, a, 100, **kw)
    assert analysis.scenarios([{"osm_id": "a", "it_mw": 1.0}], sites, feats, s, 200, a, 100, **kw) == []


def test_a_declared_power_leaves_with_its_site_and_the_others_do_not_move():
    dec = {"a": {"it_mw": 20.0, "status": "used", "cap": False, "cap_reason": None, "reason": None, "pue": None,
                 "value_type": "installata"}}
    sites, a = [site("a"), site("b"), site("c")], Assumptions()
    was, _ = estimate(sites, 200, a, 100, declared=dec)
    now, s = estimate(sites, 200, a, 100, declared=dec, idle={"a"})
    assert [f["properties"]["it_mw"]["central"] for f in was] == [20, 40, 40]
    assert [f["properties"]["it_mw"]["central"] for f in now] == [0, 40, 40] and s["unattributed_it_mw"] == 20
    assert s["declared_power"]["sites_used"] == 0 and s["declared_power"]["it_mw"] == 0
    p = now[0]["properties"]
    assert (p["declared"]["status"], p["declared"]["reason"], p["confidence"]) == ("excluded", declared.IDLE, "media")


def test_a_documented_maximum_and_a_declared_consumption_of_an_idle_site():
    dec = {"a": {"it_mw": 10.0, "status": "excluded", "cap": True, "cap_reason": None, "reason": "x", "pue": None,
                 "value_type": "a_regime"}}
    sites, a = [site("a"), site("b")], Assumptions()
    now, s = estimate(sites, 200, a, 100, declared=dec, idle={"a"}, energy={"a": 5000.0})
    # 50 MW con valore alto 93,75: il massimo di 10 porta il centrale a 5,3 (issue #197), che esce perché il sito è fermo
    assert s["unattributed_by_reason"] == {"documented_limits": 44.7, "not_in_service": 5.3} and s["sites_capped"] == []
    assert now[0]["properties"]["mwh_y"]["high"] == 0 and now[1]["properties"]["it_mw"]["central"] == 50


def test_a_refuted_site_is_not_counted_twice():
    _, s = estimate([site("a"), site("b")], 200, Assumptions(), 100, excluded={"a"}, idle={"a"})
    assert s["not_in_service_it_mw"] == {} and s["unattributed_it_mw"] == 0


def test_the_no2_comparison_keeps_the_power_taken_out_of_the_estimate():
    f = {"properties": {"id": "a", "it_mw": {"low": 0, "central": 0, "high": 0}}}
    g = {"properties": {"id": "b", "it_mw": {"low": 1, "central": 2, "high": 3}}}
    got = service.with_power([f, g], {"a": 118.0})
    assert got[0]["properties"]["it_mw"]["central"] == 118.0 and got[1] is g and f["properties"]["it_mw"]["central"] == 0


@pytest.fixture
def runs(tmp_path, monkeypatch):
    """La stessa lettura registrata di OpenStreetMap, con e senza le righe del file vero."""
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    out = {}
    for name, text in (("senza", ""), ("con", approved())):
        file = tmp_path / f"{name}.csv"
        file.write_text(text, encoding="utf-8")
        monkeypatch.setattr(run_mod, "SERVICE_FILE", file)
        s = run_mod.run("IT", 609, tmp_path / name, overpass_json=DUMP)
        coll = json.loads((tmp_path / name / "sites_IT.geojson").read_text(encoding="utf-8"))
        out[name] = (coll, s, json.loads((tmp_path / name / "analysis_IT.json").read_text(encoding="utf-8")))
    return out


def by_id(coll):
    return {f["properties"]["id"]: f["properties"] for f in coll["features"]}


def test_a_whole_run_with_the_real_rows(runs, tmp_path):
    (c0, s0, _), (c1, s1, an) = runs["senza"], runs["con"]
    a, b = by_id(c0), by_id(c1)
    assert {i for i in a if a[i]["it_mw"] != b[i]["it_mw"] or a[i]["tco2_y"] != b[i]["tco2_y"]} == {NOVIGLIO, ROMA_B}
    assert s1["total_it_mw"] == s0["total_it_mw"]
    assert s1["total_mtco2_y"]["central"] == pytest.approx(s0["total_mtco2_y"]["central"], abs=0.02)
    assert an["total"]["tco2_y"]["central"] / 1e6 == pytest.approx(s1["total_mtco2_y"]["central"], abs=0.006)
    removed = a[NOVIGLIO]["it_mw"]["central"] + a[ROMA_B]["it_mw"]["central"]
    assert s1["unattributed_it_mw"] - s0["unattributed_it_mw"] == pytest.approx(removed, abs=0.11)
    assert s1["service"]["not_in_service"] == [ROMA_B, NOVIGLIO] and s1["service"]["unused"] == []
    p = b[NOVIGLIO]
    assert p["service"]["opened"] == "2026-09" and p["service"]["removed_mw"] == round(a[NOVIGLIO]["it_mw"]["central"], 1)
    assert "sensitivity" not in p and an["scenarios"] == []            # nessuna ipotesi su un sito fuori dal calcolo
    assert p["declared"]["reason"] == declared.IDLE and p["declared"]["value_type"] == "obiettivo"
    assert any("service_status.csv" in x["url"] and x["read_at"] for x in s1["sources"])
    assert not any("service_status.csv" in x["url"] for x in s0["sources"])


def test_the_files_to_download_do_not_read_as_zero_emissions(runs):
    coll, s, _ = copy.deepcopy(runs["con"])
    rows = {r["id"]: r for r in csv.DictReader(io.StringIO(export.sites_csv(coll)))}
    assert rows[NOVIGLIO]["in_funzione_alla_data"] == "no" and {r["in_funzione_alla_data"] for r in rows.values()} == {"", "no"}
    col = {x[0]: i for i, x in enumerate(wb.COLUMNS)}
    feat = next(f for f in coll["features"] if f["properties"]["id"] == NOVIGLIO)
    for lang, said in (("it", "ha aperto dopo"), ("en", "opened after")):
        row = wb.site_rows([feat], lang)[-1]
        assert {row[i] for k, i in col.items() if k.startswith(("it_mw", "mwh_y", "tco2_y", "confidence"))} == {None}
        assert said in row[col["power_basis"]]
        assert any(x[4] and "inaugurato il 22 settembre" in x[4] for x in wb.source_rows([feat], lang))
    for lang, said in (("it", "Siti fuori dalla stima"), ("en", "Sites left out")):
        assert any(said in x and x.endswith(": 2.") for x in report.fixed_sections(s, None, lang)["numeri"])


def test_a_zone_counts_only_its_own_sites(runs):
    coll, s, _ = runs["con"]
    got = zone.summary(s, coll["features"], zone.Zone("IT", (8.498, 44.679, 11.421, 46.627)))
    assert got["service"]["not_in_service"] == [NOVIGLIO] and set(got["not_in_service_it_mw"]) == {NOVIGLIO}


def test_an_update_without_a_calculation_stops_if_the_list_of_idle_sites_changes(runs, tmp_path):
    folder, texts = tmp_path / "senza", [f.read_text(encoding="utf-8") for f in (cited.FACTS_FILE, cited.DECLARED_FILE, cited.ENERGY_FILE)]
    with pytest.raises(SystemExit, match=NOVIGLIO):
        cited.update_files("IT", folder, *texts, approved())
    cited.update_files("IT", folder, *texts, "")
    # una nota corretta si aggiorna senza ricalcolo, e la potenza tolta resta quella
    before = by_id(runs["con"][0])[NOVIGLIO]["service"]
    cited.update_files("IT", tmp_path / "con", *texts, approved().replace("Non sappiamo se una parte", "Non si sa se una parte"))
    after = by_id(json.loads((tmp_path / "con" / "sites_IT.geojson").read_text(encoding="utf-8")))[NOVIGLIO]["service"]
    assert after["note"].startswith("Non si sa") and after["removed_mw"] == before["removed_mw"] > 100


def test_the_real_rows_are_complete_and_only_wait_for_a_person():
    rows = service.parse(service_text())
    assert [r["osm_id"] for r in rows] == [NOVIGLIO, ROMA_B]
    for r in rows:
        assert service.why_counted(r, True, DECLARED["reference_date"]) in ("", "non_verificato")
        assert r["note"] and r["note_en"] and r["source_title"]


def test_the_text_of_the_data_pull_request_names_the_sites_that_leave_the_estimate(runs):
    from scripts import site_update

    old, new = ({"sites_IT.geojson": json.dumps(c), "summary_IT.json": json.dumps(s)} for c, s, _ in (runs["senza"], runs["con"]))
    lines = site_update.difference_lines(site_update.differences(old, new, "IT", []))
    out = next(x for x in lines if x.startswith("Siti usciti dalla stima"))
    before = by_id(runs["senza"][0])[NOVIGLIO]["tco2_y"]["central"]
    assert NOVIGLIO in out and ROMA_B in out and f"prima {before}" in out
    assert any(x.startswith("Potenza non attribuita") for x in lines)
    back = site_update.difference_lines(site_update.differences(new, old, "IT", []))
    assert any(x.startswith("Siti rientrati nella stima (2)") for x in back)


def test_the_satellite_check_still_sees_the_power_of_an_idle_site(tmp_path, monkeypatch):
    """Dentro il calcolo intero: il confronto NO2 riceve la potenza tolta alla stima, non lo zero."""
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    (tmp_path / "s.csv").write_text(approved(), encoding="utf-8")
    monkeypatch.setattr(run_mod, "SERVICE_FILE", tmp_path / "s.csv")
    monkeypatch.setattr(run_mod, "cdse_credentials_present", lambda env=None: True)
    monkeypatch.setattr(run_mod.s5p, "TokenSource", lambda: None)
    seen = {}

    class Reached(Exception):
        pass

    def no2(token, features, *a, **k):
        seen.update({f["properties"]["id"]: f["properties"]["it_mw"]["central"] for f in features})
        raise Reached

    monkeypatch.setattr(run_mod.verify, "check_buildings", lambda token, sites, *a, **k: {s.osm_id: {"result": "costruito"} for s in sites})
    monkeypatch.setattr(run_mod.verify, "check_no2", no2)
    with pytest.raises(Reached):
        run_mod.run("IT", 609, tmp_path / "o", overpass_json=DUMP, with_verify=True, verify_from="2025-01-01", verify_to="2026-12-01")
    assert seen[NOVIGLIO] > 100 and seen[ROMA_B] > 5
