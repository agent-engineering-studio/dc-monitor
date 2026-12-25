"""Livello visivo NO2 sulla mappa (issue #7): richiesta, immagini mensili, indice, API, pagina. Nessun test usa la rete.

L'immagine in tests/fixtures/cdse_no2_IT_2026-11_2026-12-23.png è la risposta reale della Process API del 23/12/2026
per novembre 2026 sull'Italia (EPSG:3857, 250 × 326 pixel, 3,1 unità di elaborazione)."""
import json
from pathlib import Path

import pytest

from pipeline import no2_layer as nl
from pipeline import run as run_mod
from pipeline.config import NO2_LAYER

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PNG = (FIXTURES / "cdse_no2_IT_2026-11_2026-12-23.png").read_bytes()
WEB = Path(__file__).resolve().parent.parent / "web"
BBOX = [6.303, 35.189, 18.817, 47.385]


def test_months_and_ranges():
    assert nl.last_months("2026-12-23", 3) == ["2026-09", "2026-10", "2026-11"]
    assert nl.last_months("2026-01-05", 2) == ["2025-11", "2025-12"]
    assert nl.month_range("2026-12") == ("2026-12-01T00:00:00Z", "2027-01-01T00:00:00Z")


def test_request_is_in_web_mercator_with_square_pixels():
    body = nl.build_request(BBOX, "2026-11", NO2_LAYER["stops"], 0.05, 75)
    assert body["input"]["bounds"]["properties"]["crs"].endswith("EPSG/0/3857")
    x0, y0, x1, y1 = body["input"]["bounds"]["bbox"]
    assert nl.to_mercator(0, 45)[1] == pytest.approx(5_621_521.5, abs=1)      # valore di riferimento di EPSG:3857
    assert x0 == pytest.approx(6.303 * 111_319.49, abs=1)
    assert (body["output"]["width"], body["output"]["height"]) == (250, 326)          # come la risposta reale
    assert (x1 - x0) / body["output"]["width"] == pytest.approx((y1 - y0) / body["output"]["height"], rel=0.01)
    data = body["input"]["data"][0]
    assert "timeliness" not in json.dumps(data)                 # OFFL coprirebbe solo da luglio 2022 (issue #3)
    assert data["dataFilter"]["timeRange"] == {"from": "2026-11-01T00:00:00Z", "to": "2026-12-01T00:00:00Z"}


def test_evalscript_averages_orbits_and_uses_the_declared_scale():
    js = nl.evalscript(NO2_LAYER["stops"])
    assert 'mosaicking: "ORBIT"' in js and "sum / n" in js         # media di tutte le orbite, non una sola
    assert "[254, 232, 56]" in js and "[0, 34, 78]" in js        # primo e ultimo colore della scala
    assert f"n < {NO2_LAYER['min_orbits']}" in js and "[0, 0, 0, 0]" in js


def test_country_bbox_from_regions_or_sites():
    regions = {"features": [{"geometry": {"type": "Polygon", "coordinates": [[[7, 36], [18, 36], [18, 47], [7, 47], [7, 36]]]}}]}
    assert nl.country_bbox(regions, [], 0.3) == [6.7, 35.7, 18.3, 47.3]
    feats = [{"geometry": {"coordinates": [9, 45]}}, {"geometry": {"coordinates": [12, 42]}}]
    assert nl.country_bbox(None, feats, 0.5) == [8.5, 41.5, 12.5, 45.5]
    assert nl.country_bbox(None, [], 0.5) is None


class Fetch:
    def __init__(self, fail=()):
        self.months, self.fail = [], set(fail)

    def __call__(self, body):
        m = body["input"]["data"][0]["dataFilter"]["timeRange"]["from"][:7]
        self.months.append(m)
        if m in self.fail:
            raise RuntimeError("HTTP 503")
        return PNG


