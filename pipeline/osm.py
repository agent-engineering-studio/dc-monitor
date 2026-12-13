"""Anagrafica dei data center da OpenStreetMap (Overpass API).

Tag considerati (wiki OSM): telecom=data_center, building=data_center,
industrial=data_centre, in entrambe le grafie.
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field

import requests

OVERPASS_SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
USER_AGENT = "dc-monitor/0.1 (prototipo di ricerca; contatto nel README)"
DC_RE = re.compile(r"^data_cent(er|re)$")
ISO2_RE = re.compile(r"^[A-Z]{2}$")
EARTH_R = 6371008.8


@dataclass
class Site:
    osm_id: str            # es. "w123456"
    lat: float
    lon: float
    kind: str              # "building" | "campus" | "point"
    footprint_m2: float
    levels: float | None
    name: str
    operator: str
    rings: list = field(default_factory=list, repr=False)

    @property
    def osm_url(self) -> str:
        t = {"n": "node", "w": "way", "r": "relation"}[self.osm_id[0]]
        return f"https://www.openstreetmap.org/{t}/{self.osm_id[1:]}"


DC_KEYS = ("telecom", "building", "industrial")
DC_VALUES = ("data_center", "data_centre")


def build_query(iso2: str, timeout_s: int = 120) -> str:
    """Query per paese con confronti esatti sui tag.

    Collaudo del 13 dicembre 2026: la stessa query scritta con espressioni regolari
    sui valori andava in timeout su overpass-api.de dopo 136 secondi; con i confronti
    esatti ha risposto in 42 secondi con 77 elementi per l'Italia.
    """
    if not ISO2_RE.match(iso2):
        raise ValueError("Il paese va indicato con codice ISO 3166-1 alpha-2, es. IT")
    filters = "".join(f'nwr["{k}"="{v}"](area.a);' for k in DC_KEYS for v in DC_VALUES)
    return (
        f'[out:json][timeout:{timeout_s}];'
        f'area["ISO3166-1"="{iso2}"][admin_level=2]->.a;'
        f'({filters});'
        "out tags geom;"
    )


class OverpassError(RuntimeError):
    pass


def _validated(payload: object, url: str) -> dict:
    """Overpass risponde 200 anche quando rifiuta o fallisce: va letto il contenuto.

    Senza questo controllo un rifiuto verrebbe scambiato per "zero data center".
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        reason = payload.get("error") if isinstance(payload, dict) else None
        raise OverpassError(f"{url}: {reason or 'risposta senza elenco di elementi'}")
    remark = str(payload.get("remark", ""))
    if "error" in remark.lower():  # timeout o memoria esaurita: il risultato sarebbe parziale
        raise OverpassError(f"{url}: {remark}")
    return payload


def fetch(iso2: str, servers: list[str] | None = None, retries: int = 3, backoff_s: float = 5, post=requests.post) -> dict:
    """Interroga Overpass con backoff esponenziale e server di riserva.

    Le istanze pubbliche sono pensate per uso leggero e possono rifiutare o bloccare
    un client: per una copertura mondiale ricorrente va usata un'istanza propria
    oppure un estratto (Geofabrik, planet) filtrato con osmium. Quest'ultima strada richiede
    un lettore di ingresso in più, perché osmium esporta GeoJSON e non il formato Overpass.
    """
    query = build_query(iso2)
    pool = list(servers or OVERPASS_SERVERS)
    errors: dict[str, str] = {}
    for attempt in range(retries):
        for url in list(pool):
            try:
                r = post(url, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=180)
                if r.status_code != 200:
                    raise OverpassError(f"{url}: HTTP {r.status_code}")
                return _validated(r.json(), url)
            except (requests.RequestException, ValueError, OverpassError) as e:
                errors[url] = str(e)[:300] if isinstance(e, OverpassError) else f"{url}: {type(e).__name__}: {str(e)[:200]}"
                if "banned" in errors[url].lower():
                    pool.remove(url)  # un blocco non si risolve riprovando
        if not pool:
            break
        if attempt < retries - 1:
            time.sleep(backoff_s * 2**attempt)
    raise OverpassError("Nessun server Overpass ha risposto con dati validi. " + " | ".join(errors.values()))


# ---------- geometria ----------

def _closed(ring: list[dict]) -> bool:
    return len(ring) > 3 and ring[0]["lat"] == ring[-1]["lat"] and ring[0]["lon"] == ring[-1]["lon"]


def ring_area_m2(ring: list[dict]) -> float:
    """Area con proiezione equirettangolare locale + formula di Gauss.
    Errore trascurabile alla scala di un edificio o di un campus."""
    if not _closed(ring):
        return 0.0
    lat0 = math.radians(sum(p["lat"] for p in ring) / len(ring))
    pts = [(EARTH_R * math.cos(lat0) * math.radians(p["lon"]), EARTH_R * math.radians(p["lat"])) for p in ring]
    s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:], strict=False))
    return abs(s) / 2


