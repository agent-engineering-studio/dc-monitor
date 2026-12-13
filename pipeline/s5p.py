"""Livello "osservato": NO2 troposferico Sentinel-5P attorno a ogni sito.

Usa la Statistical API di Sentinel Hub sul Copernicus Data Space Ecosystem.
Servono credenziali OAuth gratuite (dashboard CDSE -> User settings -> OAuth clients):
    export CDSE_CLIENT_ID=...  CDSE_CLIENT_SECRET=...

ATTENZIONE SUL SIGNIFICATO. Un pixel TROPOMI copre circa 3,5 × 5,5 km: il valore
attorno a un data center include traffico, industrie e città vicine. L'indicatore
calcolato qui (rapporto sito / sfondo) segnala i siti da approfondire, ad esempio
quelli con generazione a gas in loco. NON è una misura delle emissioni del sito.
"""
from __future__ import annotations

import os

import requests

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"  # noqa: S105 indirizzo del servizio, non una password
STATS_URL = "https://sh.dataspace.copernicus.eu/statistics/v1"
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"

EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: [{ bands: ["NO2", "dataMask"] }],
    output: [
      { id: "no2", bands: 1, sampleType: "FLOAT32" },
      { id: "dataMask", bands: 1 }
    ]
  };
}
function evaluatePixel(s) {
  return { no2: [s.NO2], dataMask: [s.dataMask] };
}
"""


def get_token(client_id: str | None = None, client_secret: str | None = None) -> str:
    client_id = client_id or os.environ.get("CDSE_CLIENT_ID")
    client_secret = client_secret or os.environ.get("CDSE_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise RuntimeError("Imposta CDSE_CLIENT_ID e CDSE_CLIENT_SECRET (client OAuth del Copernicus Data Space)")
    r = requests.post(TOKEN_URL, data={
        "grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret,
    }, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def build_request(lat: float, lon: float, half_deg: float, date_from: str, date_to: str, min_qa: int = 75) -> dict:
    """Richiesta di media mensile NO2 (mol/m²) su un riquadro centrato sul sito."""
    return {
        "input": {
            "bounds": {
                "bbox": [lon - half_deg, lat - half_deg, lon + half_deg, lat + half_deg],
                "properties": {"crs": CRS84},
            },
            "data": [{
                "type": "sentinel-5p-l2",
                "dataFilter": {"timeliness": "OFFL"},
                "processing": {"minQa": min_qa},
            }],
        },
        "aggregation": {
            "timeRange": {"from": f"{date_from}T00:00:00Z", "to": f"{date_to}T00:00:00Z"},
            "aggregationInterval": {"of": "P1M"},
            "evalscript": EVALSCRIPT,
            "resx": 0.05, "resy": 0.05,  # gradi, circa la dimensione di un pixel TROPOMI
        },
    }


def parse_response(payload: dict) -> list[dict]:
    out = []
    for item in payload.get("data", []):
        stats = (((item.get("outputs") or {}).get("no2") or {}).get("bands") or {}).get("B0", {}).get("stats")
        if not stats or stats.get("sampleCount", 0) == stats.get("noDataCount", 0):
            continue  # mese senza osservazioni valide (nubi, qualità insufficiente)
        mean = stats.get("mean")
        if isinstance(mean, (int, float)):
            out.append({"month": item["interval"]["from"][:7], "no2_mol_m2": mean})
    return out


def site_series(token: str, lat: float, lon: float, date_from: str, date_to: str,
                site_half_deg: float = 0.05, background_half_deg: float = 0.5) -> dict:
    """Serie mensile sul sito e sullo sfondo regionale, più il loro rapporto medio."""
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}

    def call(half: float) -> list[dict]:
        r = requests.post(STATS_URL, json=build_request(lat, lon, half, date_from, date_to), headers=headers, timeout=120)
        r.raise_for_status()
        return parse_response(r.json())

    site, bg = call(site_half_deg), {m["month"]: m["no2_mol_m2"] for m in call(background_half_deg)}
    ratios = [m["no2_mol_m2"] / bg[m["month"]] for m in site if bg.get(m["month"], 0) > 0]
    return {
        "series": [{**m, "background_mol_m2": bg.get(m["month"])} for m in site],
        "site_over_background": round(sum(ratios) / len(ratios), 3) if ratios else None,
        "months": len(ratios),
    }
