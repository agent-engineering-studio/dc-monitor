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
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from pipeline import export, national
from pipeline import report as pipeline_report
from pipeline import run as pipeline_run

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DC_MONITOR_DATA", ROOT / "data"))

# Paese da caricare all'avvio se i suoi dati mancano. Stringa vuota: nessun caricamento automatico.
AUTOLOAD = os.environ.get("DC_MONITOR_AUTOLOAD", "IT").strip().upper()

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
        runner(country, national.reference_mw(country), data_dir)
        load_status.update(state="pronto")
    except (Exception, SystemExit) as e:  # la pipeline esce con SystemExit sugli argomenti non validi
        load_status.update(state="errore", message=str(e)[:500])


@asynccontextmanager
async def lifespan(app: FastAPI):
    if AUTOLOAD and not (DATA / f"summary_{AUTOLOAD}.json").is_file():
        threading.Thread(target=autoload, args=(AUTOLOAD, DATA), daemon=True).start()
    yield


app = FastAPI(title="dc-monitor", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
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
def countries() -> list[str]:
    return sorted(p.stem.removeprefix("summary_") for p in DATA.glob("summary_??.json"))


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


@app.get("/api/countries/{country}/sites")
def sites(country: str = Country) -> JSONResponse:
    return JSONResponse(_load(f"sites_{country.upper()}.geojson"))


@app.get("/api/countries/{country}/summary")
def summary(country: str = Country) -> JSONResponse:
    return JSONResponse(_load(f"summary_{country.upper()}.json"))


@app.get("/api/countries/{country}/analysis")
def analysis(country: str = Country) -> JSONResponse:
    """Aggregati, sensibilità alle ipotesi, controlli sui valori e confronto con l'esecuzione precedente."""
    return JSONResponse(_load(f"analysis_{country.upper()}.json"))


@app.get("/api/countries/{country}/report")
def report(country: str = Country, lang: str = Query("it", pattern="^(it|en)$")) -> JSONResponse:
    """Report per paese (issue #23). Una bozza non letta da una persona non va indicizzata."""
    rep = _load(f"report_{country.upper()}{'' if lang == 'it' else '.en'}.json")
    public = pipeline_report.is_public(rep)
    headers = {} if public else {"X-Robots-Tag": "noindex, nofollow"}
    return JSONResponse({**rep, "public": public}, headers=headers)


@app.get("/api/countries/{country}/download")
def download(country: str = Country) -> Response:
    """Pacchetto ZIP con CSV, GeoJSON, riepilogo e licenza dei dati."""
    c = country.upper()
    body = export.package(c, _load(f"sites_{c}.geojson"), _load(f"summary_{c}.json"))
    return Response(body, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="dc-monitor_{c}.zip"'})


# I tile vettoriali: un solo file letto dalla pagina a pezzi, con richieste HTTP Range.
app.mount("/tiles", StaticFiles(directory=TILES, check_dir=False), name="tiles")
app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
