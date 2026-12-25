"""Livello visivo NO2 Sentinel-5P sulla mappa (issue #7): immagini mensili generate dalla pipeline.

Scelta: la pipeline chiede alla Process API del Copernicus Data Space un'immagine PNG per mese sul riquadro del
paese, con la scala di colore fissata qui, e la scrive in data/no2/. L'API la serve come file statico. Così:
- nessuna credenziale né identificativo di istanza arriva al browser;
- la quota Copernicus si consuma una volta per mese e per paese, non a ogni visitatore;
- se il servizio non risponde, la pagina usa le immagini già scritte; se non ce ne sono, il livello risulta non
  disponibile e il resto della mappa funziona.
L'alternativa, un'istanza WMS creata nella dashboard CDSE con un tramite nell'API, avrebbe richiesto una chiamata al
servizio per ogni riquadro visto da ogni visitatore.

SIGNIFICATO. L'immagine mostra la colonna troposferica di NO2, prodotta soprattutto da traffico, riscaldamento e
industria, con pixel di circa 5 km. Non mostra le emissioni dei data center.

Comportamento osservato il 23/12/2026: un mese sull'Italia (riquadro 6,3-18,8 E, 35,2-47,4 N, 250 × 244 pixel da
0,05°) costa 2,4 unità di elaborazione, richiede circa 40 secondi e restituisce un PNG di circa 85 kB.

La media mensile si calcola nell'evalscript su tutte le orbite del mese con dati validi (mosaicking ORBIT): con il
mosaico predefinito il servizio userebbe una sola acquisizione per mese (vedi s5p.py, comportamento osservato).
"""
from __future__ import annotations

import json
import math
import re
import time
from datetime import UTC, datetime
from pathlib import Path

import requests

from .config import NO2_LAYER

PROCESS_URL = "https://sh.dataspace.copernicus.eu/api/v1/process"
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
ATTRIBUTION = "Contains modified Copernicus Sentinel data {year} processed by Sentinel Hub (Copernicus Data Space Ecosystem)"
ATTRIBUTION_EN = ATTRIBUTION


def evalscript(stops: list[tuple[float, str]]) -> str:
    """Evalscript che fa la media delle orbite valide del mese e la colora con la scala data.

    stops: [(valore in mol/m², "#rrggbb")] in ordine crescente. Pixel senza dati: trasparenti.
    """
    vals = ", ".join(repr(float(v)) for v, _ in stops)
    cols = ", ".join("[" + ", ".join(str(int(c[i:i + 2], 16)) for i in (1, 3, 5)) + "]" for _, c in stops)
    return f"""//VERSION=3
function setup() {{
  return {{
    input: [{{ bands: ["NO2", "dataMask"] }}],
    output: {{ bands: 4, sampleType: "UINT8" }},
    mosaicking: "ORBIT"
  }};
}}
const V = [{vals}];
const C = [{cols}];
function color(x) {{
  if (x <= V[0]) return C[0];
  for (let i = 1; i < V.length; i++) {{
    if (x <= V[i]) {{
      const t = (x - V[i - 1]) / (V[i] - V[i - 1]);
      return [0, 1, 2].map((k) => C[i - 1][k] + t * (C[i][k] - C[i - 1][k]));
    }}
  }}
  return C[C.length - 1];
}}
const A0 = {int(NO2_LAYER["min_alpha"])}, AFROM = {float(NO2_LAYER["alpha_from"])!r}, AFULL = {float(NO2_LAYER["alpha_full_at"])!r};
function alpha(x) {{
  return Math.round(A0 + (255 - A0) * Math.max(0, Math.min(1, (x - AFROM) / (AFULL - AFROM))));
}}
function evaluatePixel(samples) {{
  let sum = 0, n = 0;
  for (const s of samples) {{
    if (s.dataMask === 1 && isFinite(s.NO2)) {{ sum += s.NO2; n++; }}
  }}
  if (n < {int(NO2_LAYER["min_orbits"])}) return [0, 0, 0, 0];
  const x = sum / n, c = color(x);
  return [c[0], c[1], c[2], alpha(x)];
}}
"""