def test_render_writes_images_and_index_and_skips_months_already_read(tmp_path):
    months = ["2026-09", "2026-10", "2026-11"]
    f = Fetch()
    idx = nl.render(None, "IT", BBOX, months, tmp_path, today="2026-12-05", fetch=f)
    assert f.months == months and [m["month"] for m in idx["months"]] == months
    assert (tmp_path / "no2" / "IT_2026-11.png").read_bytes() == PNG
    assert "Copernicus Sentinel data 2026" in idx["attribution"] and "does not show data center emissions" in idx["note"]
    # stesso mese di calendario: nessuna richiesta
    f2 = Fetch()
    nl.render(None, "IT", BBOX, months, tmp_path, today="2026-12-20", fetch=f2)
    assert f2.months == []
    # mese dopo: si rileggono solo gli ultimi due, che Sentinel-5P OFFL può ancora completare
    f3 = Fetch()
    nl.render(None, "IT", BBOX, months + ["2026-12"], tmp_path, today="2027-01-03", fetch=f3)
    assert f3.months == ["2026-11", "2026-12"]


def test_failed_month_keeps_previous_image_and_does_not_stop_the_others(tmp_path):
    nl.render(None, "IT", BBOX, ["2026-10", "2026-11"], tmp_path, today="2026-12-05", fetch=Fetch())
    idx = nl.render(None, "IT", BBOX, ["2026-10", "2026-11", "2026-12"], tmp_path, today="2027-01-03",
                    fetch=Fetch(fail={"2026-11", "2026-12"}))
    assert [m["month"] for m in idx["months"]] == ["2026-10", "2026-11"]          # novembre resta, dicembre manca
    assert {x["month"] for x in idx["failed"]} == {"2026-11", "2026-12"}


def test_changed_bbox_or_rendering_rewrites_everything(tmp_path, monkeypatch):
    nl.render(None, "IT", BBOX, ["2026-11"], tmp_path, today="2026-12-05", fetch=Fetch())
    f = Fetch()
    nl.render(None, "IT", [6, 35, 19, 48], ["2026-11"], tmp_path, today="2026-12-06", fetch=f)
    assert f.months == ["2026-11"]
    monkeypatch.setitem(nl.NO2_LAYER, "min_alpha", 9)            # cambia la resa: l'immagine vecchia non vale più
    f = Fetch()
    nl.render(None, "IT", [6, 35, 19, 48], ["2026-11"], tmp_path, today="2026-12-06", fetch=f)
    assert f.months == ["2026-11"]


def test_changed_rendering_keeps_the_old_set_until_the_new_one_is_complete(tmp_path, monkeypatch):
    """La prima rigenerazione dopo la issue #113, con il servizio che risponde a metà: la mappa non si svuota."""
    months = ["2026-10", "2026-11"]
    before = nl.render(None, "IT", BBOX, months, tmp_path, today="2026-12-05", fetch=Fetch())
    monkeypatch.setitem(nl.NO2_LAYER, "alpha_from", 1e-5)
    new = PNG + b"nuova"
    half = nl.render(None, "IT", BBOX, months, tmp_path, today="2026-12-06",
                     fetch=lambda body: new if "2026-10-01" in json.dumps(body) else Fetch(fail=set(months))(body))
    assert half["months"] == before["months"] and [x["month"] for x in half["failed"]] == ["2026-11"]
    assert json.loads(nl.index_path(tmp_path, "IT").read_text())["alpha_from"] == before["alpha_from"]
    assert (tmp_path / "no2" / "IT_2026-10.png").read_bytes() == PNG
    done = nl.render(None, "IT", BBOX, months, tmp_path, today="2026-12-06", fetch=lambda body: new)
    assert done["alpha_from"] == 1e-5 and (tmp_path / "no2" / "IT_2026-10.png").read_bytes() == new


