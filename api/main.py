"""API di sola lettura sui risultati della pipeline, più la mappa statica.

    uvicorn api.main:app --reload        ->  http://127.0.0.1:8000
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Path as PathParam
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DC_MONITOR_DATA", ROOT / "data"))

app = FastAPI(title="dc-monitor", docs_url="/api/docs", openapi_url="/api/openapi.json")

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


@app.get("/api/countries/{country}/sites")
def sites(country: str = Country) -> JSONResponse:
    return JSONResponse(_load(f"sites_{country.upper()}.geojson"))


@app.get("/api/countries/{country}/summary")
def summary(country: str = Country) -> JSONResponse:
    return JSONResponse(_load(f"summary_{country.upper()}.json"))


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