def month_range(month: str) -> tuple[str, str]:
    """Intervallo del mese AAAA-MM, dal primo giorno compreso al primo del mese dopo escluso."""
    y, m = int(month[:4]), int(month[5:7])
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    return f"{y:04d}-{m:02d}-01T00:00:00Z", f"{ny:04d}-{nm:02d}-01T00:00:00Z"


def last_months(today: str, n: int) -> list[str]:
    """Gli n mesi interi prima del mese di `today`, dal più vecchio al più recente."""
    i = int(today[:4]) * 12 + int(today[5:7]) - 1
    return [f"{(j - 1) // 12:04d}-{(j - 1) % 12 + 1:02d}" for j in range(i - n + 1, i + 1)]


WEB_MERCATOR = "http://www.opengis.net/def/crs/EPSG/0/3857"
R_EARTH = 6378137.0


def to_mercator(lon: float, lat: float) -> tuple[float, float]:
    """Gradi in metri Web Mercator (EPSG:3857), la proiezione della mappa."""
    return R_EARTH * math.radians(lon), R_EARTH * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def mercator_bbox(bbox: list[float]) -> list[float]:
    w, s, e, n = bbox
    (x0, y0), (x1, y1) = to_mercator(w, s), to_mercator(e, n)
    return [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)]


def size_px(bbox: list[float], res_deg: float) -> tuple[int, int]:
    """Larghezza dal passo in gradi; altezza in proporzione all'estensione in Mercatore, così i pixel restano quadrati
    sulla mappa. L'immagine si chiede in EPSG:3857: MapLibre la stende fra i quattro angoli in modo lineare in
    Mercatore, e un'immagine a passo costante in latitudine risulterebbe spostata di decine di km a metà altezza."""
    x0, y0, x1, y1 = mercator_bbox(bbox)
    width = max(1, round((bbox[2] - bbox[0]) / res_deg))
    return width, max(1, round(width * (y1 - y0) / (x1 - x0)))


def build_request(bbox: list[float], month: str, stops, res_deg: float, min_qa: int) -> dict:
    """Richiesta alla Process API: PNG RGBA del NO2 medio del mese sul riquadro."""
    t0, t1 = month_range(month)
    width, height = size_px(bbox, res_deg)
    return {
        "input": {
            "bounds": {"bbox": mercator_bbox(bbox), "properties": {"crs": WEB_MERCATOR}},
            # nessun filtro su timeliness: OFFL copre solo da luglio 2022 (vedi s5p.py)
            "data": [{"type": "sentinel-5p-l2", "dataFilter": {"timeRange": {"from": t0, "to": t1}},
                      "processing": {"minQa": min_qa}}],
        },
        "output": {"width": width, "height": height,
                   "responses": [{"identifier": "default", "format": {"type": "image/png"}}]},
        "evalscript": evalscript(stops),
    }