def test_post_process_retries_and_counts_units():
    calls = []

    class R:
        def __init__(self, code, content=b"", headers=None):
            self.status_code, self.content, self.headers = code, content, headers or {}

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

    replies = [R(429, headers={"Retry-After": "0"}), R(200, PNG, {"x-processingunits-spent": "3.11"})]

    class Tok:
        units = 0.0

        def __call__(self):
            return "t"

        def record(self, pu):
            self.units += pu

    tok = Tok()
    out = nl.post_process(tok, {}, post=lambda *a, **k: calls.append(k) or replies.pop(0), sleep=lambda s: None)
    assert out == PNG and len(calls) == 2 and tok.units == 3.11
    with pytest.raises(RuntimeError, match="PNG"):
        nl.post_process("t", {}, post=lambda *a, **k: R(200, b"<html>"), sleep=lambda s: None)


def test_without_credentials_the_layer_is_skipped(tmp_path, monkeypatch):
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    s = run_mod.make_no2_layer("IT", None, [{"geometry": {"coordinates": [9, 45]}}], tmp_path)
    assert s["performed"] is False and "credenziali" in s["reason"] and not (tmp_path / "no2_IT.json").exists()


def test_make_no2_layer_summary_and_source(tmp_path):
    s = run_mod.make_no2_layer("IT", None, [{"geometry": {"coordinates": [9, 45]}}], tmp_path, fetch=Fetch())
    assert s["performed"] and s["months"] == NO2_LAYER["months"] and s["failed"] == []
    src = run_mod.sources_used(None, None, None, {"performed": False}, no2=s)
    assert any(x["name"].startswith("Copernicus") and "Copernicus Sentinel data" in x["attribution"] for x in src)


def test_api_serves_index_and_only_valid_images(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main as api_main
    nl.render(None, "IT", BBOX, ["2026-11"], tmp_path, today="2026-12-05", fetch=Fetch())
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    with TestClient(api_main.app) as c:
        assert c.get("/api/countries/it/no2").json()["months"][0]["month"] == "2026-11"
        r = c.get("/api/countries/IT/no2/2026-11.png")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == PNG
        assert c.get("/api/countries/IT/no2/2026-10.png").status_code == 404
        assert c.get("/api/countries/IT/no2/2026-13.png").status_code == 422
        assert c.get("/api/countries/IT/no2/..%2F..%2Fsummary_IT.png").status_code in (404, 422)
        assert c.get("/api/countries/FR/no2").status_code == 404
        # nessuna origine nuova: la pagina carica le immagini dalla stessa origine
        assert "sh.dataspace" not in r.headers.get("content-security-policy", "")


def test_page_never_talks_to_copernicus_and_says_what_the_layer_is():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "dataspace.copernicus" not in js and "CDSE" not in js
    assert '"/no2/"' in js and 'map.getLayer("sites-halo") ? "sites-halo"' in js          # sotto i cerchi
    assert 'e.sourceId === "no2"' in js                                                   # errore: livello spento
    it = json.loads((WEB / "i18n" / "it.json").read_text(encoding="utf-8"))
    assert "Non sono le emissioni dei data center" in it["no2.note"]
    # sempre acceso (issue #113): nessun interruttore, e la nota sta nel riquadro, non dietro un'apertura a richiesta
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'type="checkbox"' not in html and "no2-on" not in js and "no2-opacity" not in js
    assert html.index('data-i18n="no2.note"') < html.index('<details id="more"')


def test_light_air_leaves_the_map_clean():
    """Sotto alpha_from il pixel è trasparente; la pagina disegna la scala con la stessa regola."""
    assert NO2_LAYER["min_alpha"] == 0 and 0 < NO2_LAYER["alpha_from"] < NO2_LAYER["alpha_full_at"]
    assert "(x - AFROM) / (AFULL - AFROM)" in nl.evalscript(NO2_LAYER["stops"])
    assert "(v - from) / (no2.alpha_full_at - from)" in (WEB / "app.js").read_text(encoding="utf-8")
