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

from .config import GRID_PLANT_MIN_MW, ONSITE_MAX_DISTANCE_M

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
    onsite: dict | None = None  # generazione in loco mappata in OSM, vedi attach_generation

    @property
    def osm_url(self) -> str:
        t = {"n": "node", "w": "way", "r": "relation"}[self.osm_id[0]]
        return f"https://www.openstreetmap.org/{t}/{self.osm_id[1:]}"


DC_KEYS = ("telecom", "building", "industrial")
DC_VALUES = ("data_center", "data_centre")


def build_query(iso2: str, timeout_s: int = 120, onsite_radius_m: float = ONSITE_MAX_DISTANCE_M) -> str:
    """Query per paese con confronti esatti sui tag.

    Collaudo del 13 dicembre 2026: la stessa query scritta con espressioni regolari
    sui valori andava in timeout su overpass-api.de dopo 136 secondi; con i confronti
    esatti ha risposto in 42 secondi con 77 elementi per l'Italia.
    """
    if not ISO2_RE.match(iso2):
        raise ValueError("Il paese va indicato con codice ISO 3166-1 alpha-2, es. IT")
    filters = "".join(f'nwr["{k}"="{v}"](area.a);' for k in DC_KEYS for v in DC_VALUES)
    r = int(onsite_radius_m)
    # Generatori e impianti solo attorno ai data center: interrogarli su tutto il paese
    # vorrebbe dire scaricare milioni di pannelli solari.
    return (
        f'[out:json][timeout:{timeout_s}];'
        f'area["ISO3166-1"="{iso2}"][admin_level=2]->.a;'
        f'({filters})->.dc;'
        ".dc out tags geom;"
        f'(nwr["power"="generator"](around.dc:{r});nwr["power"="plant"](around.dc:{r}););'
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
    query = build_query(iso2, onsite_radius_m=ONSITE_MAX_DISTANCE_M)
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


def _is_power(e: dict) -> bool:
    return (e.get("tags") or {}).get("power") in ("generator", "plant")


def sites_elements(overpass_json: dict) -> list[dict]:
    """Gli elementi data center. Un oggetto che è insieme data center e impianto conta come data center."""
    return [e for e in overpass_json.get("elements", []) if not _is_power(e) or _element_to_site(e)]


def parse(overpass_json: dict) -> tuple[list[Site], dict]:
    """Converte la risposta Overpass in siti, eliminando i doppi conteggi:

    - un punto dentro un poligono data center è lo stesso sito mappato due volte: si tiene il poligono;
    - un campus che contiene edifici data center mappati: si tengono gli edifici;
    - un edificio dentro un altro edificio data center: si tiene il più grande.
    """
    sites = [s for s in map(_element_to_site, sites_elements(overpass_json)) if s]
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
        "osm_elements": len(sites_elements(overpass_json)),
        "sites": len(kept),
        "dropped_duplicates": dropped,
        "osm_timestamp": (overpass_json.get("osm3s") or {}).get("timestamp_osm_base"),
    }
    return kept, meta


# ---------- generazione in loco (issue #6) ----------

def _xy(lat: float, lon: float, lat0: float) -> tuple[float, float]:
    """Coordinate locali in metri, sufficienti per distanze di qualche centinaio di metri."""
    return EARTH_R * math.cos(math.radians(lat0)) * math.radians(lon), EARTH_R * math.radians(lat)


