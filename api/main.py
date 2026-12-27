"""API di sola lettura sui risultati della pipeline, più la mappa statica.

    uvicorn api.main:app --reload        ->  http://127.0.0.1:8000

All'avvio, se mancano i dati del paese indicato in DC_MONITOR_AUTOLOAD (predefinito IT),
l'API esegue la pipeline in un thread: la pagina mostra l'attesa e poi la mappa.
Nessuna richiesta HTTP può far partire una scrittura: il caricamento parte solo all'avvio.
"""
from __future__ import annotations

import json
import os
import threading
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from pipeline import export, national, paths, store, workbook
from pipeline import report as pipeline_report
from pipeline import run as pipeline_run
from pipeline import zone as zone_mod

ROOT = Path(__file__).resolve().parent.parent
DATA = paths.data_dir()



@lru_cache(maxsize=4)
def _regions(country: str) -> dict | None:
    path = pipeline_run.BOUNDARIES / f"regions_{country}.geojson"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


# Zona dell'installazione (issue #115): un riquadro di coordinate, oppure None per tutta la nazione. Un valore
# sbagliato ferma l'avvio: una mappa vuota sembrerebbe un territorio senza data center.
try:
    COUNTRY = zone_mod.country_from_env()
    ZONE = zone_mod.from_env()
    zone_mod.check(ZONE, _regions(ZONE.country) if ZONE else None)
except zone_mod.ZoneError as e:
    raise SystemExit(f"Zona non valida. {e}") from None
# Paese da caricare all'avvio se i suoi dati mancano: DC_MONITOR_COUNTRY se c'è, altrimenti DC_MONITOR_AUTOLOAD.
# DC_MONITOR_AUTOLOAD impostata e vuota: nessun caricamento automatico.
AUTOLOAD = os.environ.get("DC_MONITOR_AUTOLOAD", COUNTRY).strip().upper()
if AUTOLOAD and os.environ.get(zone_mod.COUNTRY_ENV, "").strip():
    AUTOLOAD = COUNTRY


def only_zone(request: Request) -> None:
    """Con una zona fissata si serve solo il suo paese, e nessuna vista mondiale."""
    country = request.path_params.get("country")
    if ZONE and ((country and country.upper() != ZONE.country) or request.url.path.startswith("/api/world/")):
        raise HTTPException(404, "Fuori dalla zona di questa installazione")

# Sfondo della mappa (issue #11): "pmtiles" usa il file di tile vettoriali servito in proprio,
# "osm" i tile pubblici di tile.openstreetmap.org (solo sviluppo: la loro politica d'uso esclude un
# sito con traffico), "auto" sceglie pmtiles se il file esiste.
BASEMAP = os.environ.get("DC_MONITOR_BASEMAP", "auto").strip().lower()
TILES = DATA / "tiles"
PMTILES_FILE = "basemap.pmtiles"
OSM_TILES = "https://tile.openstreetmap.org"


def basemap_mode() -> str:
    if BASEMAP in ("pmtiles", "osm"):
        return BASEMAP
    return "pmtiles" if (TILES / PMTILES_FILE).is_file() else "osm"


def content_security_policy(mode: str) -> str:
    """Script, stili, worker e dati solo dalla stessa origine. In modalità osm si aggiunge l'origine dei tile."""
    img = "'self' data: blob:" + (f" {OSM_TILES}" if mode == "osm" else "")
    connect = "'self'" + (f" {OSM_TILES}" if mode == "osm" else "")
    return (f"default-src 'self'; script-src 'self'; worker-src 'self'; img-src {img}; connect-src {connect}; "
            "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")


# Stato del caricamento automatico: "fermo", "in corso", "pronto" oppure "errore".
load_status = {"state": "fermo", "country": None, "message": ""}


def autoload(country: str, data_dir: Path, runner=pipeline_run.run) -> None:
    """Esegue la pipeline per un paese e registra l'esito. Non solleva eccezioni."""
    load_status.update(state="in corso", country=country, message="")
    try:
        # anche con il database si scrivono i file: lo scarico, l'analisi e il report li leggono
        runner(country, national.reference_mw(country), data_dir, export_files=True)
        load_status.update(state="pronto")
    except (Exception, SystemExit) as e:  # la pipeline esce con SystemExit sugli argomenti non validi
        load_status.update(state="errore", message=str(e)[:500])