def _stitch(segments: list[list[dict]]) -> list[list[dict]]:
    """Ricompone gli anelli di un multipoligono i cui lati sono spezzati su più way."""
    segs = [list(s) for s in segments if s]
    rings = []
    while segs:
        cur = segs.pop(0)
        grew = True
        while not _closed(cur) and grew:
            grew = False
            end = cur[-1]
            for i, s in enumerate(segs):
                if (s[0]["lat"], s[0]["lon"]) == (end["lat"], end["lon"]):
                    cur += s[1:]
                elif (s[-1]["lat"], s[-1]["lon"]) == (end["lat"], end["lon"]):
                    cur += s[::-1][1:]
                else:
                    continue
                segs.pop(i)
                grew = True
                break
        if _closed(cur):
            rings.append(cur)
    return rings


def _contains(ring: list[dict], lat: float, lon: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        yi, xi, yj, xj = ring[i]["lat"], ring[i]["lon"], ring[j]["lat"], ring[j]["lon"]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _levels(tags: dict) -> float | None:
    try:
        v = float(str(tags.get("building:levels", "")).replace(",", "."))
        return v if 0 < v < 50 else None
    except ValueError:
        return None


def _element_to_site(e: dict) -> Site | None:
    tags = e.get("tags") or {}
    if not any(DC_RE.match(str(tags.get(k, ""))) for k in ("telecom", "building", "industrial")):
        return None
    rings: list[list[dict]] = []
    area = 0.0
    if e["type"] == "node":
        lat, lon = e["lat"], e["lon"]
    else:
        if e["type"] == "way":
            geom = e.get("geometry") or []
            rings = [geom] if _closed(geom) else []
            area = ring_area_m2(geom)
        else:
            members = [m for m in e.get("members", []) if m.get("type") == "way" and m.get("geometry")]
            rings = _stitch([m["geometry"] for m in members if m.get("role") != "inner"])
            inner = _stitch([m["geometry"] for m in members if m.get("role") == "inner"])
            area = max(0.0, sum(map(ring_area_m2, rings)) - sum(map(ring_area_m2, inner)))
        if not rings:
            return None  # way aperta o relazione non ricomponibile: geometria inutilizzabile
        main = max(rings, key=ring_area_m2)[:-1]
        lat = sum(p["lat"] for p in main) / len(main)
        lon = sum(p["lon"] for p in main) / len(main)
    if e["type"] == "node":
        kind = "point"
    elif "building" in tags and tags["building"] != "no":
        kind = "building"
    else:
        kind = "campus"
    return Site(
        osm_id=f'{e["type"][0]}{e["id"]}', lat=lat, lon=lon, kind=kind, footprint_m2=area,
        levels=_levels(tags), name=str(tags.get("name", ""))[:120],
        operator=str(tags.get("operator") or tags.get("owner") or "")[:120], rings=rings,
    )


def parse(overpass_json: dict) -> tuple[list[Site], dict]:
    """Converte la risposta Overpass in siti, eliminando i doppi conteggi:

    - un punto dentro un poligono data center è lo stesso sito mappato due volte: si tiene il poligono;
    - un campus che contiene edifici data center mappati: si tengono gli edifici;
    - un edificio dentro un altro edificio data center: si tiene il più grande.
    """
    sites = [s for s in map(_element_to_site, overpass_json.get("elements", [])) if s]
    polys = [s for s in sites if s.rings]

    def containers(s: Site) -> list[Site]:
        return [p for p in polys if p is not s and p.footprint_m2 > s.footprint_m2
                and any(_contains(r, s.lat, s.lon) for r in p.rings)]

    parents = {s.osm_id: containers(s) for s in sites}
    campus_with_buildings = {
        p.osm_id for s in sites if s.kind == "building" for p in parents[s.osm_id] if p.kind == "campus"
    }
    kept, dropped = [], {"point_in_polygon": 0, "campus_with_buildings": 0, "nested_building": 0}
    for s in sites:
        if s.kind == "point" and parents[s.osm_id]:
            dropped["point_in_polygon"] += 1
        elif s.kind == "campus" and s.osm_id in campus_with_buildings:
            dropped["campus_with_buildings"] += 1
        elif s.kind == "building" and any(p.kind == "building" for p in parents[s.osm_id]):
            dropped["nested_building"] += 1
        else:
            kept.append(s)
    meta = {
        "osm_elements": len(overpass_json.get("elements", [])),
        "sites": len(kept),
        "dropped_duplicates": dropped,
        "osm_timestamp": (overpass_json.get("osm3s") or {}).get("timestamp_osm_base"),
    }
    return kept, meta
