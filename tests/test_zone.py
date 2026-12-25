"""Zona dell'installazione (issue #115): configurazione, forbice di una parte dei siti, API filtrata."""
import io
import json
import shutil
import subprocess
import zipfile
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
    fs = [feat("w1", 10), feat("w2", 90, ci_g_kwh=300), feat("w3", 40), feat("w4", 7, declared={"status": "used", "pue": 1.2})]
    away = [feat("w9", 25)]
    cases = [(part, cal) for part in ([0], [1], [0, 3], [1, 2, 3], [0, 1, 2, 3], []) for cal in (609, None)]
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
                f"/api/sites/{out}/history", f"{base}/sites/{out}/observations"):
        assert client.get(url).status_code == 404, url
    one = sorted(inside)[0]
    assert client.get(f"/api/sites/{one}/history").status_code == 200
    with zipfile.ZipFile(io.BytesIO(client.get(base + "/download").content)) as pack:
        assert "Lombardia" in pack.read("LICENZA.txt").decode() and out not in pack.read("siti_IT.csv").decode()


def test_empty_box_is_zero_sites_not_an_error(client, monkeypatch):
    monkeypatch.setattr(api_main, "ZONE", zone.Zone("IT", (15.0, 40.0, 15.01, 40.01), ""))
    s = client.get("/api/countries/IT/summary").json()
    assert s["sites"] == 0 and s["total_mtco2_y"] == {"low": 0.0, "central": 0.0, "high": 0.0}
    assert s["zone"]["by_region"] == [] and client.get("/api/countries/IT/analysis").status_code == 200
