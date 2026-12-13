"""Misure di sicurezza da non far regredire (issue #12)."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from pipeline import osm

WEB = Path(__file__).resolve().parent.parent / "web"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")       # nessun caricamento dalla rete nei test
    with TestClient(api_main.app) as c:
        yield c


@pytest.mark.parametrize("path", ["/", "/api/countries", "/api/status", "/api/countries/IT/summary"])
def test_security_headers_on_every_response(client, path):
    h = client.get(path).headers
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "strict-origin-when-cross-origin"
    csp = h["content-security-policy"]
    assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "script-src" not in csp or "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]


@pytest.mark.parametrize("country", ["..", "I/", "IT.json", "ITA", "1T", "%2e%2e"])
def test_country_parameter_cannot_build_paths(client, country):
    assert client.get(f"/api/countries/{country}/sites").status_code in (404, 422)


@pytest.mark.parametrize("country", ['IT"];node(1);out;//', "it", "I", "ITA", ""])
def test_overpass_query_rejects_anything_but_two_capitals(country):
    with pytest.raises(ValueError):
        osm.build_query(country)


def test_page_never_writes_html_from_data():
    """I testi di OSM entrano solo con textContent: nessuna API che interpreta HTML nel codice della pagina."""
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert not re.search(r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|\beval\(|new Function\(", js)


def test_page_loads_no_external_scripts_or_styles():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for src in re.findall(r'<(?:script|link)[^>]+(?:src|href)="([^"]+)"', html):
        assert not re.match(r"^(https?:)?//", src), src


def test_methodology_page_never_claims_measurement():
    """Il principio del progetto: il satellite non conferma né misura le emissioni."""
    text = (WEB / "metodologia.html").read_text(encoding="utf-8").lower()
    for phrase in ("il satellite conferma", "il satellite misura", "emissioni misurate", "confermate dal satellite",
                   "misurate dal satellite", "conferma le emissioni", "misura le emissioni"):
        assert phrase not in text, phrase
    assert "non può confermarne" in text and "stima" in text


def test_methodology_page_is_local_and_writes_no_html():
    html = (WEB / "metodologia.html").read_text(encoding="utf-8")
    for src in re.findall(r'<(?:script|link)[^>]+(?:src|href)="([^"]+)"', html):
        assert not re.match(r"^(https?:)?//", src), src
    assert "<script>" not in html                                     # niente script in linea: la CSP li bloccherebbe
    js = (WEB / "metodologia.js").read_text(encoding="utf-8")
    assert not re.search(r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|\beval\(", js)


# ---------- sfondo della mappa (issue #11) ----------

def test_production_basemap_never_reaches_osm_tile_servers(client, monkeypatch, tmp_path):
    (tmp_path / "tiles").mkdir()
    (tmp_path / "tiles" / "basemap.pmtiles").write_bytes(b"PM" + bytes(1000))
    monkeypatch.setattr(api_main, "TILES", tmp_path / "tiles")
    monkeypatch.setattr(api_main, "BASEMAP", "auto")
    assert client.get("/api/config").json() == {"basemap": "pmtiles", "pmtiles_url": "/tiles/basemap.pmtiles"}
    csp = client.get("/").headers["content-security-policy"]
    assert "tile.openstreetmap.org" not in csp and "worker-src 'self'" in csp and "script-src 'self'" in csp


def test_development_basemap_allows_only_osm_tile_origin(client, monkeypatch, tmp_path):
    monkeypatch.setattr(api_main, "TILES", tmp_path / "manca")
    monkeypatch.setattr(api_main, "BASEMAP", "auto")
    assert client.get("/api/config").json()["basemap"] == "osm"
    csp = client.get("/").headers["content-security-policy"]
    assert "img-src 'self' data: blob: https://tile.openstreetmap.org" in csp
    monkeypatch.setattr(api_main, "BASEMAP", "pmtiles")                 # forzato: niente OSM anche senza file
    assert "tile.openstreetmap.org" not in client.get("/").headers["content-security-policy"]


def test_pmtiles_served_with_byte_ranges(tmp_path, monkeypatch):
    """La pagina legge il file a pezzi: senza risposte 206 la libreria pmtiles si rifiuta di funzionare."""
    from fastapi.staticfiles import StaticFiles

    payload = bytes(range(256)) * 64
    (tmp_path / "basemap.pmtiles").write_bytes(payload)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    app = api_main.FastAPI()
    app.mount("/tiles", StaticFiles(directory=tmp_path), name="tiles")
    r = TestClient(app).get("/tiles/basemap.pmtiles", headers={"Range": "bytes=100-199"})
    assert r.status_code == 206 and r.content == payload[100:200] and r.headers["content-length"] == "100"


def test_page_uses_vendored_maplibre_without_leaflet():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'type="module" src="app.js"' in html and "leaflet" not in html.lower()
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert 'from "./vendor/maplibre/maplibre-gl.mjs"' in js
    assert (WEB / "vendor" / "maplibre" / "maplibre-gl-worker.mjs").is_file()
    for d in ("maplibre", "pmtiles", "basemaps"):
        assert any((WEB / "vendor" / d).glob("LICENSE*")), d
