"""Test su una risposta Overpass sintetica con geometrie di dimensione nota."""
import json
import math
import re

import pytest
from fastapi.testclient import TestClient

from pipeline import osm, sentinel2, verify
from pipeline.config import Assumptions, Range
from pipeline.estimate import emissions_tco2, energy_mwh, estimate

LAT0, LON0 = 45.5, 9.2
M_LAT = 1 / 111194.93                      # gradi per metro in latitudine
M_LON = M_LAT / math.cos(math.radians(LAT0))


def square(x_m: float, y_m: float, side_m: float) -> list[dict]:
    """Quadrato con angolo sud-ovest a (x, y) metri dall'origine."""
    pts = [(0, 0), (side_m, 0), (side_m, side_m), (0, side_m), (0, 0)]
    return [{"lat": LAT0 + (y_m + dy) * M_LAT, "lon": LON0 + (x_m + dx) * M_LON} for dx, dy in pts]


def node(i, x, y, tags):
    return {"type": "node", "id": i, "lat": LAT0 + y * M_LAT, "lon": LON0 + x * M_LON, "tags": tags}


def way(i, geom, tags):
    return {"type": "way", "id": i, "geometry": geom, "tags": tags}


@pytest.fixture
def overpass():
    outer = square(5000, 0, 200)
    return {
        "osm3s": {"timestamp_osm_base": "2026-12-12T00:00:00Z"},
        "elements": [
            # campus 500×500 m con due edifici mappati: il campus va scartato
            way(1, square(0, 0, 500), {"landuse": "industrial", "industrial": "data_centre", "name": "Campus A"}),
            way(2, square(50, 50, 100), {"building": "data_center", "telecom": "data_center", "name": "A1", "operator": "Op"}),
            way(3, square(300, 300, 100), {"building": "data_center", "building:levels": "2", "name": "A2"}),
            # punto dentro l'edificio A1: stesso sito, va scartato
            node(4, 100, 100, {"telecom": "data_center", "name": "A1 dup"}),
            # punto isolato: resta, con potenza di default
            node(5, 3000, 3000, {"telecom": "data_center", "name": "Sala server"}),
            # campus senza edifici mappati: resta come campus
            way(6, square(2000, 0, 300), {"landuse": "industrial", "industrial": "data_centre", "name": "Campus B"}),
            # multipoligono 200×200 m con cortile 100×100 m, anello esterno spezzato in due way
            {"type": "relation", "id": 7, "tags": {"type": "multipolygon", "building": "data_center", "name": "C"},
             "members": [
                 {"type": "way", "role": "outer", "geometry": outer[:3]},
                 {"type": "way", "role": "outer", "geometry": outer[2:]},
                 {"type": "way", "role": "inner", "geometry": square(5050, 50, 100)},
             ]},
            # way aperta e oggetto non pertinente: ignorati
            way(8, square(7000, 0, 100)[:-1], {"building": "data_center"}),
            way(9, square(8000, 0, 100), {"building": "warehouse"}),
        ],
    }


def test_areas_are_metric(overpass):
    sites, _ = osm.parse(overpass)
    by = {s.osm_id: s for s in sites}
    assert by["w2"].footprint_m2 == pytest.approx(10_000, rel=0.01)
    assert by["w6"].footprint_m2 == pytest.approx(90_000, rel=0.01)
    assert by["r7"].footprint_m2 == pytest.approx(30_000, rel=0.01)   # 40.000 meno il cortile


def test_deduplication(overpass):
    sites, meta = osm.parse(overpass)
    assert {s.osm_id for s in sites} == {"w2", "w3", "n5", "w6", "r7"}
    assert meta["dropped_duplicates"] == {"point_in_polygon": 1, "campus_with_buildings": 1, "nested_building": 0}
    assert {s.osm_id: s.kind for s in sites} == {"w2": "building", "w3": "building", "n5": "point", "w6": "campus", "r7": "building"}


def test_power_from_geometry(overpass):
    a = Assumptions()
    sites, _ = osm.parse(overpass)
    feats, _ = estimate(sites, 300, a)
    mw = {f["properties"]["id"]: f["properties"]["it_mw"]["central"] for f in feats}
    assert mw["w2"] == pytest.approx(8.0, rel=0.01)     # 10.000 m² × 1 piano × 0,8 kW/m²
    assert mw["w3"] == pytest.approx(16.0, rel=0.01)    # 2 piani
    assert mw["w6"] == pytest.approx(21.6, rel=0.01)    # 90.000 m² × 30% × 0,8
    assert mw["n5"] == 0.5


def test_national_cross_check_italy():
    """609 MW IT × 0,5 × 1,5 × 8760 h × 284,78 g/kWh = 1,14 MtCO2."""
    a = Assumptions()
    mwh = energy_mwh(Range(609, 609, 609), a)
    t = emissions_tco2(mwh, 284.78)
    assert mwh.central == pytest.approx(4_001_130, rel=1e-6)
    assert t.central / 1e6 == pytest.approx(1.139, abs=0.001)
    assert t.low / 1e6 == pytest.approx(0.638, abs=0.001)
    assert t.high / 1e6 == pytest.approx(1.914, abs=0.001)