def post_process(token, body: dict, timeout: float = 300, retries: int = 3, post=requests.post, sleep=time.sleep) -> bytes:
    """Invia una richiesta alla Process API e restituisce l'immagine. Ripete su 429 e 5xx."""
    for attempt in range(retries + 1):
        bearer = token() if callable(token) else token
        r = post(PROCESS_URL, json=body, timeout=timeout,
                 headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json", "Accept": "image/png"})
        if r.status_code == 429 or r.status_code >= 500:
            if attempt < retries:
                sleep(float(r.headers.get("Retry-After") or 10 * (attempt + 1)))
                continue
        r.raise_for_status()
        if not r.content.startswith(b"\x89PNG"):
            raise RuntimeError("la Process API non ha restituito un PNG")
        if hasattr(token, "record"):
            token.record(float(r.headers.get("x-processingunits-spent") or 0))
        return r.content
    raise RuntimeError("unreachable")  # pragma: no cover


def country_bbox(regions: dict | None, features: list[dict], pad_deg: float) -> list[float] | None:
    """Riquadro del paese: dai confini delle regioni se ci sono, altrimenti dai siti, con un margine."""
    xs, ys = [], []
    if regions:
        def walk(c):
            if isinstance(c[0], (int, float)):
                xs.append(c[0])
                ys.append(c[1])
            else:
                for x in c:
                    walk(x)
        for f in regions["features"]:
            walk(f["geometry"]["coordinates"])
    else:
        for f in features:
            x, y = f["geometry"]["coordinates"]
            xs.append(x)
            ys.append(y)
    if not xs:
        return None
    return [round(min(xs) - pad_deg, 3), round(min(ys) - pad_deg, 3), round(max(xs) + pad_deg, 3), round(max(ys) + pad_deg, 3)]


def index_path(out_dir: Path, country: str) -> Path:
    return Path(out_dir) / f"no2_{country}.json"


def image_path(out_dir: Path, country: str, month: str) -> Path:
    return Path(out_dir) / "no2" / f"{country}_{month}.png"


def render(token, country: str, bbox: list[float], months: list[str], out_dir: Path, today: str | None = None,
           refresh_months: int = 2, fetch=None) -> dict:
    """Scrive le immagini mancanti e l'indice. Un mese già scritto non si richiede, salvo gli ultimi `refresh_months`
    letti in un mese precedente (Sentinel-5P OFFL arriva con qualche giorno di ritardo). Un mese che fallisce resta
    fuori dall'indice; gli altri restano disponibili. Se è cambiata la resa, le immagini vecchie si sostituiscono solo
    quando le nuove coprono almeno altrettanti mesi: un servizio in difficoltà non deve svuotare la mappa."""
    cfg = NO2_LAYER
    today = today or datetime.now(UTC).date().isoformat()
    fetch = fetch or (lambda body: post_process(token, body))
    old, replaced = {}, None
    ip = index_path(out_dir, country)
    if ip.is_file():
        prev = json.loads(ip.read_text(encoding="utf-8"))
        # immagini riusabili solo se riquadro e resa sono gli stessi: scala, opacità, risoluzione, qualità, orbite
        same = prev.get("bbox") == bbox and prev.get("stops") == [list(s) for s in cfg["stops"]] and all(
            prev.get(k) == cfg[k] for k in ("min_alpha", "alpha_from", "alpha_full_at", "res_deg", "min_qa", "min_orbits"))
        if same:
            old = {m["month"]: m for m in prev["months"]}
        else:
            replaced = prev
    recent = set(months[-refresh_months:]) if refresh_months else set()
    done, failed, written = [], [], {}
    for m in months:
        prev = old.get(m)
        if prev and image_path(out_dir, country, m).is_file() and not (m in recent and prev["read_at"][:7] < today[:7]):
            done.append(prev)
            continue
        try:
            png = fetch(build_request(bbox, m, cfg["stops"], cfg["res_deg"], cfg["min_qa"]))
        except Exception as e:  # un mese che fallisce non ferma gli altri
            failed.append({"month": m, "error": str(e)[:160]})
            if prev and image_path(out_dir, country, m).is_file():
                done.append(prev)      # resta la lettura precedente
            continue
        written[image_path(out_dir, country, m)] = png
        done.append({"month": m, "read_at": today})
    if replaced and len(done) < len(replaced["months"]):
        return {**replaced, "failed": failed}        # restano le immagini e l'indice di prima, coerenti fra loro
    for p, png in written.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(png)
    years = sorted({m["month"][:4] for m in done})
    period = f"{years[0]}-{years[-1]}" if len(years) > 1 else (years[0] if years else "")
    index = {
        "country": country, "bbox": bbox, "months": sorted(done, key=lambda m: m["month"]),
        "stops": [list(s) for s in cfg["stops"]], "unit": "mol/m²", "res_deg": cfg["res_deg"],
        "min_alpha": cfg["min_alpha"], "alpha_from": cfg["alpha_from"], "alpha_full_at": cfg["alpha_full_at"],
        "min_qa": cfg["min_qa"], "min_orbits": cfg["min_orbits"],
        "attribution": ATTRIBUTION.format(year=period), "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "failed": failed,
        "note": "Tropospheric NO2 column, mostly from traffic, heating and industry. It does not show data center emissions.",
    }
    ip.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return index
