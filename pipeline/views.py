"""Immagini Sentinel-2 prima e dopo i lavori, per la scheda del sito (issue #185).

Solo per i siti in cui il controllo dell'edificio ha visto sparire la vegetazione: per gli altri due immagini uguali non
direbbero nulla. Mostrano la superficie, non che cosa c'è nell'edificio né le emissioni, e non cambiano né la stima né lo
stato di verifica. Ogni immagine è un solo giorno sereno, così ha una data vera. Solo `ask` e `draw` usano la rete.
"""
from __future__ import annotations

import math
from datetime import UTC, datetime
from pathlib import Path

import requests

from . import no2_layer, s5p
from .config import VIEWS

PNG = b"\x89PNG"
SETTINGS = {k: VIEWS[k] for k in ("half_m", "px", "gain")}

# 1 dove il suolo si vede: esclude nubi, ombre, neve e pixel difettosi, come sentinel2.EVALSCRIPT. `dataMask` resta a parte:
# un passaggio che copre solo un pezzo del riquadro si riconosce da noDataCount.
CLEAR = """//VERSION=3
function setup() {
  return { input: [{ bands: ["SCL", "dataMask"] }],
           output: [{ id: "clear", bands: 1, sampleType: "FLOAT32" }, { id: "dataMask", bands: 1 }] };
}
function evaluatePixel(s) {
  return { clear: [[0, 1, 3, 8, 9, 10, 11].indexOf(s.SCL) >= 0 ? 0 : 1], dataMask: [s.dataMask] };
}
"""
COLOURS = f"""//VERSION=3
function setup() {{ return {{ input: ["B04", "B03", "B02"], output: {{ bands: 3 }} }}; }}
function evaluatePixel(s) {{ return [s.B04, s.B03, s.B02].map((b) => {VIEWS["gain"]} * b); }}
"""


# ---------- regole (funzioni pure) ----------

def built_since(p: dict) -> str | None:
    return ((p.get("verification") or {}).get("building") or {}).get("built_since")


def eligible(p: dict) -> bool:
    """Siti con un mese di rimozione della vegetazione e un'impronta abbastanza grande da distinguere il cambiamento."""
    return bool(built_since(p)) and (p.get("footprint_m2") or 0) >= VIEWS["min_footprint_m2"]


def seasons(since: str, today: str) -> tuple[int, int] | None:
    """Anni delle due stagioni: l'ultima finita prima del mese dei lavori e l'ultima completa oggi. None se la seconda non
    è successiva ai lavori."""
    first, last = VIEWS["season"]
    y, m = int(since[:4]), int(since[5:7])
    before = y if m > last else y - 1
    after = int(today[:4]) - (int(today[5:7]) <= last)
    return (before, after) if (after, first) > (y, m) else None


def right_side(side: str, day: str, since: str) -> bool:
    """L'immagine è ancora dalla parte giusta dei lavori: il mese in cui iniziano si ricalcola a ogni esecuzione e può spostarsi."""
    first, last = VIEWS["season"]
    works, year = (int(since[:4]), int(since[5:7])), int(day[:4])
    return (year, last) < works if side == "before" else (year, first) > works


def best_day(payload: dict) -> str | None:
    """Il giorno più recente con il riquadro intero e quasi del tutto sereno; None se non ce n'è."""
    if not isinstance(payload.get("data"), list):
        raise ValueError("risposta senza l'elenco dei dati")
    days = []
    for item in payload["data"]:
        if item.get("error"):
            raise ValueError("intervallo in errore")
        s = item["outputs"]["clear"]["bands"]["B0"]["stats"]
        if s["sampleCount"] and not s["noDataCount"] and float(s["mean"]) >= VIEWS["min_clear"]:
            days.append(item["interval"]["from"][:10])
    return max(days, default=None)


def square(lon: float, lat: float) -> list[float]:
    """Riquadro in metri Web Mercator, largo il doppio di `half_m` sul terreno (la proiezione allarga con la latitudine)."""
    x, y = no2_layer.to_mercator(lon, lat)
    h = VIEWS["half_m"] / math.cos(math.radians(lat))
    return [round(v, 1) for v in (x - h, y - h, x + h, y + h)]


def outline(rings: list[list[dict]], box: list[float]) -> list[list[list[int]]]:
    """Contorno del sito in millesimi dell'immagine, dall'angolo in alto a sinistra."""
    x0, y0, x1, y1 = box
    out = []
    for ring in rings:
        pts = [no2_layer.to_mercator(q["lon"], q["lat"]) for q in ring]
        out.append([[round((x - x0) / (x1 - x0) * 1000), round((y1 - y) / (y1 - y0) * 1000)] for x, y in pts])
    return out