def _dist_point_segment(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def distance_to_site_m(site: Site, lat: float, lon: float) -> float:
    """Distanza dal perimetro del sito (zero se il punto è dentro), o dal punto se il sito è un punto."""
    if not site.rings:
        return math.hypot(*(a - b for a, b in zip(_xy(lat, lon, lat), _xy(site.lat, site.lon, lat), strict=True)))
    if any(_contains(r, lat, lon) for r in site.rings):
        return 0.0
    p = _xy(lat, lon, lat)
    return min(_dist_point_segment(p, _xy(a["lat"], a["lon"], lat), _xy(b["lat"], b["lon"], lat))
               for r in site.rings for a, b in zip(r, r[1:], strict=False))


def distance_to_bbox_m(site: Site, b: dict) -> float:
    """Distanza fra un sito e il riquadro di un oggetto di cui OSM ha dato solo i limiti."""
    pts = [p for r in site.rings for p in r] or [{"lat": site.lat, "lon": site.lon}]

    def one(p: dict) -> float:
        lat = min(max(p["lat"], b["minlat"]), b["maxlat"])
        lon = min(max(p["lon"], b["minlon"]), b["maxlon"])
        (x1, y1), (x2, y2) = _xy(p["lat"], p["lon"], p["lat"]), _xy(lat, lon, p["lat"])
        return math.hypot(x1 - x2, y1 - y2)

    return min(map(one, pts))


def _distance(site: Site, g: dict) -> float:
    return distance_to_bbox_m(site, g["bbox"]) if g.get("bbox") else distance_to_site_m(site, g["lat"], g["lon"])


def parse_generators(overpass_json: dict) -> list[dict]:
    """Generatori e impianti (power=generator, power=plant) con posizione, fonte e potenza dichiarata."""
    out = []
    for e in overpass_json.get("elements", []):
        if not _is_power(e) or _element_to_site(e):
            continue
        t = e.get("tags") or {}
        bbox = None
        if e["type"] == "node":
            lat, lon = e["lat"], e["lon"]
        else:
            pts = e.get("geometry") or [p for m in e.get("members", []) for p in (m.get("geometry") or [])]
            b = e.get("bounds")
            if pts:
                lat, lon = sum(p["lat"] for p in pts) / len(pts), sum(p["lon"] for p in pts) / len(pts)
            elif b:  # osservato: relazioni grandi restituite con il solo riquadro, senza membri
                lat, lon = (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
                bbox = b
            else:
                continue
        prefix = "generator" if t["power"] == "generator" else "plant"
        output = str(t.get(f"{prefix}:output:electricity", "")).strip()[:40]
        out.append({
            "id": f'{e["type"][0]}{e["id"]}', "lat": lat, "lon": lon, "power": t["power"],
            "source": str(t.get(f"{prefix}:source", "")).split(";")[0].strip().lower(),
            "method": str(t.get(f"{prefix}:method", "")).strip().lower(),
            # Spesso il valore è "yes": conta solo se contiene un numero.
            "output": output if re.search(r"\d", output) else "",
            "output_mw": output_mw(output),
            "bbox": bbox,
        })
    return out


def output_mw(value: str) -> float | None:
    """Potenza da un tag OSM come "1030 MW", "500 kW", "2.5 MW". None se non è leggibile."""
    m = re.fullmatch(r"\s*([\d.,]+)\s*(W|kW|MW|GW)\s*", value or "")
    if not m:
        return None
    try:
        n = float(m.group(1).replace(",", "."))
    except ValueError:
        return None
    return n * {"W": 1e-6, "kW": 1e-3, "MW": 1.0, "GW": 1e3}[m.group(2)]


def classify_source(source: str, combustion: frozenset[str], renewable: frozenset[str]) -> str:
    if source in combustion:
        return "combustione"
    if source in renewable:
        return "rinnovabile"
    return "non indicata" if not source else "altro"


def attach_generation(sites: list[Site], generators: list[dict], max_m: float,
                      combustion: frozenset[str], renewable: frozenset[str], grid_plant_min_mw: float = GRID_PLANT_MIN_MW) -> int:
    """Associa ogni generatore al sito che lo contiene o al più vicino entro max_m. Restituisce quanti ne associa."""
    attached = 0
    for g in generators:
        best = min(((_distance(s, g), s) for s in sites), default=None, key=lambda d: d[0])
        if best is None or best[0] > max_m:
            continue
        s = best[1]
        o = s.onsite or {"count": 0, "by_class": {}, "sources": [], "declared_output": [], "combustion": False}
        if g["power"] == "plant" and (g.get("output_mw") or 0) >= grid_plant_min_mw:
            # Centrale di rete accanto al sito: si annota, non è generazione in loco.
            o.setdefault("nearby_grid_plants", []).append({"id": g["id"], "source": g["source"], "output": g["output"]})
            s.onsite = o
            attached += 1
            continue
        cls = classify_source(g["source"], combustion, renewable)
        o["count"] += 1
        o["by_class"][cls] = o["by_class"].get(cls, 0) + 1
        if g["source"] and g["source"] not in o["sources"]:
            o["sources"].append(g["source"])
        if g["output"]:
            o["declared_output"].append(g["output"])
        o["combustion"] = o["combustion"] or cls == "combustione"
        s.onsite = o
        attached += 1
    return attached