def test_calibration_preserves_national_total(overpass):
    sites, _ = osm.parse(overpass)
    feats, summary = estimate(sites, 284.78, Assumptions(), national_it_mw=609)
    assert sum(f["properties"]["it_mw"]["central"] for f in feats) == pytest.approx(609, rel=1e-3)
    assert summary["total_mtco2_y"]["central"] == 1.14
    assert summary["calibration_factor_k"] > 1


def test_query_rejects_injection():
    with pytest.raises(ValueError):
        osm.build_query('IT"];node(1);out;//')
    assert 'area["ISO3166-1"="IT"]' in osm.build_query("IT")


def test_query_uses_exact_tag_matches():
    """Collaudo del 13/12/2026: le espressioni regolari sui valori mandavano la query in timeout."""
    q = osm.build_query("IT")
    assert "~" not in q
    for key in ("telecom", "building", "industrial"):
        for value in ("data_center", "data_centre"):
            assert f'nwr["{key}"="{value}"](area.a);' in q


def test_parse_real_overpass_response_for_italy():
    """Risposta reale di overpass-api.de del 13/12/2026 (© OpenStreetMap contributors, ODbL)."""
    from pathlib import Path

    raw = json.loads((Path(__file__).parent / "fixtures" / "overpass_IT_2026-12-13.json").read_text(encoding="utf-8"))
    assert len(raw["elements"]) == 77
    sites, meta = osm.parse(raw)
    assert len(sites) == 71                                    # 3 doppi conteggi e 3 relazioni senza membri (issue #192)
    assert meta["unusable_geometry"] == 3
    assert {s.kind for s in sites} == {"building", "campus", "point"}
    assert all(s.footprint_m2 > 0 for s in sites if s.kind != "point")
    assert all(35 < s.lat < 48 and 6 < s.lon < 19 for s in sites)
    assert meta["osm_timestamp"] == "2026-12-13T18:44:29Z"


def test_relations_become_sites_and_unreadable_ones_are_reported(capsys):
    """Issue #192. Risposta reale del 27/12/2026 con `out body geom` (© OpenStreetMap contributors, ODbL)."""
    from pathlib import Path

    raw = json.loads((Path(__file__).parent / "fixtures" / "overpass_relazioni_IT_2026-12-27.json").read_text(encoding="utf-8"))
    sites, meta = osm.parse(raw)
    assert {s.osm_id: (s.kind, round(s.footprint_m2)) for s in sites} == {
        "r7129758": ("building", 30162), "r14662947": ("building", 8992), "r19065757": ("campus", 51337)}
    assert meta["unusable_geometry"] == 0 and capsys.readouterr().out == ""

    for e in raw["elements"]:
        del e["members"]                                       # come rispondeva Overpass con `out tags geom`
    sites, meta = osm.parse(raw)
    assert sites == [] and meta["unusable_geometry"] == 3
    out = capsys.readouterr().out
    assert "ATTENZIONE" in out and all(i in out for i in ("r7129758", "r14662947", "r19065757"))


def test_api(tmp_path, monkeypatch, overpass):
    from api import main as api_main
    from pipeline import carbon
    from pipeline import run as run_mod

    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    run_mod.run("IT", 609, tmp_path, overpass_json=dump)
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    c = TestClient(api_main.app)
    assert c.get("/api/countries").json() == ["IT"]
    assert len(c.get("/api/countries/it/sites").json()["features"]) == 5
    # i siti di prova sono in Lombardia: intensità regionale 284,78 × 186,1/192,6 (ISPRA 2024) = 275,2 g/kWh (issue #14)
    assert c.get("/api/countries/IT/summary").json()["total_mtco2_y"]["central"] == 1.1
    assert c.get("/api/countries/FR/sites").status_code == 404
    assert c.get("/api/countries/..%2F..%2Fetc/sites").status_code in (404, 422)
    assert c.get("/api/countries/ITA/sites").status_code == 422
    assert c.get("/").headers["x-content-type-options"] == "nosniff"


def test_autoload_runs_pipeline_once_and_reports_outcome(tmp_path, monkeypatch):
    from api import main as api_main

    calls = []
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "load_status", {"state": "fermo", "country": None, "message": ""})
    api_main.autoload("IT", tmp_path, runner=lambda c, mw, out, **kw: calls.append((c, mw, out)))
    assert calls == [("IT", 609.0, tmp_path)]                  # calibrata sul totale nazionale in config
    assert TestClient(api_main.app).get("/api/status").json() == {"state": "pronto", "country": "IT", "message": ""}

    def refused(c, mw, out, **kw):
        raise osm.OverpassError("Nessun server Overpass ha risposto con dati validi.")

    api_main.autoload("IT", tmp_path, runner=refused)
    st = TestClient(api_main.app).get("/api/status").json()
    assert st["state"] == "errore" and "Overpass" in st["message"]


