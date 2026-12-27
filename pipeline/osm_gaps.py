"""Che cosa manca su OpenStreetMap per ogni sito, e quali edifici già disegnati potrebbero essere il suo (issue #183).

Sono proposte per chi mappa: la stima non le legge e nessuna funzione scrive su OpenStreetMap. Il file delle attività
si carica a mano su MapRoulette, dove una persona controlla e corregge un sito alla volta.
"""
from __future__ import annotations

from . import osm
from .config import OSM_GAPS

ITEMS = ("outline", "name", "operator", "levels")
TEXTS = {"it": {"outline": "contorno dell'edificio", "name": "nome (name)", "operator": "gestore (operator)",
                "levels": "numero di piani (building:levels)"},
         "en": {"outline": "building outline", "name": "name (name)", "operator": "operator (operator)",
                "levels": "number of floors (building:levels)"}}
HOW = {"it": "Su OpenStreetMap mancano: {items}. Aggiungi solo ciò che vedi sulle immagini aeree dell'editor, sul posto o in "
             "una fonte con licenza compatibile. Non copiare da altre mappe e non inventare: se non lo sai, salta.",
       "en": "Missing on OpenStreetMap: {items}. Add only what you see in the editor's aerial imagery, on site or in a source "
             "with a compatible licence. Do not copy from other maps and do not guess: if you do not know, skip it."}
MAYBE = {"it": " Edifici già disegnati da controllare: {list}. La vicinanza non prova che siano il data center.",
         "en": " Outlines already drawn, to be checked: {list}. Being close does not prove they are the data centre."}


def query(points: list[tuple[float, float]], timeout_s: int = 90) -> str:
    """Edifici che contengono i punti (lon, lat) o che stanno entro la distanza."""
    r = OSM_GAPS["nearby_m"]
    return f"[out:json][timeout:{timeout_s}];(" + "".join(
        f'{t}["building"](around:{r:g},{lat:.7f},{lon:.7f});' for lon, lat in points for t in ("way", "relation")) + ");out tags geom;"


def _outline(e: dict) -> osm.Site | None:
    tags = e.get("tags") or {}
    if tags.get("building") in (None, "no") or e.get("type") not in ("way", "relation"):
        return None
    ways = [m for m in e.get("members", []) if m.get("type") == "way" and m.get("geometry")]
    outer = [e.get("geometry") or []] if e["type"] == "way" else osm._stitch([m["geometry"] for m in ways if m.get("role") != "inner"])
    inner = [] if e["type"] == "way" else osm._stitch([m["geometry"] for m in ways if m.get("role") == "inner"])
    return osm._make_site(f'{e["type"][0]}{e["id"]}', tags, outer=outer, inner=inner)


def candidates(payload: dict, lon: float, lat: float) -> list[dict]:
    """Edifici disegnati attorno a un punto: prima quelli che lo contengono, poi dal più vicino."""
    out = []
    for s in filter(None, map(_outline, payload["elements"])):
        contains = any(osm._contains(r, lat, lon) for r in s.rings)
        d = 0.0 if contains else osm.distance_between_m([[{"lat": lat, "lon": lon}]], s.rings)
        if d <= OSM_GAPS["nearby_m"]:
            out.append({"osm_id": s.osm_id, "contains": contains, "distance_m": round(d), "area_m2": round(s.footprint_m2),
                        "levels": s.levels})
    return sorted(out, key=lambda c: (not c["contains"], c["distance_m"], c["osm_id"]))


def missing(p: dict) -> list[str]:
    """Voci che su OpenStreetMap non ci sono. I generatori non si elencano: può essere vero che non ci siano. I piani non
    si chiedono per il perimetro di un campus, dove l'etichetta non va, né se l'edificio che contiene il punto li ha."""
    drawn = any(c["contains"] and c["levels"] for c in p.get("osm_candidates") or [])
    no = {"outline": p["kind"] == "point", "name": not p.get("name"), "operator": not p.get("operator"),
          "levels": p["kind"] != "campus" and not p.get("levels") and not drawn}
    return [k for k in ITEMS if no[k]]


def attach(features: list[dict], live: bool, fetch=osm.fetch_query, log=print) -> dict:
    """Scrive `osm_candidates` nei punti e `osm_missing` in tutti i siti. Se Overpass non risponde `osm_candidates` non c'è:
    «non letto» è diverso da «nessun edificio», che è un elenco vuoto."""
    points = [f for f in features if f["properties"]["kind"] == "point"]
    read = failed = 0
    for i in range(0, len(points) if live else 0, OSM_GAPS["batch"]):
        part = points[i:i + OSM_GAPS["batch"]]
        try:
            payload = fetch(query([tuple(f["geometry"]["coordinates"]) for f in part]))
        except osm.OverpassError as e:
            failed += len(part)
            log(f"Edifici attorno ai punti: non letti per {len(part)} siti ({str(e)[:120]})")
            continue
        read += len(part)
        for f in part:
            f["properties"]["osm_candidates"] = candidates(payload, *f["geometry"]["coordinates"])
    for f in features:
        f["properties"]["osm_missing"] = missing(f["properties"])
    return {"performed": read > 0, "read": read, "failed": failed, "nearby_m": OSM_GAPS["nearby_m"],
            "missing": {k: sum(k in f["properties"]["osm_missing"] for f in features) for k in ITEMS}}


def url(osm_id: str) -> str:
    kind = {"n": "node", "w": "way", "r": "relation"}[osm_id[0]]
    return f"https://www.openstreetmap.org/{kind}/{osm_id[1:]}"


def tasks(country: str, features: list[dict], generated_at: str, license_: dict) -> dict:
    """Un'attività per ogni sito con qualcosa che manca. Dentro ci sono solo dati di OpenStreetMap: un valore dichiarato o
    citato da un'altra fonte non ci va, perché chi mappa deve controllare da sé fonte e licenza."""
    out = []
    for f in features:
        p = f["properties"]
        if not p.get("osm_missing") or p["id"][0] not in "nwr":      # senza identificativo OSM non c'è un oggetto da aprire
            continue
        near = [url(c["osm_id"]) for c in (p.get("osm_candidates") or [])[:OSM_GAPS["task_candidates"]]]
        text = {lang: HOW[lang].format(items=", ".join(TEXTS[lang][k] for k in p["osm_missing"]))
                + (MAYBE[lang].format(list=", ".join(near)) if near else "") for lang in ("it", "en")}
        out.append({"type": "Feature", "geometry": f["geometry"], "properties": {
            "@id": url(p["id"]).split(".org/")[1], "osm_url": url(p["id"]), "missing": p["osm_missing"], "candidates": near,
            "instructions": text["it"], "instructions_en": text["en"]}})
    return {"type": "FeatureCollection", "country": country, "generated_at": generated_at, "license": license_, "features": out}
