"""Zona dell'installazione (issue #115): configurazione, forbice di una parte dei siti, API filtrata."""
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api.main as api_main
from pipeline import analysis, zone
from pipeline.config import Assumptions

ROOT = Path(__file__).resolve().parent.parent
REGIONS = json.loads((ROOT / "pipeline" / "boundaries" / "regions_IT.geojson").read_text(encoding="utf-8"))
A = Assumptions()
LOMBARDIA = {"DC_MONITOR_BBOX": "8.498,44.679,11.421,46.627", "DC_MONITOR_ZONE_NAME": "Lombardia"}


def feat(i, mw, lon=9.0, lat=45.0, **p):
    e = {k: 0.0 for k in ("low", "central", "high")}
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": {
        "id": i, "name": i, "operator": "", "kind": "building", "confidence": "media", "footprint_m2": 1, "osm_url": "",
        "it_mw": {"low": mw / 2, "central": mw, "high": mw * 2}, "tco2_y": e, "mwh_y": e, "ci_g_kwh": 200, "declared": None, **p}}


def test_zone_from_env():
    assert zone.from_env({}) is None and zone.from_env({"DC_MONITOR_COUNTRY": "fr"}) is None
    z = zone.from_env(LOMBARDIA)
    assert (z.country, z.name) == ("IT", "Lombardia") and z.contains(9.19, 45.46) and not z.contains(12.5, 41.9)


@pytest.mark.parametrize("env, says", [
    ({"DC_MONITOR_BBOX": "1,2,3"}, "quattro numeri"), ({"DC_MONITOR_BBOX": "a,b,c,d"}, "quattro numeri"),
    ({"DC_MONITOR_BBOX": "11,44,8,46"}, "invertiti"), ({"DC_MONITOR_BBOX": "8,44,11,95"}, "fuori dai limiti"),
    ({"DC_MONITOR_BBOX": "nan,44,11,46"}, "fuori dai limiti"),
    ({"DC_MONITOR_ZONE_NAME": "Lombardia"}, "manca DC_MONITOR_BBOX"),
    ({**LOMBARDIA, "DC_MONITOR_COUNTRY": "ITA"}, "due lettere"), ({**LOMBARDIA, "DC_MONITOR_ZONE_NAME": "x" * 81}, "80 caratteri"),
])
def test_wrong_settings_say_what_to_fix(env, says):
    with pytest.raises(zone.ZoneError, match=says):
        zone.from_env(env)


@pytest.mark.parametrize("box, ok", [
    ((8.498, 44.679, 11.421, 46.627), True), ((9.18, 45.46, 9.19, 45.47), True),   # il secondo sta tutto dentro Milano
    ((13.786985, 43.195864, 13.796985, 43.205864), True), ((14.19, 40.53, 14.27, 40.56), True),   # costa; Capri
    ((16.2181, 41.2822, 16.2681, 41.5822), True), ((12.5, 35.45, 12.65, 35.55), True),             # costa; Lampedusa
    ((44.679, 8.498, 46.627, 11.421), False), ((2.2, 48.8, 2.4, 48.9), False),      # latitudine per prima; Parigi
])
def test_box_must_touch_the_country(box, ok):
    z = zone.Zone("IT", box)
    assert zone.touches(z, REGIONS) is ok and zone.touches(z, None)
    if not ok:
        with pytest.raises(zone.ZoneError, match="non tocca il territorio di IT"):
            zone.check(z, REGIONS)


def test_part_of_the_sites_keeps_the_national_total():
    """Totale 100 MW. La parte da 10 può andare da 5 a 20; quella da 90 può scendere e salire solo di quanto si muove l'altra."""
    small, big = [feat("w1", 10)], [feat("w2", 90)]
    mw = lambda a, b: analysis.subtotal(a, A, 200, True, b)["it_mw"]  # noqa: E731
    assert mw(small, big) == {"low": 5.0, "central": 10.0, "high": 20.0}
    assert mw(big, small) == {"low": 80.0, "central": 90.0, "high": 95.0}
    assert mw(small + big, []) == {"low": 100.0, "central": 100.0, "high": 100.0}
    assert analysis.subtotal(small, A, 200, False, big)["it_mw"] == {"low": 5.0, "central": 10.0, "high": 20.0}
    assert analysis.subtotal([], A, 200, True, big)["tco2_y"] == {"low": 0.0, "central": 0.0, "high": 0.0}


