"""Che cosa manca su OpenStreetMap per ogni sito, e quali edifici già disegnati potrebbero essere il suo (issue #183).

Sono proposte per chi mappa: la stima non le legge e questo modulo non scrive su OpenStreetMap.
Il solo che scrive è osm_bot.py. Il file delle attività
si carica a mano su MapRoulette, dove una persona controlla e corregge un sito alla volta.
"""
from __future__ import annotations

import requests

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
MAYBE = {"it": " Prima di disegnare controlla gli edifici che ci sono già: {list}. Se uno è il data center, sposta lì le etichette e togli "
               "il punto. La vicinanza da sola non lo prova.",
         "en": " Before drawing, check the buildings already there: {list}. If one is the data centre, move the tags to it and remove "
               "the point. Being close does not prove it."}


def query(points: list[tuple[float, float]], timeout_s: int = 90) -> str:
    """Edifici attorno ai punti (lon, lat), in un raggio più largo di quello che conta: poi sceglie `candidates`.
    Serve `out body`: con `out tags` le relazioni arrivano senza membri, quindi senza contorno (issue #192)."""
    r = OSM_GAPS["search_m"]
    return f"[out:json][timeout:{timeout_s}];(" + "".join(
        f'{t}["building"](around:{r:g},{lat:.7f},{lon:.7f});' for lon, lat in points for t in ("way", "relation")) + ");out body geom;"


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
                        "levels": "building:levels" in s.tagged})
    return sorted(out, key=lambda c: (not c["contains"], c["distance_m"], c["osm_id"]))


def missing(p: dict, tagged: frozenset | None = None) -> list[str]:
    """Voci che su OpenStreetMap non ci sono. I generatori non si elencano: può essere vero che non ci siano. I piani non
    si chiedono per il perimetro di un campus, dove l'etichetta non va, né se l'edificio che contiene il punto li ha.
    `tagged`: le etichette presenti su OpenStreetMap; un'etichetta con un valore che non sappiamo leggere non manca, e un
    proprietario (`owner`) non è il gestore."""
    if tagged is None:
        tagged = {k for k, v in (("name", "name"), ("operator", "operator"), ("building:levels", "levels")) if p.get(v)}
    drawn = any(c["contains"] and c["levels"] for c in p.get("osm_candidates") or [])
    no = {"outline": p["kind"] == "point", "name": "name" not in tagged, "operator": "operator" not in tagged,
          "levels": p["kind"] != "campus" and "building:levels" not in tagged and not drawn}
    return [k for k in ITEMS if no[k]]


def attach(features: list[dict], live: bool, tagged: dict[str, frozenset] | None = None, fetch=None, log=print) -> dict:
    """Scrive `osm_candidates` nei punti e `osm_missing` in tutti i siti. Se Overpass non risponde `osm_candidates` non c'è:
    «non letto» è diverso da «nessun edificio», che è un elenco vuoto."""
    points = [f for f in features if f["properties"]["kind"] == "point"]
    read = failed = 0
    for i in range(0, len(points) if live else 0, OSM_GAPS["batch"]):
        part = points[i:i + OSM_GAPS["batch"]]
        try:
            payload = (fetch or osm.fetch_query)(query([tuple(f["geometry"]["coordinates"]) for f in part]))
            found = [candidates(payload, *f["geometry"]["coordinates"]) for f in part]
        except (osm.OverpassError, requests.RequestException, KeyError, ValueError, TypeError, AttributeError, IndexError) as e:
            # è un'informazione in più: una risposta di forma inattesa non ferma il calcolo
            failed += len(part)
            log(f"Edifici attorno ai punti: non letti per {len(part)} siti ({type(e).__name__}: {str(e)[:120]})")
            continue
        read += len(part)
        for f, near in zip(part, found, strict=True):
            f["properties"]["osm_candidates"] = near
    for f in features:
        f["properties"]["osm_missing"] = missing(f["properties"], (tagged or {}).get(f["properties"]["id"]))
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
