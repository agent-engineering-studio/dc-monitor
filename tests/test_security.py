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


@pytest.mark.parametrize("name", ["app.js", "i18n.js", "metodologia.js", "report.js", "cosa-manca.js", "manifesto.js", "dati-aperti.js"])
def test_page_never_writes_html_from_data(name):
    """I testi di OSM e dei dizionari entrano solo con textContent: nessuna API che interpreta HTML."""
    js = (WEB / name).read_text(encoding="utf-8")
    assert not re.search(r"\.(innerHTML|outerHTML)\s*=|insertAdjacentHTML|document\.write|\beval\(|new Function\(", js)


@pytest.mark.parametrize("name", ["index.html", "metodologia.html", "methodology.html",
                                  "report.html", "cosa-manca.html", "manifesto.html", "manifesto-en.html"])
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
    for name in ("index.html", "metodologia.html", "methodology.html", "report.html", "cosa-manca.html",
                 "manifesto.html", "manifesto-en.html"):
        used |= set(re.findall(r'data-i18n(?:-aria|-href)?="([^"]+)"', (WEB / name).read_text(encoding="utf-8")))
    for name in ("app.js", "metodologia.js", "report.js", "cosa-manca.js", "manifesto.js"):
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
    negations = {"it": ("non ", "nessun"), "en": ("not ", "cannot", "no ", "never", "nobody")}
    # Uniche eccezioni, con il testo esatto: le etichette di «Terreno e aria», che il satellite misura davvero.
    allowed = {"it": {"origin.meas": "misurati dal satellite", "origin.ground": "misurato solo il terreno",
                      "origin.air": "misurata solo l'aria"},
               "en": {"origin.meas": "measured by satellite", "origin.ground": "only the ground measured",
                      "origin.air": "only the air measured"}}
    # L'NO2 della zona è misurato davvero (Sentinel-5P, centraline): queste frasi parlano solo di quello, mai di CO₂.
    no2_only = {"no2.title", "no2.note", "zone.color", "say.zone", "say.station"}
    for lang, words in _dicts().items():
        assert {k: words[k] for k in allowed[lang]} == allowed[lang]
        for k in no2_only:
            assert ("NO₂" in words[k] or "Sentinel-5P" in words[k]) and "CO₂" not in words[k], (lang, k)
        assert "Non sono le emissioni" in words["no2.note"] or "These are not the data centers' emissions" in words["no2.note"]
        assert words["card.seen"] == {"it": "Terreno e aria", "en": "Ground and air"}[lang]
    # quelle etichette arrivano solo da satellite(p), e solo accanto a quel titolo
    for path in [*WEB.glob("*.js"), *WEB.glob("*.html")]:
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"origin\.(meas|ground|air)", text), path.name
        assert path.name == "app.js" or '"origin.' not in text, path.name
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert len(re.findall(r'"card\.seen", satellite\(p\)[,)]', js)) == 2
    assert not re.search(r'"(meas|ground|air)"', js)
    assert len(re.findall(r'"origin\.', js)) == 1 and 't("origin." + origin)' in js
    for lang, words in _dicts().items():
        for k, v in words.items():
            if k in allowed[lang] or k in no2_only:
                continue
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
    assert '$("card-title").textContent = siteName(p)' in js and '$("card-operator").textContent = operatorText(p)' in js


# ---------- elenco dei siti (issue #18) ----------

def test_site_list_reads_only_expected_values_from_address():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert '(h.get("q") || "").slice(0, 80)' in js                        # ricerca troncata
    assert 'if (VIEW_VALUES[k].includes(h.get(k))) v[k] = h.get(k)' in js  # filtri solo fra i valori previsti
    assert 'el("span", siteName(p), "sr-name")' in js       # nome del sito come testo
    assert 'el("span", operatorText(p), "sr-op")' in js



# ---------- messa in esercizio (issue #13) ----------

def test_health_reports_last_run_and_countries(client, tmp_path):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["countries"] == 0 and r.json()["last_run"] is None
    (tmp_path / "summary_IT.json").write_text('{"generated_at": "2026-12-16T03:00:00+00:00"}')
    j = client.get("/api/health").json()
    assert (j["status"], j["countries"], j["last_run"], j["database"]) == ("ok", 1, "2026-12-16T03:00:00+00:00", False)
    assert client.get("/api/health").headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path, expected", [
    ("/vendor/maplibre/maplibre-gl.css", "public, max-age=604800"), ("/tiles/basemap.pmtiles", "public, max-age=86400"),
    ("/api/countries", "no-cache"), ("/api/countries/IT/summary", "public, max-age=300"),
    ("/api/status", "no-store"), ("/", "no-cache"), ("/app.js", "no-cache"),
])
def test_cache_headers(path, expected):
    assert api_main.cache_control(path) == expected


def test_interactive_docs_are_off_by_default(client):
    assert client.get("/api/docs").status_code == 404 and client.get("/api/openapi.json").status_code == 404


def test_rate_limit_per_address(client, monkeypatch):
    monkeypatch.setattr(api_main, "_hits", {})
    assert api_main.rate_limited("1.2.3.4", 0.0, limit=2) == 0 and api_main.rate_limited("1.2.3.4", 1.0, limit=2) == 0
    assert api_main.rate_limited("1.2.3.4", 2.0, limit=2) == pytest.approx(58.0)
    assert api_main.rate_limited("5.6.7.8", 2.0, limit=2) == 0                 # un altro indirizzo non è toccato
    assert api_main.rate_limited("1.2.3.4", 61.0, limit=2) == 0                # finestra scaduta
    assert api_main.rate_limited("1.2.3.4", 0.0, limit=0) == 0                 # 0 = nessun limite
    monkeypatch.setattr(api_main, "RATE_LIMIT", 3)
    codes = [client.get("/api/countries").status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    r = client.get("/api/countries")
    assert int(r.headers["retry-after"]) > 0 and r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/health").status_code == 200                        # la salute non è limitata


def test_deployment_files_hold_no_secrets():
    root = WEB.parent
    env = (root / ".env.example").read_text(encoding="utf-8")
    values = [ln.split("=", 1)[1] for ln in env.splitlines() if "=" in ln and not ln.startswith("#")]
    secret_names = ("DC_MONITOR_DB_PASSWORD", "CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET", "ENTSOE_API_TOKEN")
    assert all(f"{n}=\n" in env + "\n" for n in secret_names)                  # nomi senza valori
    assert all(len(v) < 20 for v in values)
    compose = (root / "compose.yaml").read_text(encoding="utf-8")
    assert "${DC_MONITOR_DB_PASSWORD:?" in compose and "5432:5432" not in compose   # base di dati non pubblicata
    assert ".env" in (root / ".dockerignore").read_text(encoding="utf-8")
    docker = (root / "Dockerfile").read_text(encoding="utf-8")
    assert "USER app" in docker and "HEALTHCHECK" in docker and "requirements-dev" not in docker.split("AS test")[0]