def test_startup_loads_only_missing_data(tmp_path, monkeypatch):
    from api import main as api_main

    started = []
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "IT")
    monkeypatch.setattr(api_main, "autoload", lambda country, data_dir: started.append(country))
    with TestClient(api_main.app):
        pass
    assert started == ["IT"]
    (tmp_path / "summary_IT.json").write_text("{}")
    with TestClient(api_main.app):
        pass
    assert started == ["IT"]                                   # dati presenti: nessun nuovo caricamento
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    (tmp_path / "summary_IT.json").unlink()
    with TestClient(api_main.app):
        pass
    assert started == ["IT"]                                   # caricamento automatico spento


class _Resp:
    def __init__(self, status=200, payload=None, text=None):
        self.status_code, self._payload, self._text = status, payload, text

    def json(self):
        if self._payload is None:
            raise ValueError("non è JSON")
        return self._payload


def test_fetch_skips_a_server_with_an_old_copy_of_osm():
    """Osservato il 24/12/2026: un server di riserva rispondeva con dati fermi al 28 luglio, senza alcun errore."""
    from datetime import UTC, datetime, timedelta
    old = {"osm3s": {"timestamp_osm_base": "2026-07-28T02:16:18Z"}, "elements": []}
    recent = {"osm3s": {"timestamp_osm_base": (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")}, "elements": []}
    replies = {"vecchio": old, "aggiornato": recent}

    def post(url, **kw):
        return _Resp(payload=replies[url])

    assert osm.fetch("IT", servers=["vecchio", "aggiornato"], backoff_s=0, post=post) is recent
    with pytest.raises(osm.OverpassError, match="fermi al 2026-07-28"):
        osm.fetch("IT", servers=["vecchio"], retries=1, backoff_s=0, post=post)


@pytest.mark.parametrize(("stamp", "ok"), [
    ("2026-12-22T12:00:00Z", True), ("2026-12-21T12:00:00Z", False), ("2026-12-24T10:00:00", True), ("2026-07-28", False), (None, True)])
def test_check_age_limit_and_formats(stamp, ok):
    from datetime import UTC, datetime
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)
    if ok:
        osm.check_age({"osm3s": {"timestamp_osm_base": stamp}}, "u", now)
    else:
        with pytest.raises(osm.OverpassError, match="fermi al"):
            osm.check_age({"osm3s": {"timestamp_osm_base": stamp}}, "u", now)


def test_fetch_does_not_mistake_refusals_for_empty_results(overpass):
    """Casi osservati dal vivo: rifiuto con HTTP 200 + JSON di errore, ed errore del server in XML con HTTP 200."""
    from datetime import UTC, datetime
    overpass = {**overpass, "osm3s": {"timestamp_osm_base": datetime.now(UTC).isoformat()}}
    replies = {
        "a": _Resp(payload={"error": "Your queries are permanently banned"}),
        "b": _Resp(text="<?xml ...> runtime error: open64"),
        "c": _Resp(payload=overpass),
    }
    calls = []

    def post(url, **kw):
        calls.append(url)
        return replies[url]

    assert osm.fetch("IT", servers=["a", "b", "c"], backoff_s=0, post=post) is overpass
    calls.clear()
    with pytest.raises(osm.OverpassError, match="permanently banned"):
        osm.fetch("IT", servers=["a", "b"], retries=3, backoff_s=0, post=post)
    assert calls.count("a") == 1 and calls.count("b") == 3      # il server che blocca non viene ritentato
    with pytest.raises(osm.OverpassError, match="timed out"):
        osm.fetch("IT", servers=["d"], retries=1, backoff_s=0,
                  post=lambda url, **kw: _Resp(payload={"elements": [], "remark": "runtime error: Query timed out"}))


# ---------- stato di verifica ----------

def months(start: str, values: list[float], key: str) -> list[dict]:
    y, m = int(start[:4]), int(start[5:7])
    out = []
    for v in values:
        out.append({"month": f"{y:04d}-{m:02d}", key: v})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def test_building_check_three_outcomes():
    r = verify.Rules()
    field = verify.building_check(months("2025-01", [0.55, 0.62, 0.70, 0.66, 0.48, 0.52, 0.6, 0.58], "ndvi"), r)
    assert field["result"] == "non_costruito"
    # campo fino a marzo 2021, poi cantiere ed edificio: la data di rimozione è il primo mese successivo
    built = verify.building_check(months("2020-06", [0.6] * 10 + [0.12] * 30, "ndvi"), r)
    assert built["result"] == "compatibile" and built["built_since"] == "2021-04"
    old = verify.building_check(months("2019-01", [0.1] * 24, "ndvi"), r)
    assert old["result"] == "compatibile" and old["built_since"] is None
    assert verify.building_check(months("2025-01", [0.32] * 12, "ndvi"), r)["result"] == "non_verificabile"
    assert verify.building_check(months("2025-01", [0.1] * 3, "ndvi"), r)["result"] == "non_verificabile"
    # un campo arato per pochi mesi non deve passare per edificio: conta l'anno intero
    ploughed = verify.building_check(months("2025-01", [0.7] * 8 + [0.1] * 4, "ndvi"), r)
    assert ploughed["result"] == "non_costruito"


def no2_series(start: str, ratios: list[float]) -> list[dict]:
    return [{**m, "background_mol_m2": 1e-4, "no2_mol_m2": m["r"] * 1e-4} for m in months(start, ratios, "r")]


def test_no2_check_before_and_after_opening():
    r = verify.Rules()
    rising = no2_series("2020-01", [1.0] * 24 + [1.0] * 6 + [1.5] * 12)      # apertura 2022-01
    flat = no2_series("2020-01", [1.3] * 42)                                  # città vicina, ma nessun cambiamento
    assert verify.no2_check(rising, "2022-01", 80, r)["result"] == "anomalia"
    assert verify.no2_check(rising, "2022-01", 80, r)["change"] == 1.5
    assert verify.no2_check(flat, "2022-01", 80, r)["result"] == "nessuna_anomalia"
    assert verify.no2_check(rising, "2022-01", 5, r)["result"] == "non_verificabile"      # sotto sensibilità
    assert verify.no2_check(rising, None, 80, r)["result"] == "non_verificabile"          # apertura ignota
    assert verify.no2_check(rising[:27], "2022-01", 80, r)["result"] == "non_verificabile"  # troppo pochi mesi dopo


def test_status_combinations():
    ok, veg, unk = {"result": "compatibile"}, {"result": "non_costruito"}, {"result": "non_verificabile"}
    none, anomaly, blind = {"result": "nessuna_anomalia"}, {"result": "anomalia"}, {"result": "non_verificabile"}
    assert verify.status(ok, none) == "coerente"
    assert verify.status(ok, blind) == "coerente"
    assert verify.status(ok, anomaly) == "sottostimato"
    assert verify.status(unk, anomaly) == "sottostimato"
    assert verify.status(veg, anomaly) == "smentito"
    assert verify.status(unk, blind) == "non verificabile"


def test_sentinel2_request_uses_footprint_polygon():
    ring = square(0, 0, 100)
    req = sentinel2.build_request(ring, "2025-01-01", "2026-01-01")
    poly = req["input"]["bounds"]["geometry"]
    assert poly["type"] == "Polygon" and poly["coordinates"][0][0] == poly["coordinates"][0][-1]
    assert poly["coordinates"][0][0] == [ring[0]["lon"], ring[0]["lat"]]            # GeoJSON: prima la longitudine
    assert req["input"]["data"][0]["type"] == "sentinel-2-l2a"
    # la lettura della risposta è provata sulla risposta reale registrata, in test_cdse.py


class FakeTokenSource:
    """Al posto del token vero: nessuna richiesta al servizio di identità."""

    def __call__(self):
        return "token-di-prova"

    def usage(self):
        return {"requests": 0, "processing_units": 0.0}


def test_run_with_verification(tmp_path, monkeypatch, overpass):
    """A2 (w3) risulta un campo: va azzerato e la sua potenza non deve restare nel totale ripartito."""
    from pipeline import carbon
    from pipeline import run as run_mod

    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(run_mod.s5p, "TokenSource", FakeTokenSource)
    monkeypatch.setenv("CDSE_CLIENT_ID", "id-di-prova")
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "segreto-di-prova")
    a2_lat = LAT0 + 350 * M_LAT

    def fake_ndvi(token, ring, d_from, d_to):
        is_a2 = abs(sum(p["lat"] for p in ring[:-1]) / 4 - a2_lat) < 1e-6
        return months("2020-06", [0.6] * 40 if is_a2 else [0.6] * 10 + [0.1] * 30, "ndvi")

    def fake_no2(token, lat, lon, d_from, d_to):
        return {"series": no2_series("2019-04", [1.0] * 24 + [1.0] * 6 + [1.6] * 12)}

    monkeypatch.setattr(verify.sentinel2, "site_ndvi_series", fake_ndvi)
    monkeypatch.setattr(verify.s5p, "site_series", fake_no2)
    air_calls = []

    def fake_air(token, request):
        # NO2 dell'aria attorno al sito (issue #82): sei giorni al mese, sopra la soglia dell'aria carica
        air_calls.append(request["aggregation"]["timeRange"])
        a, b = request["aggregation"]["timeRange"]["from"][:7], request["aggregation"]["timeRange"]["to"][:7]
        out = []
        for m in verify.months_between(a + "-01", b + "-01"):
            out += [{"interval": {"from": f"{m}-{d:02d}T00:00:00Z"},
                     "outputs": {"no2": {"bands": {"B0": {"stats": {"mean": 1.2e-4, "sampleCount": 16, "noDataCount": 0}}}}}}
                    for d in range(1, 7)]
        return {"data": out}
    monkeypatch.setattr("pipeline.s5p.post_statistics", fake_air)
    summary = run_mod.run("IT", 609, tmp_path, overpass_json=dump, with_verify=True,
                          verify_from="2018-07-01", verify_to="2026-12-01")
    feats = {f["properties"]["id"]: f["properties"] for f in json.loads((tmp_path / "sites_IT.geojson").read_text())["features"]}
    assert feats["w3"]["verification"]["status"] == "smentito" and feats["w3"]["tco2_y"]["central"] == 0
    assert sum(p["it_mw"]["central"] for p in feats.values()) == pytest.approx(609, rel=1e-3)
    assert feats["n5"]["verification"]["status"] == "non verificabile"           # punto senza impronta
    assert feats["w2"]["verification"]["status"] == "sottostimato"               # NO2 in aumento dopo il 2021-04
    assert feats["w2"]["verification"]["building"]["built_since"] == "2021-04"
    assert summary["verification"]["by_status"] == {"coerente": 0, "sottostimato": 3, "smentito": 1, "non verificabile": 1}
    # criticità (issue #82): ogni sito ha la sua aria letta, i siti vicini condividono la stessa richiesta
    assert air_calls and len(air_calls) < len(feats) * 2
    assert feats["w2"]["criticality"]["main"] == "sottostimato"
    assert feats["w3"]["criticality"]["main"] == "smentito"
    assert all("aria" in [x["code"] for x in p["criticality"]["signals"]] for p in feats.values())
    assert summary["criticality"]["by_signal"]["sottostimato"] == 3 and summary["criticality"]["by_signal"]["aria"] == 5


# ---------- generazione in loco (issue #6) ----------

def _gen(i, x, y, source, kind="generator", **extra):
    tags = {"power": kind, f"{kind}:source": source, **extra}
    return node(i, x, y, tags)


def test_onsite_generation_gas_in_campus_solar_elsewhere_far_ignored(overpass):
    from pipeline.config import COMBUSTION_SOURCES, RENEWABLE_SOURCES

    overpass["elements"] += [
        _gen(100, 2100, 100, "gas", **{"generator:output:electricity": "10 MW"}),   # dentro il Campus B (w6)
        _gen(101, 5100, 250, "solar"),                                             # 50 m fuori dal perimetro di C (r7)
        _gen(102, 9000, 9000, "diesel"),                                           # lontano da tutto
        _gen(103, 3000, 3000 + 1000, "diesel"),                                    # 1 km dal punto n5: fuori raggio
    ]
    sites, meta = osm.parse(overpass)
    assert meta["osm_elements"] == 9                                               # i generatori non contano come siti
    gens = osm.parse_generators(overpass)
    assert len(gens) == 4
    assert osm.attach_generation(sites, gens, 300, COMBUSTION_SOURCES, RENEWABLE_SOURCES) == 2
    by_id = {s.osm_id: s for s in sites}
    assert by_id["w6"].onsite == {"count": 1, "by_class": {"combustione": 1}, "sources": ["gas"],
                                  "declared_output": ["10 MW"], "combustion": True}
    assert by_id["r7"].onsite["by_class"] == {"rinnovabile": 1} and by_id["r7"].onsite["combustion"] is False
    assert by_id["n5"].onsite is None and by_id["w2"].onsite is None


def ring(x, y, w, h):
    pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
    return [{"lat": LAT0 + b * M_LAT, "lon": LON0 + a * M_LON} for a, b in pts]


@pytest.mark.parametrize("other, metres", [
    ([ring(50, 50, 0, 0)[:1]], 0), ([ring(250, 50, 0, 0)[:1]], 150),       # un punto dentro e uno fuori
    ([ring(110, 0, 1000, 100)], 10),                                       # impianto lungo: conta il bordo, non il centro
    ([ring(40, 40, 10, 10)], 0), ([ring(-500, -500, 1100, 1100)], 0),      # contenuto nel sito, e viceversa
    ([ring(-50, 40, 200, 10)], 0),                                         # lo attraversa senza vertici dentro
])
def test_distance_between_shapes(other, metres):
    assert osm.distance_between_m([ring(0, 0, 100, 100)], other) == pytest.approx(metres, abs=0.5)
    assert osm.distance_between_m(other, [ring(0, 0, 100, 100)]) == pytest.approx(metres, abs=0.5)


def test_generators_are_attached_by_their_perimeter_or_bounds():
    """Un impianto lungo 1 km che comincia a 10 m, e un oggetto dato con il solo riquadro dentro un campus grande."""
    plant = way(50, ring(110, 0, 1000, 100), {"power": "plant", "plant:source": "gas"})
    inner = ring(5450, 5450, 100, 100)
    boxed = {"type": "relation", "id": 51, "tags": {"power": "plant", "plant:source": "gas"},
             "bounds": {"minlat": inner[0]["lat"], "minlon": inner[0]["lon"], "maxlat": inner[2]["lat"], "maxlon": inner[2]["lon"]}}
    data = {"elements": [way(1, square(0, 0, 100), {"building": "data_center"}),
                         way(2, square(5000, 5000, 1000), {"telecom": "data_center"}), plant, boxed]}
    sites, _ = osm.parse(data)
    assert osm.attach_generation(sites, osm.parse_generators(data), 300, frozenset({"gas"}), frozenset()) == 2
    assert all(s.onsite["count"] == 1 for s in sites)


def test_a_plant_outline_split_over_several_ways():
    """Relazione con il contorno su più way: chiuso contiene il sito; aperto (a C) conta solo la distanza dalle linee."""
    def relation(sides):
        return {"type": "relation", "id": 60, "tags": {"power": "plant", "plant:source": "gas"},
                "members": [{"type": "way", "ref": i, "role": "outer", "geometry": g} for i, g in enumerate(sides)]}

    r = ring(-1000, -1000, 2100, 2100)
    sides = [r[i:i + 2] for i in range(4)]
    for members, attached in ((sides, 1), ([[r[1], r[0], r[3]], [r[3], r[2]]], 0)):
        data = {"elements": [way(1, square(0, 0, 100), {"building": "data_center"}), relation(members)]}
        sites, _ = osm.parse(data)
        assert osm.attach_generation(sites, osm.parse_generators(data), 300, frozenset({"gas"}), frozenset()) == attached


def test_onsite_note_only_for_combustion_not_already_flagged():
    gas, solar = {"combustion": True}, {"combustion": False}
    assert verify.onsite_note("coerente", gas)
    assert verify.onsite_note("non verificabile", gas)
    assert verify.onsite_note("sottostimato", gas) is None                          # già segnalato dal satellite
    assert verify.onsite_note("smentito", gas) is None
    assert verify.onsite_note("coerente", solar) is None
    assert verify.onsite_note("coerente", None) is None


def test_query_reads_generators_only_around_data_centers():
    q = osm.build_query("IT", onsite_radius_m=300)
    assert '->.dc;' in q and '.dc out body geom;' in q
    assert 'nwr["power"="generator"](around.dc:300);' in q and 'nwr["power"="plant"](around.dc:300);' in q
    assert '"power"="generator"](area.a)' not in q


def test_output_mw_parsing():
    assert osm.output_mw("1030 MW") == 1030
    assert osm.output_mw("500 kW") == pytest.approx(0.5)
    assert osm.output_mw("2,5 MW") == pytest.approx(2.5)
    assert osm.output_mw("yes") is None and osm.output_mw("") is None


def test_real_generators_around_italian_data_centers():
    """Risposta reale del 13/12/2026 (© OpenStreetMap contributors, ODbL): 8 fotovoltaici e la centrale
    a gas Enipower di Ferrera Erbognone, una relazione restituita senza membri, con il solo riquadro."""
    from pathlib import Path

    from pipeline.config import COMBUSTION_SOURCES, RENEWABLE_SOURCES

    raw = json.loads((Path(__file__).parent / "fixtures" / "overpass_IT_generazione_2026-12-13.json").read_text(encoding="utf-8"))
    sites, meta = osm.parse(raw)
    assert meta["osm_elements"] == 77 and len(sites) == 71                     # stessi siti di prima
    gens = osm.parse_generators(raw)
    assert len(gens) == 9                                                      # la relazione senza membri non va persa
    plant = next(g for g in gens if g["power"] == "plant")
    assert plant["source"] == "gas" and plant["output_mw"] == 1030
    assert all(g["output"] == "" for g in gens if g["power"] == "generator")   # "yes" non è una potenza
    osm.attach_generation(sites, gens, 300, COMBUSTION_SOURCES, RENEWABLE_SOURCES)
    assert not any(s.onsite and s.onsite["combustion"] for s in sites)         # la centrale di rete non è combustione del sito
    near = [s for s in sites if s.onsite and s.onsite.get("nearby_grid_plants")]
    assert [s.osm_id for s in near] == ["w1361440709"]


def test_small_gas_plant_counts_as_onsite_combustion():
    from pipeline.config import COMBUSTION_SOURCES, RENEWABLE_SOURCES

    site = osm.parse({"elements": [way(1, square(0, 0, 200), {"building": "data_center"})]})[0][0]
    gens = osm.parse_generators({"elements": [_gen(2, 100, 100, "gas", kind="plant", **{"plant:output:electricity": "20 MW"})]})
    osm.attach_generation([site], gens, 300, COMBUSTION_SOURCES, RENEWABLE_SOURCES)
    assert site.onsite["combustion"] is True and "nearby_grid_plants" not in site.onsite


# ---------- licenze e scarico dei dati (issue #8) ----------

def test_csv_neutralises_formulas_from_osm_names(tmp_path, monkeypatch, overpass):
    import csv
    import io

    from pipeline import carbon, export
    from pipeline import run as run_mod

    overpass["elements"][1]["tags"]["name"] = '=HYPERLINK("http://x","clic")'
    overpass["elements"][1]["tags"]["operator"] = "-2+3"
    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    run_mod.run("IT", 609, tmp_path, overpass_json=dump)
    collection = json.loads((tmp_path / "sites_IT.geojson").read_text())
    rows = list(csv.DictReader(io.StringIO(export.sites_csv(collection))))
    assert len(rows) == 5
    a1 = next(r for r in rows if r["id"] == "w2")
    assert a1["nome"].startswith("'=") and a1["operatore"] == "'-2+3"
    assert float(a1["emissioni_tco2_anno_basse"]) <= float(a1["emissioni_tco2_anno_centrali"]) <= float(a1["emissioni_tco2_anno_alte"])


def test_outputs_carry_license_and_dated_sources(tmp_path, monkeypatch, overpass):
    from pipeline import carbon
    from pipeline import run as run_mod

    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    summary = run_mod.run("IT", 609, tmp_path, overpass_json=dump)
    names = [s["name"] for s in summary["sources"]]
    assert any("OpenStreetMap" in n for n in names) and any("Ember" in n for n in names) and any("Politecnico" in n for n in names)
    assert not any("Copernicus" in n for n in names)                               # verifica non eseguita: fonte non usata
    assert all(s["license"] and s["attribution"] and s["read_at"] for s in summary["sources"])
    assert summary["license"]["license"] == "ODbL 1.0"
    geo = json.loads((tmp_path / "sites_IT.geojson").read_text())
    assert geo["license"]["license"] == "ODbL 1.0" and geo["sources"] == summary["sources"]


def test_download_package(tmp_path, monkeypatch, overpass):
    import io
    import zipfile

    from api import main as api_main
    from pipeline import carbon
    from pipeline import run as run_mod

    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    run_mod.run("IT", 609, tmp_path, overpass_json=dump)
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    r = TestClient(api_main.app).get("/api/countries/it/download")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="dc-monitor_IT.zip"' in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert sorted(z.namelist()) == ["LICENZA.txt", "riepilogo_IT.json", "siti_IT.csv", "siti_IT.geojson"]
    lic = z.read("LICENZA.txt").decode()
    assert "ODbL 1.0" in lic and "OpenStreetMap" in lic and "stimate, non misurate" in lic
    assert "conferm" not in lic.replace("non confermarne", "")
    assert TestClient(api_main.app).get("/api/countries/FR/download").status_code == 404


# ---------- ingresso da estratto OSM filtrato con osmium (issue #2) ----------
# I file in tests/fixtures/osmium_sintetico*.geojson sono uscite reali di osmium 1.19.1 sugli
# stessi casi del fixture overpass, generati da tests/fixtures/osmium_sintetico_genera.py.

FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"


def osmium_fixture(name="osmium_sintetico.geojson") -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_osmium_geojson_gives_same_sites_as_overpass(overpass):
    a, meta_a = osm.parse(overpass)
    b, meta_b = osm.parse_geojson(osmium_fixture())
    by_a, by_b = {s.name: s for s in a}, {s.name: s for s in b}
    assert set(by_a) == set(by_b) == {"A1", "A2", "Sala server", "Campus B", "C"}
    for name, s in by_a.items():
        t = by_b[name]
        assert (t.kind, t.levels, t.operator) == (s.kind, s.levels, s.operator)
        assert t.footprint_m2 == pytest.approx(s.footprint_m2, rel=0.01, abs=1e-6)
        assert (t.lat, t.lon) == pytest.approx((s.lat, s.lon), abs=1e-5)
    assert meta_b["dropped_duplicates"] == meta_a["dropped_duplicates"]
    assert {s.osm_id for s in b} == {"w2", "w3", "n114", "w6", "r7"}               # id originali da -a type,id
    assert meta_b["osm_input"] == "osmium" and meta_b["osm_timestamp"] is None


def test_osmium_ids_from_type_id_and_missing():
    """Con --add-unique-id=type_id osmium chiama le aree "a<2·id>" (way) e "a<2·id+1>" (relazioni)."""
    b, _ = osm.parse_geojson(osmium_fixture("osmium_sintetico_type_id.geojson"))
    assert {s.osm_id for s in b} == {"w2", "w3", "n114", "w6", "r7"}
    bare = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [LON0, LAT0]}, "properties": {"telecom": "data_center"}}]}
    (s,), _ = osm.parse_geojson(bare)
    assert re.fullmatch(r"x\d{1,15}", s.osm_id) and s.osm_url == ""                 # senza id: niente link, niente errore
    other = {**bare["features"][0], "geometry": {"type": "Point", "coordinates": [LON0 + 1, LAT0]}}
    (t,), _ = osm.parse_geojson({"type": "FeatureCollection", "features": [other]})
    assert t.osm_id != s.osm_id                                                     # due file diversi, due siti diversi
    twice, _ = osm.parse_geojson({"type": "FeatureCollection", "features": [other, *bare["features"], other]})
    assert sorted(z.osm_id for z in twice) == sorted([s.osm_id, t.osm_id])          # l'ordine non conta, i doppioni nemmeno


