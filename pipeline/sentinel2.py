"""Controllo "l'edificio esiste": serie mensile di NDVI Sentinel-2 dentro l'impronta del sito.

NDVI alto significa vegetazione, quindi terreno non costruito. NDVI basso significa
superficie costruita OPPURE suolo nudo: da solo non distingue un edificio finito da
un cantiere o da un piazzale. Per questo il controllo può SMENTIRE un sito
(è ancora un campo), non certificare che il data center sia in funzione.
"""
from __future__ import annotations

import requests

from .s5p import CRS84, STATS_URL

EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B04", "B08", "SCL", "dataMask"] }],
    output: [
      { id: "ndvi", bands: 1, sampleType: "FLOAT32" },
      { id: "dataMask", bands: 1 }
    ]
  };
}
function evaluatePixel(s) {
  // esclude nubi, ombre, neve e pixel difettosi (classi SCL 0, 1, 3, 8, 9, 10, 11)
  var bad = [0, 1, 3, 8, 9, 10, 11].indexOf(s.SCL) >= 0;
  var ndvi = (s.B08 - s.B04) / (s.B08 + s.B04);
  return { ndvi: [ndvi], dataMask: [(s.dataMask === 1 && !bad && isFinite(ndvi)) ? 1 : 0] };
}
"""


def build_request(ring: list[dict], date_from: str, date_to: str) -> dict:
    """NDVI medio mensile sul poligono dell'impronta (anello esterno principale)."""
    return {
        "input": {
            "bounds": {
                "geometry": {"type": "Polygon", "coordinates": [[[p["lon"], p["lat"]] for p in ring]]},
                "properties": {"crs": CRS84},
            },
            "data": [{
                "type": "sentinel-2-l2a",
                "dataFilter": {"mosaickingOrder": "leastCC", "maxCloudCoverage": 60},
            }],
        },
        "aggregation": {
            "timeRange": {"from": f"{date_from}T00:00:00Z", "to": f"{date_to}T00:00:00Z"},
            "aggregationInterval": {"of": "P1M"},
            "evalscript": EVALSCRIPT,
            "resx": 0.0001, "resy": 0.0001,  # gradi, circa i 10 m del pixel Sentinel-2
        },
    }


def parse_response(payload: dict) -> list[dict]:
    out = []
    for item in payload.get("data", []):
        stats = (((item.get("outputs") or {}).get("ndvi") or {}).get("bands") or {}).get("B0", {}).get("stats")
        if not stats or stats.get("sampleCount", 0) == stats.get("noDataCount", 0):
            continue  # mese interamente nuvoloso
        mean = stats.get("mean")
        if isinstance(mean, (int, float)):
            out.append({"month": item["interval"]["from"][:7], "ndvi": mean})
    return out


def site_ndvi_series(token: str, ring: list[dict], date_from: str, date_to: str) -> list[dict]:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json"}
    r = requests.post(STATS_URL, json=build_request(ring, date_from, date_to), headers=headers, timeout=180)
    r.raise_for_status()
    return parse_response(r.json())