@asynccontextmanager
async def lifespan(app: FastAPI):
    global POOL
    url = store.dsn_from_env()                 # la stringa di connessione arriva solo dall'ambiente (issue #10)
    if url:
        import asyncpg
        POOL = await asyncpg.create_pool(url, min_size=1, max_size=4)
        async with POOL.acquire() as conn:
            await store.migrate(conn)
            have = await store.latest_run(conn, AUTOLOAD) if AUTOLOAD else True
    else:
        have = (DATA / f"summary_{AUTOLOAD}.json").is_file()
    if AUTOLOAD and not have:
        threading.Thread(target=autoload, args=(AUTOLOAD, DATA), daemon=True).start()
    yield
    if POOL is not None:
        await POOL.close()
        POOL = None


POOL = None      # connessioni a PostGIS, solo se DC_MONITOR_DATABASE_URL è impostata
NO_DB = "Storico disponibile solo con il database PostGIS (DC_MONITOR_DATABASE_URL)"

# Documentazione interattiva dell'API: spenta di default, in produzione resta spenta (issue #13).
API_DOCS = os.environ.get("DC_MONITOR_API_DOCS", "").strip() == "1"
app = FastAPI(title="dc-monitor", docs_url="/api/docs" if API_DOCS else None,
              openapi_url="/api/openapi.json" if API_DOCS else None, redoc_url=None, lifespan=lifespan,
              dependencies=[Depends(only_zone)])

# Limite di richieste per indirizzo sulle API (issue #13): finestra di un minuto, in memoria. Con più processi
# dell'API il limite vale per processo. L'indirizzo è quello passato dal proxy (--proxy-headers in uvicorn).
RATE_LIMIT = int(os.environ.get("DC_MONITOR_RATE_LIMIT", "300") or 0)
_hits: dict[str, list[float]] = {}


def rate_limited(ip: str, now: float, limit: int = None, window: float = 60.0) -> float:
    """Secondi da attendere se l'indirizzo ha superato il limite nella finestra, altrimenti 0. Registra la richiesta."""
    limit = RATE_LIMIT if limit is None else limit
    if limit <= 0:
        return 0.0
    hits = [t for t in _hits.get(ip, []) if now - t < window]
    if len(hits) >= limit:
        _hits[ip] = hits
        return window - (now - hits[0])
    hits.append(now)
    _hits[ip] = hits
    if len(_hits) > 50_000:                      # memoria limitata: si scordano gli indirizzi più vecchi
        for k in list(_hits)[:25_000]:
            del _hits[k]
    return 0.0


def cache_control(path: str) -> str:
    """Intestazioni di cache: librerie e tile a lungo, dati per pochi minuti, pagine sempre riconvalidate."""
    if path.startswith("/vendor/"):
        return "public, max-age=604800"
    if path.startswith("/tiles/"):
        return "public, max-age=86400"
    if path.startswith("/api/health") or path.startswith("/api/status"):
        return "no-store"
    if path == "/api/countries":     # durante il primo caricamento è vuoto: la pagina lo rilegge appena finisce
        return "no-cache"
    if path.startswith("/api/"):
        return "public, max-age=300"
    return "no-cache"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


@app.middleware("http")
async def security_headers(request, call_next):
    path = request.url.path
    if path.startswith("/api/") and not path.startswith("/api/health"):
        wait = rate_limited(request.client.host if request.client else "?", time.monotonic())
        if wait:
            return JSONResponse({"detail": "Troppe richieste: riprova fra poco"}, status_code=429,
                                headers={"Retry-After": str(int(wait) + 1), **SECURITY_HEADERS})
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", cache_control(path))
    if not request.url.path.startswith("/api/docs"):
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        response.headers.setdefault("Content-Security-Policy", content_security_policy(basemap_mode()))
    return response


def _load(name: str) -> dict:
    path = DATA / name
    if not path.is_file():
        raise HTTPException(404, "Dati non ancora generati per questo paese: esegui la pipeline")
    return json.loads(path.read_text(encoding="utf-8"))


# Il vincolo sul parametro impedisce qualsiasi percorso arbitrario sul filesystem.
Country = PathParam(pattern=r"^[A-Za-z]{2}$", description="ISO 3166-1 alpha-2")


@app.get("/api/countries")
async def countries() -> list[str]:
    if POOL is not None:
        async with POOL.acquire() as conn:
            found = await store.countries(conn)
    else:
        found = sorted(p.stem.removeprefix("summary_") for p in DATA.glob("summary_??.json"))
    return [c for c in found if not ZONE or c == ZONE.country]