def test_osmium_lines_and_unrelated_features_are_ignored():
    """Senza --geometry-types osmium scrive ogni way chiusa anche come linea: non deve contare due volte."""
    fc = osmium_fixture()
    lines = [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": f["geometry"]["coordinates"][0][0]},
              "properties": dict(f["properties"])} for f in fc["features"] if f["geometry"]["type"] == "MultiPolygon"]
    other = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [LON0, LAT0]}, "properties": {"amenity": "cafe"}}
    sites, meta = osm.parse_geojson({"type": "FeatureCollection", "features": fc["features"] + lines + [other]})
    assert len(sites) == 5 and meta["unusable_geometry"] == len(lines)


def test_osmium_polygon_with_hole_and_multipolygon_area():
    ring = lambda x, y, s: [[p["lon"], p["lat"]] for p in square(x, y, s)]  # noqa: E731
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"building": "data_center", "@type": "relation", "@id": 1},
         "geometry": {"type": "Polygon", "coordinates": [ring(0, 0, 200), ring(50, 50, 100)]}},
        {"type": "Feature", "properties": {"industrial": "data_centre", "@type": "relation", "@id": 2},
         "geometry": {"type": "MultiPolygon", "coordinates": [[ring(1000, 0, 100)], [ring(2000, 0, 200), ring(2050, 50, 100)]]}},
    ]}
    by = {s.osm_id: s for s in osm.parse_geojson(fc)[0]}
    assert by["r1"].footprint_m2 == pytest.approx(30_000, rel=0.01)
    assert by["r2"].footprint_m2 == pytest.approx(10_000 + 30_000, rel=0.01)       # esterni sommati, foro sottratto
    assert by["r2"].kind == "campus"