def _bounds(box: list[float]) -> dict:
    return {"bbox": box, "properties": {"crs": no2_layer.WEB_MERCATOR}}


def clear_request(box: list[float], year: int) -> dict:
    """Quota serena del riquadro, giorno per giorno, nella stagione dell'anno."""
    first, last = VIEWS["season"]
    step = (box[2] - box[0]) / VIEWS["px"] * 2          # le classi di nube sono a 20 m
    return {
        # nessun filtro sulle nubi dell'intera ripresa: il riquadro può essere sereno anche quando la ripresa non lo è
        "input": {"bounds": _bounds(box), "data": [{"type": "sentinel-2-l2a"}]},
        "aggregation": {
            "timeRange": {"from": f"{year}-{first:02d}-01T00:00:00Z", "to": f"{year}-{last + 1:02d}-01T00:00:00Z"},
            "aggregationInterval": {"of": "P1D"}, "evalscript": CLEAR, "resx": step, "resy": step,
        },
    }


def image_request(box: list[float], day: str) -> dict:
    return {
        "input": {"bounds": _bounds(box), "data": [{"type": "sentinel-2-l2a", "dataFilter": {
            "timeRange": {"from": f"{day}T00:00:00Z", "to": f"{day}T23:59:59Z"}}}]},
        "output": {"width": VIEWS["px"], "height": VIEWS["px"],
                   "responses": [{"identifier": "default", "format": {"type": "image/png"}}]},
        "evalscript": COLOURS,
    }


def file_name(country: str, osm_id: str, day: str) -> str:
    return f"views/{country}_{osm_id}_{day}.png"


# ---------- lettura ----------

def attach(country: str, features: list[dict], rings: dict[str, list], token, previous: dict | None, out_dir: Path,
           today: str | None = None, ask=None, draw=None, log=print) -> dict:
    """Scrive `views` nei siti adatti, e le immagini che mancano. Un'immagine già letta resta finché riquadro e resa sono
    gli stessi; quella recente si rinnova quando finisce una stagione. Una lettura fallita lascia l'immagine di prima."""
    today = today or datetime.now(UTC).date().isoformat()
    ask = ask or (lambda body: s5p.post_statistics(token, body, timeout=60))
    draw = draw or (lambda body: no2_layer.post_process(token, body, timeout=60))
    old = {f["properties"]["id"]: f["properties"].get("views") or {} for f in (previous or {}).get("features", [])}
    n, row = {"sites": 0, "read": 0, "kept": 0, "failed": 0}, 0
    out_dir = Path(out_dir)
    for f in features:
        p = f["properties"]
        years = seasons(built_since(p), today) if eligible(p) else None
        if years is None:
            continue
        i, box = p["id"], square(*f["geometry"]["coordinates"])
        was = old.get(i) or {}
        same = was if was.get("bbox") == box and was.get("settings") == SETTINGS else {}
        v = p["views"] = {"bbox": box, "settings": SETTINGS, "outline": outline(rings.get(i) or [], box)}
        n["sites"] += 1
        for side, year in zip(("before", "after"), years, strict=True):
            had = same.get(side)
            if had and not (right_side(side, had["day"], built_since(p)) and (out_dir / file_name(country, i, had["day"])).is_file()):
                had = None
            v[side] = had
            if had and had["day"][:4] == str(year):
                n["kept"] += 1
                continue
            if token is None or row >= VIEWS["max_failures"]:
                n["failed"] += 1
                continue
            try:
                day = best_day(ask(clear_request(box, year)))
                png = draw(image_request(box, day)) if day else None
                if png is not None and (not png.startswith(PNG) or len(png) > VIEWS["max_bytes"]):
                    raise ValueError(f"immagine non valida o troppo pesante ({len(png)} byte)")
                row = 0
            except (requests.RequestException, RuntimeError, KeyError, ValueError, TypeError, AttributeError) as e:
                row += 1
                day = None
                log(f"Immagini di {i}: {year} non letta ({type(e).__name__}: {str(e)[:120]})")
            if not day:      # servizio fermo o nessun giorno sereno: resta l'immagine di prima, se c'è ed è dalla parte giusta
                n["failed"] += 1
                continue
            path = out_dir / file_name(country, i, day)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(png)
            v[side] = {"day": day, "read_at": today}
            n["read"] += 1
    return {"performed": n["read"] + n["kept"] > 0, **n}
