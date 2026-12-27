"""Il costruito attorno ai siti che Sentinel-2 non può controllare (issue #183), da due mappe Copernicus già pronte.

Copertura del suolo 2020 e altezza degli edifici 2021, lette dal Copernicus Data Space. Dicono se lì attorno c'era
qualcosa di costruito in quell'anno: non che sia il data center, né quanto emette. Non cambiano né lo stato di
verifica né la stima. Solo `read_layer` usa la rete.
"""
from __future__ import annotations

import math
from datetime import UTC, datetime

import requests

from . import s5p
from .config import BUILT

PRESENT, ABSENT, NOT_COVERED, NOT_READ = "presente", "assente", "non_coperto", "non_letto"
# 1 dove la mappa dice «costruito»; i pixel che la mappa non classifica (254 e 255) non contano come risposta
_VALUE = {"land_cover": ("s.LCM10 === {built_class} ? 1 : 0", "s.dataMask && s.LCM10 < 254 ? 1 : 0"),
          "height": ("s.BBH", "s.dataMask")}


def request(layer: str, lon: float, lat: float, radius_m: float) -> dict:
    """Richiesta alla Statistical API: minimo e massimo dentro un cerchio attorno al punto."""
    c = BUILT["layers"][layer]
    dy = radius_m / 111_320
    dx = dy / math.cos(math.radians(lat))
    ring = [[lon + dx * math.cos(i * math.pi / 8), lat + dy * math.sin(i * math.pi / 8)] for i in range(16)]
    value, mask = (x.replace("{built_class}", str(c.get("built_class"))) for x in _VALUE[layer])
    return {
        "input": {"bounds": {"geometry": {"type": "Polygon", "coordinates": [[*ring, ring[0]]]}, "properties": {"crs": s5p.CRS84}},
                  "data": [{"type": c["collection"]}]},
        "aggregation": {
            "timeRange": {"from": f"{c['year']}-01-01T00:00:00Z", "to": f"{c['year']}-12-31T23:59:59Z"},
            "aggregationInterval": {"of": "P1Y", "lastIntervalBehavior": "SHORTEN"},
            "evalscript": "//VERSION=3\nfunction setup() { return { input: [\"" + c["band"] + "\", \"dataMask\"], output: ["
                          "{ id: \"v\", bands: 1, sampleType: \"FLOAT32\" }, { id: \"dataMask\", bands: 1 }] }; }\n"
                          f"function evaluatePixel(s) {{ return {{ v: [{value}], dataMask: [{mask}] }}; }}",
            "resx": BUILT["res_deg"], "resy": BUILT["res_deg"],
        },
    }


def highest(payload: dict) -> float | None:
    """Valore più alto fra i pixel validi; None se la risposta non ne ha."""
    if not isinstance(payload.get("data"), list):
        raise ValueError("risposta senza l'elenco dei dati")
    out = []
    for item in payload["data"]:
        if item.get("error"):              # un errore dentro una risposta 200 non è «nessun dato»
            raise ValueError("intervallo in errore")
        s = item["outputs"]["v"]["bands"]["B0"]["stats"]
        if s["sampleCount"] > s["noDataCount"]:
            top = float(s["max"])
            if not math.isfinite(top):         # il servizio può scrivere "NaN" come stringa: non è uno zero
                raise ValueError("valore non numerico")
            out.append(top)
    return max(out, default=None)


def classify_land(payload: dict) -> str:
    """Una mappa di tutto il mondo senza pixel validi in quel punto è una lettura mancata, non un'assenza."""
    top = highest(payload)
    return NOT_READ if top is None else PRESENT if top > 0 else ABSENT


def classify_height(near: dict, wide: dict | None) -> str:
    """La mappa delle altezze copre solo alcune città e non distingue «nessun edificio» da «zona non coperta»: se
    attorno al sito non c'è nulla, decide un cerchio più largo (`wide`, None se non serve chiederlo)."""
    if (highest(near) or 0) > 0:
        return PRESENT
    return ABSENT if wide is not None and (highest(wide) or 0) > 0 else NOT_COVERED


def read_layer(token, layer: str, lon: float, lat: float) -> str:
    def ask(radius: float) -> dict:
        return s5p.post_statistics(token, request(layer, lon, lat, radius), timeout=60)
    near = ask(BUILT["radius_m"])
    if layer == "land_cover":
        return classify_land(near)
    return classify_height(near, None if (highest(near) or 0) > 0 else ask(BUILT["coverage_m"]))


def unchecked(p: dict) -> bool:
    """Sito il cui edificio Sentinel-2 non ha potuto controllare."""
    return ((p.get("verification") or {}).get("building") or {}).get("result") == "non_verificabile"


def attach(features: list[dict], token, previous: dict | None = None, read=None, today: str | None = None, log=print) -> dict:
    """Scrive `built` nei siti non controllabili e restituisce i conteggi. Le due mappe sono edizioni fisse: una lettura già
    fatta resta valida finché il sito non si sposta. Dopo alcuni errori di fila su una mappa (`max_failures`) non si insiste."""
    today = today or datetime.now(UTC).date().isoformat()
    before = {f["properties"]["id"]: f for f in (previous or {}).get("features", [])}
    n = {"read": 0, "kept": 0, "failed": 0}
    row = dict.fromkeys(BUILT["layers"], 0)       # errori di fila per mappa: una ferma non ferma l'altra
    for f in features:
        p, xy = f["properties"], f["geometry"]["coordinates"]
        if not unchecked(p):
            continue
        old = before.get(p["id"])
        kept = (old["properties"].get("built") or {}) if old and old["geometry"]["coordinates"] == xy else {}
        p["built"] = {}
        for layer, c in BUILT["layers"].items():
            hit = kept.get(layer) or {}
            if hit.get("year") == c["year"] and hit.get("result") in (PRESENT, ABSENT, NOT_COVERED):
                p["built"][layer] = hit
                n["kept"] += 1
                continue
            result = NOT_READ
            if token is not None and row[layer] < BUILT["max_failures"]:
                try:
                    result = (read or read_layer)(token, layer, *xy)
                    row[layer] = 0
                except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError) as e:
                    row[layer] += 1
                    log(f"Costruito attorno a {p['id']}: {layer} non letto ({type(e).__name__}: {str(e)[:120]})")
            n["failed" if result == NOT_READ else "read"] += 1
            p["built"][layer] = {"result": result, "year": c["year"], "read_at": today if result != NOT_READ else None}
    return {"performed": n["read"] + n["kept"] > 0, **n, "radius_m": BUILT["radius_m"]}


def read_dates(features: list[dict]) -> dict[str, str]:
    """Data dell'ultima lettura per mappa, per l'elenco delle fonti: solo le mappe che hanno dato almeno una risposta."""
    out: dict[str, str] = {}
    for f in features:
        for layer, r in (f["properties"].get("built") or {}).items():
            if r["read_at"]:
                out[layer] = max(out.get(layer, ""), r["read_at"])
    return out
