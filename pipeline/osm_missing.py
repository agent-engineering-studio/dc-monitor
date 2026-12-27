"""Che cosa manca su OpenStreetMap a ogni data center, e quali edifici già disegnati stanno accanto ai punti (issue #183).

Funzioni pure, salvo `attach`, che interroga Overpass. Nulla di questo entra nella stima. web/gaps.js ripete
`missing`: un test confronta le due.
"""
from __future__ import annotations

from collections.abc import Callable

from . import osm
from .config import OSM_CANDIDATE_M, OSM_SEARCH_M

ITEMS = ("outline", "name", "operator", "levels")


def missing(p: dict) -> list[str]:
    """I generatori non si elencano: la loro assenza può essere vera."""
    point = p.get("kind") == "point"
    lacks = {"outline": point, "name": not p.get("name"), "operator": not p.get("operator"),
             "levels": p.get("kind") == "building" and not p.get("levels")}        # i piani sono di un edificio
    return [k for k in ITEMS if lacks[k]]


def query(points: list[tuple[float, float]], search_m: float = OSM_SEARCH_M) -> str:
    """Edifici attorno ai punti (lat, lon). Il raggio è largo perché Overpass misura dal contorno: un punto in mezzo a un
    edificio grande ne è lontano, e `pick` tiene comunque chi lo contiene."""
    near = "".join(f'way(around:{search_m:g},{lat},{lon})["building"];' for lat, lon in points)
    return f"[out:json][timeout:120];({near});out tags geom;"


def pick(elements: list[dict], lat: float, lon: float, radius_m: float = OSM_CANDIDATE_M) -> list[dict]:
    """Edifici che contengono il punto o hanno un vertice entro il raggio: prima chi lo contiene, poi il più vicino."""
    out: dict[int, dict] = {}
    for e in elements:
        ring = e.get("geometry") or []
        if e.get("type") != "way" or not ring or (e.get("tags") or {}).get("building") in (None, "no"):
            continue
        inside = osm._closed(ring) and osm._contains(ring, lat, lon)
        distance = osm.distance_between_m([[{"lat": lat, "lon": lon}]], [ring])
        if inside or distance <= radius_m:
            out[e["id"]] = {"osm_id": f"w{e['id']}", "osm_url": f"https://www.openstreetmap.org/way/{e['id']}",
                            "contains": inside, "distance_m": round(distance)}
    return sorted(out.values(), key=lambda c: (not c["contains"], c["distance_m"], c["osm_id"]))


def attach(features: list[dict], fetch: Callable[[str], dict] | None = None) -> dict:
    """Scrive `osm_candidates` nei punti: lista vuota se non c'è nulla, None se la lettura non è riuscita."""
    points = [f for f in features if f["properties"].get("kind") == "point"]
    for f in features:
        f["properties"]["osm_candidates"] = None
    if not points:
        return {"performed": True, "points": 0, "with_candidates": 0, "radius_m": OSM_CANDIDATE_M}
    places = [(f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0]) for f in points]
    try:
        elements = (fetch or osm.fetch_query)(query(places))["elements"]
    except osm.OverpassError as e:
        print(f"Edifici accanto ai punti non letti ({str(e)[:120]})")
        return {"performed": False}
    for f, (lat, lon) in zip(points, places, strict=True):
        f["properties"]["osm_candidates"] = pick(elements, lat, lon)
    return {"performed": True, "points": len(points), "radius_m": OSM_CANDIDATE_M,
            "with_candidates": sum(bool(f["properties"]["osm_candidates"]) for f in points)}


def tasks(features: list[dict]) -> dict:
    """Un compito per sito con qualcosa da completare, per MapRoulette. Nessun valore dichiarato o citato: chi mappa
    controlla la fonte e la sua licenza."""
    out = []
    for f in features:
        p = f["properties"]
        what = missing(p)
        if not what or not p.get("osm_url"):
            continue
        out.append({"type": "Feature", "geometry": f["geometry"],
                    "properties": {"osm_url": p["osm_url"], "name": p.get("name") or "", "missing": ", ".join(what),
                                   "candidates": " ".join(c["osm_url"] for c in p.get("osm_candidates") or [])}})
    return {"type": "FeatureCollection", "attribution": "© OpenStreetMap contributors, ODbL", "features": out}
