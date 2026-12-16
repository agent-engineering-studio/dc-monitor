"""Misure di sicurezza da non far regredire (issue #12)."""
import json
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


@pytest.mark.parametrize("name", ["app.js", "i18n.js", "metodologia.js", "report.js"])
def test_page_never_writes_html_from_data(name):
    """I testi di OSM e dei dizionari entrano solo con textContent: nessuna API che interpreta HTML."""
    js = (WEB / name).read_text(encoding="utf-8")
    assert not re.search(r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|\beval\(|new Function\(", js)


@pytest.mark.parametrize("name", ["index.html", "metodologia.html", "methodology.html", "report.html"])
def test_page_loads_no_external_scripts_or_styles(name):
    html = (WEB / name).read_text(encoding="utf-8")
    for src in re.findall(r'<(?:script|link)[^>]+(?:src|href)="([^"]+)"', html):
        assert not re.match(r"^(https?:)?//", src), src
    assert "<script>" not in html                                     # niente script in linea: la CSP li bloccherebbe


def test_methodology_page_never_claims_measurement():
    """Il principio del progetto: il satellite non conferma né misura le emissioni."""
    text = (WEB / "metodologia.html").read_text(encoding="utf-8").lower()
    for phrase in ("il satellite conferma", "il satellite misura", "emissioni misurate", "confermate dal satellite",
                   "misurate dal satellite", "conferma le emissioni", "misura le emissioni"):
        assert phrase not in text, phrase
    assert "non può confermarne" in text and "stima" in text


def test_english_methodology_page_never_claims_measurement():
    text = (WEB / "methodology.html").read_text(encoding="utf-8").lower()
    for phrase in ("satellite confirms", "satellite measures", "measured emissions", "confirmed by the satellite",
                   "measured by the satellite", "confirms the emissions", "measures the emissions"):
        assert phrase not in text, phrase
    assert "cannot confirm its value" in text and "estimate" in text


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


# ---------- testi in due lingue (issue #38) ----------

def _dicts() -> dict[str, dict]:
    return {lang: json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("it", "en")}


def test_dictionaries_have_same_keys_and_plain_text_values():
    d = _dicts()
    assert set(d["it"]) == set(d["en"])
    for lang, words in d.items():
        for k, v in words.items():
            assert isinstance(v, str) and v.strip(), (lang, k)
            assert "<" not in v and ">" not in v, (lang, k)          # testo semplice: la pagina non interpreta HTML
            assert set(re.findall(r"\{(\w+)\}", v)) == set(re.findall(r"\{(\w+)\}", d["it"][k])), (lang, k)


def test_every_key_used_by_the_pages_exists():
    keys = set(_dicts()["it"])
    used = set()
    for name in ("index.html", "metodologia.html", "methodology.html", "report.html"):
        used |= set(re.findall(r'data-i18n(?:-aria|-href)?="([^"]+)"', (WEB / name).read_text(encoding="utf-8")))
    for name in ("app.js", "metodologia.js", "report.js"):
        js = (WEB / name).read_text(encoding="utf-8")
        used |= set(re.findall(r'\bt\("([^"]+)"', js))
        for title, text in re.findall(r'setState\("\w+", "([^"]+)", "([^"]*)"', js):
            used |= {title, text} - {""}
        used |= set(re.findall(r'"(legend\.[\w. ]+)"', js))
    prefixes = {k for k in used if k.endswith(".")}                 # chiavi composte in esecuzione, es. "facts.kind." + tipo
    assert all(any(key.startswith(p) for key in keys) for p in prefixes), prefixes
    assert used and used - prefixes <= keys, used - prefixes - keys


def test_dictionaries_never_claim_that_emissions_are_confirmed_or_measured():
    """Ogni «conferma» o «misura» nei testi dell'interfaccia deve essere negata nella stessa frase."""
    negations = {"it": ("non ", "nessun"), "en": ("not ", "cannot", "no ", "never")}
    for lang, words in _dicts().items():
        for k, v in words.items():
            for m in re.finditer(r"conferm|misur|confirm|measur", v.lower()):
                before = v.lower()[max(0, m.start() - 40):m.start()]
                assert any(n in before for n in negations[lang]), (lang, k, v)


# ---------- scheda del sito (issue #17) ----------

def test_site_card_replaces_popup_and_keeps_link_check():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "Popup(" not in js and "setHTML" not in js                    # niente popup di MapLibre
    assert 'id="card"' in html and 'role="dialog"' in html and 'aria-labelledby="card-title"' in html
    # il link a OpenStreetMap si mostra solo con la forma attesa, come prima
    assert r"/^https:\/\/www\.openstreetmap\.org\/(node|way|relation)\/\d+$/.test(p.osm_url)" in js
    # dall'indirizzo si accettano solo id OSM o id brevi alfanumerici: niente testo arbitrario
    assert r"/^(node|way|relation)\/(\d+)$/" in js and r"/^[a-z]\w{0,40}$/" in js
    # nome e operatore del sito entrano come testo
    assert '$("card-title").textContent = p.name' in js and '$("card-operator").textContent = p.operator' in js


# ---------- elenco dei siti (issue #18) ----------

def test_site_list_reads_only_expected_values_from_address():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert '(h.get("q") || "").slice(0, 80)' in js                        # ricerca troncata
    assert 'if (VIEW_VALUES[k].includes(h.get(k))) v[k] = h.get(k)' in js  # filtri solo fra i valori previsti
    assert 'el("span", p.name || t("site.noName"), "sr-name")' in js       # nome del sito come testo
    assert 'el("span", p.operator || t("site.noOperator"), "sr-op")' in js