def test_osmium_generators_are_read_when_present():
    fc = osmium_fixture()
    gas = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [LON0 + 2100 * M_LON, LAT0 + 100 * M_LAT]},
           "properties": {"@type": "node", "@id": 900, "power": "generator", "generator:source": "gas",
                          "generator:output:electricity": "2 MW"}}
    gens = osm.parse_generators_geojson({"type": "FeatureCollection", "features": fc["features"] + [gas]})
    assert [(g["id"], g["source"], g["output_mw"]) for g in gens] == [("n900", "gas", 2.0)]


def test_run_with_osm_geojson(tmp_path, monkeypatch):
    from pipeline import carbon
    from pipeline import run as run_mod

    src = tmp_path / "dc.geojson"
    src.write_text((FIXTURES / "osmium_sintetico.geojson").read_text(encoding="utf-8"))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    summary = run_mod.run("IT", 609, tmp_path, osm_geojson=src, osm_date="2026-12-15")
    assert summary["sites"] == 5 and summary["osm_input"] == "osmium"
    osm_src = summary["sources"][0]
    assert "osmium" in osm_src["name"] and "osmium" in osm_src["name_en"]
    assert osm_src["read_at"] == "2026-12-15" and osm_src["license"] == "ODbL 1.0"
    assert (tmp_path / "sites_IT.geojson").is_file() and (tmp_path / "summary_IT.json").is_file()
    with pytest.raises(SystemExit):
        run_mod.run("IT", 609, tmp_path, overpass_json=src, osm_geojson=src)