@app.get("/api/health")
async def health() -> JSONResponse:
    """Salute del servizio (issue #13): data dell'ultima esecuzione e numero di paesi disponibili."""
    try:
        if POOL is not None:
            async with POOL.acquire() as conn:
                row = await conn.fetchrow("SELECT count(DISTINCT country) AS n, max(generated_at) AS last FROM run")
            n, last = row["n"], row["last"].isoformat() if row["last"] else None
        else:
            files = list(DATA.glob("summary_??.json"))
            n = len(files)
            last = max((json.loads(f.read_text(encoding="utf-8")).get("generated_at") for f in files), default=None)
    except Exception as e:                       # database irraggiungibile: il servizio non è sano
        return JSONResponse({"status": "errore", "detail": type(e).__name__}, status_code=503)
    return JSONResponse({"status": "ok", "database": POOL is not None, "countries": n, "last_run": last,
                         "loading": load_status.get("state")})


@app.get("/api/config")
def config() -> dict:
    """Configurazione che serve alla pagina: quale sfondo usare."""
    mode = basemap_mode()
    return {"basemap": mode, "pmtiles_url": f"/tiles/{PMTILES_FILE}" if mode == "pmtiles" else None}


@app.get("/api/status")
def status() -> dict:
    return dict(load_status)


@app.get("/api/world/summary")
def world_summary() -> JSONResponse:
    """Riepilogo dei paesi elaborati con run_all (issue #9): non è un totale mondiale completo."""
    return JSONResponse(_load("summary_WORLD.json"))


@app.get("/api/world/sites")
def world_sites() -> JSONResponse:
    return JSONResponse(_load("sites_WORLD.geojson"))


async def _latest(country: str):
    async with POOL.acquire() as conn:
        r = await store.latest_run(conn, country.upper())
        if r is None:
            raise HTTPException(404, "Dati non ancora generati per questo paese: esegui la pipeline")
        return r, await store.run_sites(conn, r["id"])


async def _national(country: str) -> tuple[dict, dict]:
    """Siti e riepilogo di tutto il paese, prima di applicare la zona."""
    if POOL is not None:
        r, fc = await _latest(country)
        s = json.loads(r["summary"])
        return {**fc, "sources": s["sources"]}, {**s, "run_id": r["id"]}
    return _load(f"sites_{country.upper()}.geojson"), _load(f"summary_{country.upper()}.json")


@app.get("/api/countries/{country}/sites")
async def sites(country: str = Country) -> JSONResponse:
    fc, _ = await _national(country)
    return JSONResponse(zone_mod.collection(fc, ZONE) if ZONE else fc)


@app.get("/api/countries/{country}/summary")
async def summary(country: str = Country) -> JSONResponse:
    fc, s = await _national(country)
    return JSONResponse(zone_mod.summary(s, fc["features"], ZONE, _regions(ZONE.country)) if ZONE else s)


async def _known_in_zone(osm_id: str) -> None:
    """Con una zona fissata, un sito fuori dal riquadro è sconosciuto."""
    if ZONE:
        fc, _ = await _national(ZONE.country)
        if not any(f["properties"]["id"] == osm_id for f in zone_mod.collection(fc, ZONE)["features"]):
            raise HTTPException(404, "Sito sconosciuto")


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _published_history(country: str) -> dict:
    """Storico delle istantanee pubblicate (issue #85), scritto da pipeline/publish.py."""
    path = DATA / f"history_{country}.json"
    if not path.is_file():
        raise HTTPException(404, NO_DB)
    return _read_json(path)


@app.get("/api/countries/{country}/history")
async def country_history(country: str = Country) -> list[dict]:
    """Storico del totale del paese, un elemento per esecuzione (issue #10). Senza archivio, le istantanee pubblicate."""
    if ZONE:            # le esecuzioni passate conservano solo il totale nazionale
        raise HTTPException(404, "Storico del totale non disponibile per una zona")
    if POOL is None:
        return _published_history(country.upper())["runs"]
    async with POOL.acquire() as conn:
        return await store.country_history(conn, country.upper())


@app.get("/api/sites/{osm_id}/history")
async def site_history(osm_id: str = PathParam(pattern=r"^[nwrx][0-9]{1,15}$")) -> list[dict]:
    """Storico di un sito: stima con forbice, affidabilità e stato di verifica a ogni esecuzione."""
    await _known_in_zone(osm_id)
    if POOL is None:
        files = sorted(DATA.glob("history_??.json"))
        if not files:
            raise HTTPException(404, NO_DB)
        rows = next((h["sites"][osm_id] for h in map(_read_json, files) if osm_id in h["sites"]), None)
    else:
        async with POOL.acquire() as conn:
            rows = await store.site_history(conn, osm_id)
    if not rows:
        raise HTTPException(404, "Sito sconosciuto")
    return rows


