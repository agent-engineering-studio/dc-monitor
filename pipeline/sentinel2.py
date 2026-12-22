"""Controllo "l'edificio esiste": serie mensile di NDVI Sentinel-2 dentro l'impronta del sito.

NDVI alto significa vegetazione, quindi terreno non costruito. NDVI basso significa
superficie costruita OPPURE suolo nudo: da solo non distingue un edificio finito da
un cantiere o da un piazzale. Per questo il controllo può SMENTIRE un sito
(è ancora un campo), non certificare che il data center sia in funzione.

Comportamento del servizio osservato il 22/12/2026 (issue #3): sampleCount conta i pixel del
riquadro, noDataCount anche quelli fuori dal poligono; i pixel del poligono stanno in
geometryPixelCount, alla radice della risposta. Alcuni mesi hanno pochi pixel validi
(10 su 1797 a Noviglio nel gennaio 2026): ogni mese porta quindi la quota di pixel validi,
e la regola che decide quanti bastano sta in verify.Rules. Costo misurato: circa 1,6 unità
di elaborazione per cinque anni su un poligono di 14 ettari, in meno di 3 secondi.
"""
from __future__ import annotations

from .s5p import CRS84, post_statistics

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
    """NDVI medio mensile con la quota di pixel del poligono che erano validi (senza nubi, ombre o neve)."""
    out = []
    for item in payload.get("data", []):
        stats = (((item.get("outputs") or {}).get("ndvi") or {}).get("bands") or {}).get("B0", {}).get("stats")
        if not stats or stats.get("sampleCount", 0) == stats.get("noDataCount", 0):
            continue  # mese interamente nuvoloso
        mean = stats.get("mean")
        if isinstance(mean, (int, float)) and mean == mean:
            valid = stats["sampleCount"] - stats.get("noDataCount", 0)
            total = payload.get("geometryPixelCount") or stats["sampleCount"]
            out.append({"month": item["interval"]["from"][:7], "ndvi": mean, "valid_fraction": round(min(1.0, valid / total), 3)})
    return out


def site_ndvi_series(token, ring: list[dict], date_from: str, date_to: str) -> list[dict]:
    return parse_response(post_statistics(token, build_request(ring, date_from, date_to), timeout=180))