def test_page_and_pipeline_use_the_same_rule():
    node = shutil.which("node")
    if not node:
        pytest.skip("serve Node")
    s = {"assumptions": {k: vars(getattr(A, k)) if hasattr(getattr(A, k), "__dict__") else
                         {x: getattr(getattr(A, k), x) for x in ("low", "central", "high")} for k in ("load_factor", "pue")},
         "carbon_intensity_g_kwh": 200}
    fs = [feat("w1", 10), feat("w2", 90, ci_g_kwh=300), feat("w3", 40), feat("w4", 7, declared={"status": "used", "pue": 1.2}),
          feat("w5", 3, declared_energy={"status": "used"}, mwh_y={"low": 900, "central": 1000, "high": 1100})]
    away = [feat("w9", 25)]
    cases = [(part, cal) for part in ([0], [4], [0, 4], [0, 1, 2, 3, 4], [1], [0, 3], [1, 2, 3], [0, 1, 2, 3], []) for cal in (609, None)]
    script = ("import(process.argv[1]).then((m) => { const [fs, s, away, cases] = JSON.parse(process.argv[2]);"
              "console.log(JSON.stringify(cases.map(([part, cal]) => { const shown = part.map((i) => fs[i]);"
              "const t = { ...s, national_it_mw_reference: cal, zone: { outside_it_mw: away } };"
              "return m.subtotal(shown, t, m.outsideOf(shown, fs, t)); }))); })")
    r = subprocess.run([node, "-e", script, (ROOT / "web" / "sums.js").as_uri(),  # noqa: S603
                        json.dumps([fs, s, analysis.power_sum(away), cases])], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    for got, (part, cal) in zip(json.loads(r.stdout), cases, strict=True):
        rest = [f for i, f in enumerate(fs) if i not in part] + away
        assert got == pytest.approx(analysis.subtotal([fs[i] for i in part], A, 200, bool(cal), rest)["tco2_y"], abs=1)


@pytest.fixture
def client(monkeypatch):
    """L'istantanea pubblicata, vista da un'installazione con il riquadro della Lombardia."""
    monkeypatch.setattr(api_main, "DATA", ROOT / "pages" / "data")
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    monkeypatch.setattr(api_main, "ZONE", zone.from_env(LOMBARDIA))
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    with TestClient(api_main.app) as c:
        yield c


def test_api_serves_only_the_zone(client):
    base = "/api/countries/IT"
    national = json.loads((ROOT / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    z = api_main.ZONE
    inside = {f["properties"]["id"] for f in national if z.contains(*f["geometry"]["coordinates"])}
    out = next(f["properties"]["id"] for f in national if f["properties"]["id"] not in inside)
    s, an = client.get(base + "/summary").json(), client.get(base + "/analysis").json()
    assert {f["properties"]["id"] for f in client.get(base + "/sites").json()["features"]} == inside
    assert s["sites"] == len(inside) == sum(s["sites_by_kind"].values()) == sum(s["verification"]["by_status"].values())
    assert s["zone"]["name"] == "Lombardia" and s["zone"]["national"]["sites"] == len(national)
    assert sum(r["sites"] for r in s["zone"]["by_region"]) == len(inside) and len(s["zone"]["by_region"]) > 1
    assert an["total"]["tco2_y"]["central"] == pytest.approx(s["total_mtco2_y"]["central"] * 1e6, abs=1)
    assert "sensitivity" not in an and "scenarios" not in an          # riguardano il totale nazionale
    assert {f["properties"]["id"] for f in client.get("/api/sites?bbox=-10,30,30,60").json()["features"]} == inside
    assert client.get("/api/sites?bbox=12,41,13,42").json()["features"] == []
    assert client.get("/api/countries").json() == ["IT"]
    for url in ("/api/countries/FR/sites", base + "/report", base + "/history", "/api/world/summary", "/api/world/sites",
                base + "/verification", f"/api/sites/{out}/history", f"{base}/sites/{out}/observations"):
        assert client.get(url).status_code == 404, url
    text = json.dumps(s)
    assert not [f["properties"]["id"] for f in national if f["properties"]["id"] not in inside and f["properties"]["id"] in text]
    assert "osm_elements" not in s and s["carbon_intensity_regional"]["sites"] == len(inside)
    one = sorted(inside)[0]
    assert client.get(f"/api/sites/{one}/history").status_code == 200
    with zipfile.ZipFile(io.BytesIO(client.get(base + "/download").content)) as pack:
        assert "Lombardia" in pack.read("LICENZA.txt").decode() and out not in pack.read("siti_IT.csv").decode()


def _site(i, lon, region=None, province=None, town=None):
    def area(x):
        return x and {"code": x if x[0].isupper() and "-" in x else None, "name": x}
    return {"geometry": {"coordinates": [lon, 45.0]},
            "properties": {"id": i, "place": {"region": area(region), "province": area(province), "municipality": area(town)}}}


def test_areas_count_the_whole_country_only_where_the_box_has_a_site():
    feats = [_site("a", 9, "IT-25", town="Siziano"), _site("b", 20, "IT-25", town="Siziano"), _site("c", 20, "IT-25", town="Pavia"),
             _site("d", 20, "IT-34", town="Verona"), _site("e", 9, None, "IE-D", "Dublin"), _site("f", 20, None, "IE-D", "Swords"),
             {"geometry": {"coordinates": [9, 45]}, "properties": {"id": "g", "place": None}}]
    inside, outside = zone.split(feats, zone.Zone("IT", (8, 44, 10, 46)))
    lost = [_site("h", 20), _site("i", 20, "IT-25"), {"geometry": {}, "properties": {"id": "l"}}]        # senza territorio o senza Comune
    assert zone.unplaced(outside) == 0 and zone.unplaced(outside + lost) == 3
    assert zone.areas(inside, feats) == {"IT-25": {"sites": 3, "municipalities": {"Siziano": 2}},      # Pavia e Verona non ci sono
                                         "IE-D": {"sites": 2, "municipalities": {"Dublin": 1}}}         # senza regioni vale la provincia


def test_areas_served_by_the_api_match_the_published_data(client):
    national = json.loads((ROOT / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    shown = client.get("/api/countries/IT/sites").json()["features"]
    got = client.get("/api/countries/IT/summary").json()["zone"]["areas"]

    def tally(feats, *levels):
        return Counter(tuple(f["properties"]["place"][x]["code"] for x in levels) for f in feats)
    here, whole = tally(shown, "region"), tally(national, "region")
    assert {(k,): v["sites"] for k, v in got.items()} == {k: whole[k] for k in here}
    assert any(whole[k] > n for k, n in here.items()) and whole[("IT-25",)] == here[("IT-25",)]    # tagliati e interi
    towns = tally(national, "region", "municipality")
    assert {(r, t): n for r, v in got.items() for t, n in v["municipalities"].items()} == {
        k: towns[k] for k in tally(shown, "region", "municipality")}


def test_empty_box_is_zero_sites_not_an_error(client, monkeypatch):
    monkeypatch.setattr(api_main, "ZONE", zone.Zone("IT", (16.0, 40.5, 16.05, 40.55), ""))
    s = client.get("/api/countries/IT/summary").json()
    assert s["sites"] == 0 and s["total_mtco2_y"] == {"low": 0.0, "central": 0.0, "high": 0.0}
    assert s["zone"]["by_region"] == [] and client.get("/api/countries/IT/analysis").status_code == 200


def test_routes_with_the_database_are_filtered_too(client, monkeypatch):
    data = ROOT / "pages" / "data"
    fc, s = (json.loads((data / n).read_text(encoding="utf-8")) for n in ("sites_IT.geojson", "summary_IT.json"))

    async def latest(country):
        return {"summary": json.dumps(s), "id": 7}, fc
    monkeypatch.setattr(api_main, "_latest", latest)
    files = client.get("/api/countries/IT/summary").json()
    monkeypatch.setattr(api_main, "POOL", object())
    try:
        db = client.get("/api/countries/IT/summary").json()
        assert db["run_id"] == 7 and db["sites"] == files["sites"] == len(client.get("/api/countries/IT/sites").json()["features"])
        assert len(client.get("/api/sites?bbox=-10,30,30,60").json()["features"]) == db["sites"]
    finally:
        monkeypatch.setattr(api_main, "POOL", None)


@pytest.mark.parametrize("env, out, err", [
    ({"DC_MONITOR_COUNTRY": "FR", "DC_MONITOR_AUTOLOAD": "IT"}, "FR None", ""),
    ({"DC_MONITOR_AUTOLOAD": "FR"}, "FR None", ""), ({"DC_MONITOR_COUNTRY": "FR", "DC_MONITOR_AUTOLOAD": ""}, " None", ""),
    ({}, "IT None", ""), ({"DC_MONITOR_COUNTRY": "ITA"}, "", "Zona non valida"),
    ({"DC_MONITOR_BBOX": "44.679,8.498,46.627,11.421"}, "", "Zona non valida"),
])
def test_start(env, out, err, tmp_path):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DC_MONITOR_")}
    r = subprocess.run([sys.executable, "-c", "import api.main as m; print(m.AUTOLOAD, m.ZONE)"], cwd=ROOT,  # noqa: S603
                       env={**clean, "DC_MONITOR_DATA": str(tmp_path), **env}, capture_output=True, text=True, timeout=60)
    assert r.stdout.rstrip("\n") == out and err in r.stderr and "Traceback" not in r.stderr
    assert (r.returncode == 0) is not bool(err)


def test_public_site_ignores_the_zone_of_the_shell(tmp_path, monkeypatch):
    from scripts import build_pages
    for name in ("DATA", "TILES", "AUTOLOAD", "BASEMAP", "RATE_LIMIT"):
        monkeypatch.setattr(api_main, name, getattr(api_main, name))
    monkeypatch.setattr(api_main, "ZONE", zone.from_env(LOMBARDIA))
    monkeypatch.setenv("DC_MONITOR_DATA", str(tmp_path))
    build_pages.build_map(ROOT / "pages" / "data", tmp_path / "mappa")
    s = json.loads((tmp_path / "mappa" / "api" / "countries" / "IT" / "summary.json").read_text(encoding="utf-8"))
    assert "zone" not in s


def test_page_explains_the_zone_and_not_the_national_total():
    it = json.loads((ROOT / "web" / "i18n" / "it.json").read_text(encoding="utf-8"))
    assert "quella di questa zona no" in it["reliability.zone"] and "tutto il paese" in it["calibration.zone"]
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'part = s.zone || s.territory' in js and 'part ? "reliability.zone"' in js and 'part ? "calibration.zone"' in js