def parse_bbox(bbox: str) -> tuple[float, float, float, float]:
    try:
        return zone_mod.parse_bbox(bbox)
    except ValueError as e:
        raise HTTPException(422, f"bbox: {e}") from None


@app.get("/api/sites")
async def sites_in_bbox(bbox: str = Query(..., max_length=100), limit: int = Query(5000, ge=1, le=20000)) -> JSONResponse:
    """Siti dell'ultima esecuzione di ogni paese dentro un riquadro, per la mappa mondiale (issue #10)."""
    w, s_, e, n = parse_bbox(bbox)
    if ZONE:            # solo la parte comune con la zona
        zw, zs, ze, zn = ZONE.bbox
        w, s_, e, n = max(w, zw), max(s_, zs), min(e, ze), min(n, zn)
        fc, _ = await _national(ZONE.country)
        feats = [f for f in fc["features"] if w <= f["geometry"]["coordinates"][0] <= e and s_ <= f["geometry"]["coordinates"][1] <= n]
        feats.sort(key=lambda x: -x["properties"]["tco2_y"]["central"])
        return JSONResponse({"type": "FeatureCollection", "features": feats[:limit]})
    if POOL is not None:
        async with POOL.acquire() as conn:
            return JSONResponse(await store.sites_in_bbox(conn, w, s_, e, n, limit))
    feats = []
    for f in sorted(DATA.glob("sites_??.geojson")):
        for x in json.loads(f.read_text(encoding="utf-8"))["features"]:
            lon, lat = x["geometry"]["coordinates"]
            if w <= lon <= e and s_ <= lat <= n:
                feats.append(x)
    feats.sort(key=lambda x: -x["properties"]["tco2_y"]["central"])
    return JSONResponse({"type": "FeatureCollection", "features": feats[:limit]})


@app.get("/api/countries/{country}/analysis")
async def analysis(country: str = Country) -> JSONResponse:
    """Aggregati, sensibilità alle ipotesi, controlli sui valori e confronto con l'esecuzione precedente."""
    an = _load(f"analysis_{country.upper()}.json")
    if ZONE:
        fc, s = await _national(country)
        an = zone_mod.analyse(an, s, fc["features"], ZONE, _regions(ZONE.country))
    return JSONResponse(an)


@app.get("/api/countries/{country}/report")
def report(country: str = Country, lang: str = Query("it", pattern="^(it|en)$")) -> JSONResponse:
    """Report per paese (issue #23). Una bozza non letta da una persona non va indicizzata."""
    if ZONE:            # il report approvato racconta i numeri nazionali, non quelli della zona
        raise HTTPException(404, "Report non disponibile per una zona")
    rep = _load(f"report_{country.upper()}{'' if lang == 'it' else '.en'}.json")
    public = pipeline_report.is_public(rep)
    headers = {} if public else {"X-Robots-Tag": "noindex, nofollow"}
    return JSONResponse({**rep, "public": public}, headers=headers)


