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

from fastapi import FastAPI, HTTPException
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from pipeline import export
from pipeline import run as pipeline_run
from pipeline.config import NATIONAL_IT_MW

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DC_MONITOR_DATA", ROOT / "data"))

# Paese da caricare all'avvio se i suoi dati mancano. Stringa vuota: nessun caricamento automatico.
AUTOLOAD = os.environ.get("DC_MONITOR_AUTOLOAD", "IT").strip().upper()

# Stato del caricamento automatico: "fermo", "in corso", "pronto" oppure "errore".
load_status = {"state": "fermo", "country": None, "message": ""}


def autoload(country: str, data_dir: Path, runner=pipeline_run.run) -> None:
    """Esegue la pipeline per un paese e registra l'esito. Non solleva eccezioni."""
    load_status.update(state="in corso", country=country, message="")
    try:
        runner(country, NATIONAL_IT_MW.get(country), data_dir)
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
    # Script e stili solo locali; le uniche origini esterne sono le tile OpenStreetMap.
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
                               "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api/docs"):
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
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


@app.get("/api/status")
def status() -> dict:
    return dict(load_status)


@app.get("/api/countries/{country}/sites")
def sites(country: str = Country) -> JSONResponse:
    return JSONResponse(_load(f"sites_{country.upper()}.geojson"))


@app.get("/api/countries/{country}/summary")
def summary(country: str = Country) -> JSONResponse:
    return JSONResponse(_load(f"summary_{country.upper()}.json"))


@app.get("/api/countries/{country}/download")
def download(country: str = Country) -> Response:
    """Pacchetto ZIP con CSV, GeoJSON, riepilogo e licenza dei dati."""
    c = country.upper()
    body = export.package(c, _load(f"sites_{c}.geojson"), _load(f"summary_{c}.json"))
    return Response(body, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="dc-monitor_{c}.zip"'})


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