# ---------- testi in due lingue (issue #38) ----------

def test_verification_reasons_have_english_version():
    r = verify.Rules()
    outcomes = [
        verify.building_check([], r),
        verify.building_check(months("2020-01", [0.8] * 40, "ndvi"), r),
        verify.building_check(months("2020-01", [0.6] * 10 + [0.1] * 30, "ndvi"), r),
        verify.no2_check([], None, 0, r),
        verify.no2_check([], None, 1000, r),
        verify.no2_check([], "2020-01", 1000, r),
    ]
    for o in outcomes:
        assert o["reason"] and o["reason_en"] and o["reason"] != o["reason_en"]
    note = verify.onsite_note("coerente", {"combustion": True}, lang="en")
    assert note.startswith("combustion") and verify.onsite_note("coerente", {"combustion": True}).startswith("generazione")


def test_sources_and_method_note_have_english_version(tmp_path, monkeypatch, overpass):
    from pipeline import carbon
    from pipeline import run as run_mod

    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    s = run_mod.run("IT", 609, tmp_path, overpass_json=dump)
    assert s["method_note_en"].startswith("Location-based")
    assert all(src["name_en"] for src in s["sources"])


# ---------- somma parziale nell'elenco dei siti (issue #18) ----------

def test_summary_carries_what_the_page_needs_for_partial_sums(tmp_path, monkeypatch):
    """La somma parziale nella pagina usa la regola del totale: servono ipotesi, intensità e riferimento."""
    from pipeline import carbon
    from pipeline import run as run_mod
    fixture = FIXTURES / "overpass_IT_2026-12-13.json"
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    s = run_mod.run("IT", 609, tmp_path, overpass_json=fixture)
    a = s["assumptions"]
    sites = json.loads((tmp_path / "sites_IT.geojson").read_text())["features"]

    # stessa regola della pagina (subtotal in app.js), applicata a tutti i siti più la potenza non attribuita (Fase A):
    # deve dare il totale nazionale. Ogni sito ha la sua intensità (regionale, issue #14); la quota non attribuita,
    # che non ha una regione, usa la media nazionale.
    def tco2(k):
        sites_t = sum(f["properties"]["it_mw"]["central"] * f["properties"]["ci_g_kwh"] for f in sites)
        rest = s["unattributed_it_mw"] * s["carbon_intensity_g_kwh"]
        return (sites_t + rest) * a["load_factor"][k] * a["pue"][k] * 8760 / 1000 / 1e6
    p = sum(f["properties"]["it_mw"]["central"] for f in sites) + s["unattributed_it_mw"]
    assert s["national_it_mw_reference"] == 609 and p == pytest.approx(609, abs=0.5)
    for k in ("low", "central", "high"):
        assert tco2(k) == pytest.approx(s["total_mtco2_y"][k], abs=0.01)