@app.get("/api/countries/{country}/download")
def download(country: str = Country) -> Response:
    """Pacchetto ZIP con CSV, GeoJSON, riepilogo e licenza dei dati."""
    c = country.upper()
    fc, s = _load(f"sites_{c}.geojson"), _load(f"summary_{c}.json")
    if ZONE:
        fc, s = zone_mod.collection(fc, ZONE), zone_mod.summary(s, fc["features"], ZONE, _regions(c))
    body = export.package(c, fc, s)
    return Response(body, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="dc-monitor_{c}.zip"'})


@app.get("/api/countries/{country}/regions/{code}/excel")
def region_workbook(country: str = Country, code: str = PathParam(pattern=r"^[A-Z]{2}-[A-Z0-9]{1,3}$"),
                    lang: str = Query("it", pattern="^(it|en)$")) -> Response:
    """File Excel con i siti di una regione e tutti i dati noti (issue #129)."""
    c = country.upper()
    fc, s = _load(f"sites_{c}.geojson"), _load(f"summary_{c}.json")
    if ZONE:
        fc, s = zone_mod.collection(fc, ZONE), zone_mod.summary(s, fc["features"], ZONE, _regions(c))
    name = workbook.areas(fc).get(code)
    if name is None:
        raise HTTPException(404, "Nessun sito in questa regione")
    return Response(workbook.workbook(code, fc, s, lang),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{workbook.file_name(code, name)}"'})


@app.get("/api/countries/{country}/verification")
def verification_bundle(country: str = Country) -> JSONResponse:
    """Pacchetto dei risultati della verifica Copernicus (issue #56), scritto da chi ha eseguito la verifica in proprio.

    Le installazioni senza credenziali lo leggono indicando DC_MONITOR_VERIFICATION_URL, per esempio
    https://questo-sito/api/countries/{country}/verification. Contiene osservazioni, non verdetti.
    """
    if ZONE:            # serve ad altre installazioni, che calcolano su tutto il paese: a metà le ingannerebbe
        raise HTTPException(404, "Pacchetto della verifica non disponibile per una zona")
    return JSONResponse(_load(f"verification_{country.upper()}.json"))


_OBS_CACHE: dict[str, tuple[float, dict]] = {}


def _observations(country: str) -> dict:
    """Serie per sito di un paese, rilette solo quando il file cambia: la scheda le chiede a ogni apertura."""
    path = DATA / f"observations_{country}.json"
    if not path.is_file():
        raise HTTPException(404, "Nessuna osservazione satellitare per questo paese: verifica non eseguita")
    mtime = path.stat().st_mtime
    hit = _OBS_CACHE.get(country)
    if hit is None or hit[0] != mtime:
        hit = (mtime, json.loads(path.read_text(encoding="utf-8")))
        _OBS_CACHE[country] = hit
    return hit[1]


@app.get("/api/countries/{country}/sites/{osm_id}/observations")
async def site_observations(country: str = Country, osm_id: str = PathParam(pattern=r"^[nwrx][0-9]{1,15}$")) -> JSONResponse:
    """Serie mensili di un sito per i grafici della scheda (issue #57): NDVI Sentinel-2 e rapporto NO2 sito/sfondo
    Sentinel-5P, con le soglie e le finestre usate dalle regole. Sono osservazioni attorno al sito, non misure delle
    emissioni. Un sito senza osservazioni risponde con serie vuote."""
    await _known_in_zone(osm_id)
    obs = _observations(country.upper())
    site = obs["sites"].get(osm_id) or {"ndvi": [], "no2_ratio": [], "last_month": None}
    return JSONResponse({"country": obs["country"], "period": obs["period"], "osm_id": osm_id, **site})


@app.get("/api/countries/{country}/sites/{osm_id}/views/{day}.png")
async def site_view(country: str = Country, osm_id: str = PathParam(pattern=r"^[nwrx][0-9]{1,15}$"),
                    day: str = PathParam(pattern=r"^\d{4}-\d{2}-\d{2}$")) -> FileResponse:
    """Immagine Sentinel-2 del sito in un giorno (issue #185), scritta dalla pipeline: il browser non parla con Copernicus."""
    await _known_in_zone(osm_id)
    path = DATA / "views" / f"{country.upper()}_{osm_id}_{day}.png"
    if not path.is_file():
        raise HTTPException(404, "Immagine non disponibile per questo sito e questo giorno")
    return FileResponse(path, media_type="image/png")


@app.get("/api/countries/{country}/no2")
def no2_index(country: str = Country) -> JSONResponse:
    """Indice del livello visivo NO2 (issue #7): mesi disponibili, riquadro, scala di colore, attribuzione.

    Le immagini le scrive la pipeline con --no2-layer; il browser non parla mai con Copernicus. Senza immagini la
    risposta è 404 e la pagina mostra il livello come non disponibile.
    """
    return JSONResponse(_load(f"no2_{country.upper()}.json"))


@app.get("/api/countries/{country}/no2/{month}.png")
def no2_image(country: str = Country, month: str = PathParam(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")) -> FileResponse:
    """Immagine mensile del livello NO2. Paese e mese sono validati: nessun percorso arbitrario."""
    path = DATA / "no2" / f"{country.upper()}_{month}.png"
    if not path.is_file():
        raise HTTPException(404, "Immagine NO2 non disponibile per questo mese")
    return FileResponse(path, media_type="image/png")


@app.get("/api/countries/{country}/personal/zonal")
def personal_zonal(country: str = Country) -> JSONResponse:
    """Modalità personale (issue #73): intensità per zona da dati ENTSO-E/Terna, solo per chi l'ha calcolata in locale.

    Non è un dato pubblicabile: un'istanza pubblica imposta DC_MONITOR_PUBLIC_INSTANCE=1 e la rotta risponde sempre 404.
    """
    path = DATA / "personal" / f"zonal_{country.upper()}.json"
    if os.environ.get("DC_MONITOR_PUBLIC_INSTANCE", "").strip() == "1" or not path.is_file():
        raise HTTPException(404, "Nessun dato personale")
    return JSONResponse(json.loads(path.read_text(encoding="utf-8")),
                        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow"})


# I tile vettoriali: un solo file letto dalla pagina a pezzi, con richieste HTTP Range.
app.mount("/tiles", StaticFiles(directory=TILES, check_dir=False), name="tiles")
app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
