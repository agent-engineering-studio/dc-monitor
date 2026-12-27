"""I dati citati e l'aria al suolo arrivano nei file dei siti senza toccare la stima (issue #126)."""
import json
from pathlib import Path

import pytest
import requests

from pipeline import air_stations, built, carbon, criticality, declared, osm, places, verify, views, zone
from pipeline import run as run_mod

FIX = Path(__file__).parent / "fixtures"
DUMP = FIX / "overpass_IT_2026-12-13.json"
ARPA = json.loads((FIX / "arpa_lombardia_no2_2026-12-25.json").read_text(encoding="utf-8"))
CINECA = "n10648561696"
ESTIMATE = ("it_mw", "mwh_y", "tco2_y", "confidence", "operator")


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    monkeypatch.setattr(air_stations, "fetch", lambda *a, **k: pytest.fail("rete non attesa"))


@pytest.fixture
def live(quiet, monkeypatch):
    """Come una lettura dal vivo, con le risposte registrate."""
    monkeypatch.setattr(osm, "fetch", lambda country: json.loads(DUMP.read_text(encoding="utf-8")))
    monkeypatch.setattr(osm, "fetch_query", lambda q: {"elements": []})
    monkeypatch.setattr(places, "attach", lambda *a: {"performed": False})


def props(out):
    return {f["properties"]["id"]: f["properties"] for f in json.loads((out / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]}


def test_cited_data_change_only_the_site_with_a_declared_consumption(tmp_path, quiet, monkeypatch):
    s = run_mod.run("IT", 609, tmp_path / "con", overpass_json=DUMP)
    for name in ("ENERGY_FILE", "SEARCHES_FILE"):
        monkeypatch.setattr(run_mod, name, tmp_path / "manca.csv")
    s0 = run_mod.run("IT", 609, tmp_path / "senza", overpass_json=DUMP)
    a, b = props(tmp_path / "con"), props(tmp_path / "senza")
    assert [i for i in a if any(a[i][k] != b[i][k] for k in ESTIMATE)] == [CINECA]
    c = a[CINECA]
    assert c["mwh_y"] == {"low": 14152.0, "central": 15725.0, "high": 17297.0}
    assert all(c[k] == b[CINECA][k] for k in ("it_mw", "confidence", "operator"))
    assert c["tco2_y"]["central"] == pytest.approx(15724.746 * c["ci_g_kwh"] / 1000, abs=2)
    assert s["total_it_mw"] == s0["total_it_mw"]
    # il totale pubblicato e quello dell'analisi sono la stessa somma
    an = json.loads((tmp_path / "con" / "analysis_IT.json").read_text(encoding="utf-8"))
    assert an["total"]["tco2_y"]["central"] / 1e6 == pytest.approx(s["total_mtco2_y"]["central"], abs=0.006)
    assert a["w1361440709"]["cited"]["operator"]["value"] == "Eni" and c["cited"] is None      # Leonardo è a Bologna
    assert c["declared_energy"]["status"] == "used"
    assert {r["datum"] for r in s["source_searches"]} >= {"list", "energy", "generators"} and s0["source_searches"] == []
    assert s["air_stations"] == {"performed": False}                       # da un file già salvato la rete non si usa
    names = [x["name"] for x in s["sources"]]
    assert any(n.startswith("Consumi annui dichiarati") for n in names) and any(n.startswith("Gestori e date") for n in names)
    assert not any("ARPA" in n for n in names)
    assert all(x["license"] and x["attribution"] and x["read_at"] for x in s["sources"])


def test_a_live_run_adds_the_stations_with_their_source(tmp_path, live, monkeypatch):
    means = {}
    for r in ARPA["values"]:
        means.setdefault(r["idsensore"], []).append(r)
    monkeypatch.setattr(air_stations, "fetch", lambda year: (ARPA["stations"], means))
    s = run_mod.run("IT", 609, tmp_path)
    assert props(tmp_path)["w1361440709"]["air_station"]["no2_ug_m3"] == 14.4
    assert {i: p["air_station"]["name"] for i, p in props(tmp_path).items() if "air_station" in p} == {
        "w1361440709": "Ferrera Erbognone ENI", "n10316973933": "Cornale v.Libertà"}      # il secondo è a Voghera
    assert s["air_stations"] == {"performed": True, "year": 2025, "sites": 2}
    assert any("ARPA" in x["name"] and x["license"] == "CC0 1.0" and x["read_at"] for x in s["sources"])


@pytest.mark.parametrize("error", [requests.ConnectionError("giù"), KeyError("idsensore"), ValueError("non è JSON"),
                                   AttributeError("forma inattesa")])
def test_the_run_ends_even_if_the_air_service_does_not_answer(tmp_path, live, monkeypatch, error):
    def fails(year):
        raise error
    monkeypatch.setattr(air_stations, "fetch", fails)
    s = run_mod.run("IT", 609, tmp_path)
    assert s["air_stations"] == {"performed": False}
    assert not any("air_station" in p for p in props(tmp_path).values())


def test_a_consumption_without_its_site_is_reported(tmp_path, quiet, monkeypatch):
    f = tmp_path / "energy.csv"
    f.write_text(run_mod.ENERGY_FILE.read_text(encoding="utf-8").replace("n10648561696", "n999"), encoding="utf-8")
    monkeypatch.setattr(run_mod, "ENERGY_FILE", f)
    assert run_mod.run("IT", 609, tmp_path, overpass_json=DUMP)["declared_energy"] == {"sites": 0, "used": 0, "unmatched": ["n999"]}


def test_a_zone_does_not_show_national_counts(tmp_path, quiet):
    s = run_mod.run("IT", 609, tmp_path, overpass_json=DUMP)
    fs = json.loads((tmp_path / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    z = zone.summary(s, fs, zone.Zone("IT", (8.8, 45.0, 8.9, 45.2), "Ferrera"))
    assert "declared_energy" not in z and z["air_stations"] == {"performed": False}
    assert {r["scope"] for r in z["source_searches"]} == {"*", "w1361440709"}


def test_declared_module_is_the_only_reader_of_the_energy_file():
    assert run_mod.ENERGY_FILE.name == "declared_energy.csv" and declared.parse_energy(run_mod.ENERGY_FILE.read_text(encoding="utf-8"))


def test_a_zone_keeps_the_searches_about_its_regions():
    from pipeline import zone
    rows = [{"scope": x, "datum": "ground_air"} for x in ("*", "IT-25", "IT-62", "w9")]
    here = [{"id": "w1", "place": {"region": {"code": "IT-25"}}}, {"id": "w2", "place": None}, {"id": "w3"}]
    assert [r["scope"] for r in zone.searches_for(rows, here)] == ["*", "IT-25"]


def test_a_zone_never_invents_a_record_of_searches():
    """Istantanea vecchia: senza registro la pagina non deve leggere «non ancora cercato» (issue #127)."""
    from pipeline import zone
    here = [{"id": "w1", "air_station": {"no2_ug_m3": None}}, {"id": "w2"}]
    assert zone.open_facts({}, here) == {}
    air = {"performed": True, "year": 2025, "sites": 31}
    assert zone.open_facts({"source_searches": [], "air_stations": air}, here) == {
        "source_searches": [], "air_stations": {**air, "sites": 1}}
    assert zone.open_facts({"air_stations": {"performed": False}}, here) == {"air_stations": {"performed": False}}


def test_a_live_run_with_the_check_reads_the_built_maps_and_changes_nothing_else(tmp_path, live, monkeypatch):
    """Issue #183: stessa stima e stesso stato con e senza le due mappe, e le fonti compaiono solo se lette."""
    monkeypatch.setenv("CDSE_CLIENT_ID", "id-di-prova")
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "segreto-di-prova")
    monkeypatch.setattr(air_stations, "fetch", lambda *a, **k: ([], {}))
    monkeypatch.setattr(verify, "check_buildings", lambda token, sites, *a, **k: {
        s.osm_id: {"result": "non_verificabile", "reason": "x", "reason_en": "x"} for s in sites})
    monkeypatch.setattr(verify, "check_no2", lambda *a, **k: {})
    monkeypatch.setattr(criticality, "air_levels", lambda *a, **k: {})
    out = {}
    for name, answer in (("con", "presente"), ("senza", None)):
        def read(token, layer, lon, lat, answer=answer):
            if answer is None:
                raise ValueError("servizio fermo")
            return answer
        monkeypatch.setattr(built, "read_layer", read)
        s = run_mod.run("IT", 609, tmp_path / name, with_verify=True, verify_from="2025-01-01", verify_to="2026-12-01")
        out[name] = s, props(tmp_path / name)
    (s1, a), (s0, b) = out["con"], out["senza"]
    assert s1["built"]["read"] == 2 * len(a) and not s0["built"]["performed"]
    assert {p.pop("built")["height"]["result"] for p in a.values()} == {"presente"}
    assert {p.pop("built")["height"]["result"] for p in b.values()} == {"non_letto"}
    assert a == b and s1["total_mtco2_y"] == s0["total_mtco2_y"]
    names = [[x["name"] for x in s["sources"] if "Land Monitoring" in x["name"]] for s in (s1, s0)]
    assert [len(n) for n in names] == [2, 0]
    assert (tmp_path / "con" / "osm_tasks_IT.geojson").is_file()


def test_images_before_and_after_change_neither_estimate_nor_status(tmp_path, live, monkeypatch):
    """Issue #185: con e senza immagini la stima e lo stato sono gli stessi."""
    monkeypatch.setenv("CDSE_CLIENT_ID", "id-di-prova")
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "segreto-di-prova")
    monkeypatch.setattr(air_stations, "fetch", lambda *a, **k: ([], {}))
    monkeypatch.setattr(built, "read_layer", lambda *a: "presente")
    monkeypatch.setattr(verify, "check_buildings", lambda token, sites, *a, **k: {
        s.osm_id: {"result": "compatibile", "built_since": "2023-11", "reason": "x", "reason_en": "x"} for s in sites})
    monkeypatch.setattr(verify, "check_no2", lambda *a, **k: {})
    monkeypatch.setattr(criticality, "air_levels", lambda *a, **k: {})
    stats = {"mean": 1, "sampleCount": 9, "noDataCount": 0}

    def clear_day(token, body, timeout):
        year = body["aggregation"]["timeRange"]["from"][:4]
        return {"data": [{"interval": {"from": f"{year}-09-20T00:00:00Z"}, "outputs": {"clear": {"bands": {"B0": {"stats": stats}}}}}]}
    out = {}
    for name, answer in (("con", clear_day), ("senza", lambda *a, **k: {"data": []})):
        monkeypatch.setattr(views.s5p, "post_statistics", answer)
        monkeypatch.setattr(views.no2_layer, "post_process", lambda *a, **k: views.PNG + b"x")
        s = run_mod.run("IT", 609, tmp_path / name, with_verify=True, verify_from="2025-01-01", verify_to="2026-12-01")
        out[name] = s, props(tmp_path / name)
    (s1, a), (s0, b) = out["con"], out["senza"]
    assert s1["views"]["read"] > 0 and s1["views"]["failed"] == 0 and not s0["views"]["performed"]
    assert any((tmp_path / "con" / "views").iterdir()) and not (tmp_path / "senza" / "views").exists()
    # da un estratto OSM già salvato le immagini restano; per gli altri paesi non si leggono
    monkeypatch.setattr(views.no2_layer, "post_process", lambda *a, **k: pytest.fail("immagine già letta"))
    again = run_mod.run("IT", 609, tmp_path / "con", overpass_json=DUMP, with_verify=True, verify_from="2025-01-01", verify_to="2026-12-01")
    assert again["views"]["kept"] == s1["views"]["read"]
    fr = run_mod.run("FR", 609, tmp_path / "fr", overpass_json=DUMP, with_verify=True, verify_from="2025-01-01", verify_to="2026-12-01")
    assert fr["views"] == {"performed": False}
    for p in [*a.values(), *b.values()]:
        p.pop("views", None)
    assert a == b and s1["total_mtco2_y"] == s0["total_mtco2_y"] and s1["verification"]["by_status"] == s0["verification"]["by_status"]
