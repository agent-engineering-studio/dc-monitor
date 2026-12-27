"""Anagrafica dei data center da OpenStreetMap (Overpass API).

Tag considerati (wiki OSM): telecom=data_center, building=data_center,
industrial=data_centre, in entrambe le grafie.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import requests

from .config import GRID_PLANT_MIN_MW, MAINLAND, ONSITE_MAX_DISTANCE_M, OVERPASS_MAX_AGE_DAYS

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
    area_m2: float | None = None     # superficie del data center secondo una fonte, al posto del contorno nella stima (issue #199)
    tagged: frozenset = frozenset()  # quali etichette ci sono su OSM, anche con un valore che non sappiamo leggere (issue #183)

    @property
    def osm_url(self) -> str:
        t = {"n": "node", "w": "way", "r": "relation"}.get(self.osm_id[:1])
        return f"https://www.openstreetmap.org/{t}/{self.osm_id[1:]}" if t else ""  # senza id OSM niente link


DC_KEYS = ("telecom", "building", "industrial")
DC_VALUES = ("data_center", "data_centre")


def build_query(iso2: str, timeout_s: int = 120, onsite_radius_m: float = ONSITE_MAX_DISTANCE_M) -> str:
    """Query per paese con confronti esatti sui tag.

    Collaudo del 13 dicembre 2026: la stessa query scritta con espressioni regolari
    sui valori andava in timeout su overpass-api.de dopo 136 secondi; con i confronti
    esatti ha risposto in 42 secondi con 77 elementi per l'Italia.

    I data center si chiedono con `body` e non con `tags`: con `tags` le relazioni arrivano senza membri, quindi
    senza contorno, e andavano perse (issue #192).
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
        ".dc out body geom;"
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


def check_age(payload: dict, url: str, now: datetime) -> None:
    """Rifiuta una copia di OSM troppo vecchia. Osservato il 24/12/2026: con overpass-api.de in errore 502, un server di
    riserva ha risposto regolarmente con dati fermi al 28/07/2026, e cinque siti italiani risultavano spariti."""
    stamp = (payload.get("osm3s") or {}).get("timestamp_osm_base")
    if not stamp:
        print(f"ATTENZIONE: {url} non dichiara la data dei dati OSM: impossibile dire se sono aggiornati.")
        return
    read = datetime.fromisoformat(str(stamp))         # illeggibile: ValueError, e si passa al server successivo
    age = now - (read if read.tzinfo else read.replace(tzinfo=UTC))
    if age > timedelta(days=OVERPASS_MAX_AGE_DAYS):
        raise OverpassError(f"{url}: dati OSM fermi al {read.date()}, più vecchi di {OVERPASS_MAX_AGE_DAYS} giorni")


def fetch(iso2: str, servers: list[str] | None = None, retries: int = 3, backoff_s: float = 5, post=requests.post) -> dict:
    """Interroga Overpass con backoff esponenziale e server di riserva.

    Le istanze pubbliche sono pensate per uso leggero e possono rifiutare o bloccare
    un client: per una copertura mondiale ricorrente va usata un'istanza propria
    oppure un estratto (Geofabrik, planet) filtrato con osmium e letto con parse_geojson.
    """
    return fetch_query(build_query(iso2, onsite_radius_m=ONSITE_MAX_DISTANCE_M), servers, retries, backoff_s, post)


def fetch_query(query: str, servers: list[str] | None = None, retries: int = 3, backoff_s: float = 5,
                post=requests.post) -> dict:
    """Invia una query Overpass già costruita, con gli stessi server di riserva e controlli di fetch."""
    pool = list(servers or OVERPASS_SERVERS)
    errors: dict[str, str] = {}
    for attempt in range(retries):
        for url in list(pool):
            try:
                r = post(url, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=180)
                if r.status_code != 200:
                    raise OverpassError(f"{url}: HTTP {r.status_code}")
                payload = _validated(r.json(), url)
                check_age(payload, url, datetime.now(UTC))
                return payload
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


def _is_dc(tags: dict) -> bool:
    return any(DC_RE.match(str(tags.get(k, ""))) for k in DC_KEYS)


def _make_site(osm_id: str, tags: dict, point: tuple[float, float] | None = None,
               outer: list | None = None, inner: list | None = None) -> Site | None:
    """Costruisce un sito da un punto oppure da anelli esterni e fori già chiusi.

    È la parte comune ai due lettori di ingresso (Overpass e GeoJSON di osmium).
    """
    rings = [r for r in (outer or []) if _closed(r)]
    area = 0.0
    if point is not None:
        lat, lon = point
        kind = "point"
    else:
        if not rings:
            return None  # way aperta o relazione non ricomponibile: geometria inutilizzabile
        holes = [r for r in (inner or []) if _closed(r)]
        area = max(0.0, sum(map(ring_area_m2, rings)) - sum(map(ring_area_m2, holes)))
        main = max(rings, key=ring_area_m2)[:-1]
        lat = sum(p["lat"] for p in main) / len(main)
        lon = sum(p["lon"] for p in main) / len(main)
        kind = "building" if "building" in tags and tags["building"] != "no" else "campus"
    return Site(
        osm_id=osm_id, lat=lat, lon=lon, kind=kind, footprint_m2=area,
        levels=_levels(tags), name=str(tags.get("name", ""))[:120],
        operator=str(tags.get("operator") or tags.get("owner") or "")[:120], rings=rings,
        tagged=frozenset(k for k in ("name", "operator", "building:levels") if tags.get(k)),
    )


def _element_to_site(e: dict) -> Site | None:
    tags = e.get("tags") or {}
    if not _is_dc(tags):
        return None
    osm_id = f'{e["type"][0]}{e["id"]}'
    if e["type"] == "node":
        return _make_site(osm_id, tags, point=(e["lat"], e["lon"]))
    if e["type"] == "way":
        return _make_site(osm_id, tags, outer=[e.get("geometry") or []])
    members = [m for m in e.get("members", []) if m.get("type") == "way" and m.get("geometry")]
    return _make_site(osm_id, tags,
                      outer=_stitch([m["geometry"] for m in members if m.get("role") != "inner"]),
                      inner=_stitch([m["geometry"] for m in members if m.get("role") == "inner"]))


def _is_power(e: dict) -> bool:
    return (e.get("tags") or {}).get("power") in ("generator", "plant")


def sites_elements(overpass_json: dict) -> list[dict]:
    """Gli elementi data center. Un oggetto che è insieme data center e impianto conta come data center."""
    return [e for e in overpass_json.get("elements", []) if not _is_power(e) or _element_to_site(e)]


def dedupe(sites: list[Site]) -> tuple[list[Site], dict]:
    """Elimina i doppi conteggi, uguale per tutti i lettori di ingresso:

    - un punto dentro un poligono data center è lo stesso sito mappato due volte: si tiene il poligono;
    - un campus che contiene edifici data center mappati: si tengono gli edifici;
    - un edificio dentro un altro edificio data center: si tiene il più grande.
    """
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
    return kept, dropped


def _warn_unusable(ids: list[str]) -> int:
    """Un data center senza geometria leggibile non entra nella stima: va detto, non scartato in silenzio (issue #192)."""
    if ids:
        print(f"ATTENZIONE: {len(ids)} data center di OSM esclusi perché la geometria non è leggibile: {', '.join(ids)}")
    return len(ids)


def parse(overpass_json: dict) -> tuple[list[Site], dict]:
    """Converte la risposta Overpass in siti, senza doppi conteggi (vedi dedupe)."""
    elements = sites_elements(overpass_json)
    candidates = [(e, _element_to_site(e)) for e in elements]
    kept, dropped = dedupe([s for _, s in candidates if s])
    meta = {
        "osm_input": "overpass",
        "osm_elements": len(elements),
        "sites": len(kept),
        "dropped_duplicates": dropped,
        "unusable_geometry": _warn_unusable([f'{e["type"][0]}{e["id"]}' for e, s in candidates if s is None]),
        "osm_timestamp": (overpass_json.get("osm3s") or {}).get("timestamp_osm_base"),
    }
    return kept, meta


# ---------- ingresso alternativo: GeoJSON esportato da osmium (issue #2) ----------

OSM_REF_RE = re.compile(r"^[nwr]\d+$")
AREA_REF_RE = re.compile(r"^a(\d+)$")


def _feature_osm_id(f: dict) -> str:
    """Identificativo OSM di una feature osmium, nella forma "w123".

    Osservato con osmium 1.19.1: con `-a type,id` le proprietà portano "@type" e "@id" originali;
    con `--add-unique-id=type_id` le aree hanno id "a<n>", dove n è il doppio dell'id della way,
    più uno per le relazioni. Senza nessuno dei due si usa "x<numero>", ricavato dal contenuto e non dalla posizione
    nel file, perché due estratti diversi non diano lo stesso identificativo a siti diversi; il link verso OSM si omette.
    """
    props = f.get("properties") or {}
    t, i = props.get("@type"), props.get("@id")
    if t in ("node", "way", "relation") and str(i).isdigit():
        return f"{t[0]}{i}"
    fid = str(f.get("id", ""))
    if OSM_REF_RE.match(fid):
        return fid
    m = AREA_REF_RE.match(fid)
    if m:
        n = int(m.group(1))
        return f"w{n // 2}" if n % 2 == 0 else f"r{(n - 1) // 2}"
    body = json.dumps([f.get("geometry"), props], sort_keys=True, ensure_ascii=False).encode()
    return f"x{int(hashlib.sha256(body).hexdigest()[:12], 16)}"


def _ring(coords: list) -> list[dict]:
    return [{"lat": float(c[1]), "lon": float(c[0])} for c in coords]


def _polygons(geometry: dict) -> list[list]:
    """Poligoni della geometria come liste [esterno, foro, foro...]; vuota per altri tipi."""
    t, c = geometry.get("type"), geometry.get("coordinates") or []
    if t == "Polygon":
        return [c]
    if t == "MultiPolygon":
        return list(c)
    return []


def _feature_to_site(f: dict) -> Site | None:
    props = f.get("properties") or {}
    tags = {k: v for k, v in props.items() if not str(k).startswith("@")}
    g = f.get("geometry") or {}
    if not _is_dc(tags):
        return None
    osm_id = _feature_osm_id(f)
    if g.get("type") == "Point":
        lon, lat = g["coordinates"][:2]
        return _make_site(osm_id, tags, point=(float(lat), float(lon)))
    polys = _polygons(g)
    return _make_site(osm_id, tags,
                      outer=[_ring(p[0]) for p in polys if p],
                      inner=[_ring(h) for p in polys for h in p[1:]])


def parse_geojson(feature_collection: dict) -> tuple[list[Site], dict]:
    """Come parse, ma da un FeatureCollection esportato da osmium (vedi docs/riferimenti/installazione.md).

    Le linee si ignorano: con `--geometry-types=point,polygon` osmium non le scrive, senza
    quell'opzione scrive ogni way chiusa due volte, come linea e come area.
    """
    features = [f for f in feature_collection.get("features") or [] if isinstance(f, dict)]
    dc = [f for f in features
          if _is_dc({k: v for k, v in (f.get("properties") or {}).items() if not str(k).startswith("@")})]
    candidates = [_feature_to_site(f) for f in dc]
    # lo stesso oggetto scritto due volte nel file ha lo stesso identificativo: si tiene una volta
    kept, dropped = dedupe(list({s.osm_id: s for s in candidates if s}.values()))
    meta = {
        "osm_input": "osmium",
        "osm_elements": len(dc),
        "sites": len(kept),
        "dropped_duplicates": dropped,
        "unusable_geometry": _warn_unusable([_feature_osm_id(f) or "senza id" for f, s in zip(dc, candidates, strict=True) if s is None]),
        "osm_timestamp": None,  # osmium non lo esporta: si passa con --osm-date
    }
    return kept, meta


def parse_generators_geojson(feature_collection: dict) -> list[dict]:
    """Generatori e impianti presenti nel GeoJSON, nello stesso formato di parse_generators."""
    out = []
    for f in feature_collection.get("features") or []:
        tags = {k: v for k, v in (f.get("properties") or {}).items() if not str(k).startswith("@")}
        if tags.get("power") not in ("generator", "plant") or _is_dc(tags):
            continue
        g = f.get("geometry") or {}
        if g.get("type") == "Point":
            shape = [_ring([g["coordinates"]])]
        else:
            shape = [_ring(poly[0]) for poly in _polygons(g) if poly]
        pts = [p for line in shape for p in line]
        if not pts:
            continue
        out.append(_generator(_feature_osm_id(f), tags,
                              sum(p["lat"] for p in pts) / len(pts), sum(p["lon"] for p in pts) / len(pts), shape))
    return out


# ---------- generazione in loco (issue #6) ----------

def _xy(lat: float, lon: float, lat0: float) -> tuple[float, float]:
    """Coordinate locali in metri, sufficienti per distanze di qualche centinaio di metri."""
    return EARTH_R * math.cos(math.radians(lat0)) * math.radians(lon), EARTH_R * math.radians(lat)


def _dist_point_segment(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _cross(p, q, a, b) -> bool:
    """I segmenti pq e ab si incrociano (gli estremi che si toccano li copre già la distanza punto-segmento)."""
    def side(o, u, v) -> float:
        return (u[0] - o[0]) * (v[1] - o[1]) - (u[1] - o[1]) * (v[0] - o[0])
    return side(p, q, a) * side(p, q, b) < 0 and side(a, b, p) * side(a, b, q) < 0


def distance_between_m(shapes: list[list[dict]], others: list[list[dict]]) -> float:
    """Distanza minima fra due insiemi di linee o contorni: zero se si toccano, si incrociano o uno contiene l'altro."""
    # solo un contorno chiuso può contenere qualcosa: una linea aperta no
    if any(_closed(r) and _contains(r, o[0]["lat"], o[0]["lon"]) for r in shapes for o in others) \
            or any(_closed(o) and _contains(o, r[0]["lat"], r[0]["lon"]) for r in shapes for o in others):
        return 0.0
    lat0 = shapes[0][0]["lat"]

    def segments(lines: list[list[dict]]) -> list[tuple]:
        out = []
        for line in lines:
            pts = [_xy(p["lat"], p["lon"], lat0) for p in line]
            out += list(zip(pts, pts[1:], strict=False)) or [(pts[0], pts[0])]
        return out

    best, theirs = math.inf, segments(others)
    for p, q in segments(shapes):
        for a, b in theirs:
            if _cross(p, q, a, b):
                return 0.0
            best = min(best, _dist_point_segment(p, a, b), _dist_point_segment(q, a, b),
                       _dist_point_segment(a, p, q), _dist_point_segment(b, p, q))
    return best


def _bounds(lines: list[list[dict]]) -> tuple[float, float, float, float]:
    lats, lons = [p["lat"] for r in lines for p in r], [p["lon"] for r in lines for p in r]
    return min(lats), min(lons), max(lats), max(lons)


def _gap_m(a: tuple, b: tuple) -> float:
    """Distanza fra due riquadri: mai più della distanza vera, basta per scartare gli oggetti lontani."""
    dlat, dlon = max(0.0, a[0] - b[2], b[0] - a[2]), max(0.0, a[1] - b[3], b[1] - a[3])
    top = min(89.0, max(abs(v) for v in (a[0], a[2], b[0], b[2])))
    return math.hypot(EARTH_R * math.radians(dlat), EARTH_R * math.cos(math.radians(top)) * math.radians(dlon))


def _site_shape(s: Site) -> list[list[dict]]:
    return s.rings or [[{"lat": s.lat, "lon": s.lon}]]


def parse_generators(overpass_json: dict) -> list[dict]:
    """Generatori e impianti (power=generator, power=plant) con posizione, fonte e potenza dichiarata."""
    out = []
    for e in overpass_json.get("elements", []):
        if not _is_power(e) or _element_to_site(e):
            continue
        t = e.get("tags") or {}
        if e["type"] == "node":
            lat, lon = e["lat"], e["lon"]
            shape = [[{"lat": lat, "lon": lon}]]
        else:
            shape = [g for g in [e.get("geometry"), *(m.get("geometry") for m in e.get("members", []))] if g]
            pts = [p for line in shape for p in line]
            shape += _stitch([line for line in shape if not _closed(line)])      # contorno diviso su più way
            b = e.get("bounds")
            if pts:
                lat, lon = sum(p["lat"] for p in pts) / len(pts), sum(p["lon"] for p in pts) / len(pts)
            elif b:  # osservato: relazioni grandi restituite con il solo riquadro, senza membri
                lat, lon = (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
                shape = [[{"lat": y, "lon": x} for y, x in ((b["minlat"], b["minlon"]), (b["minlat"], b["maxlon"]),
                          (b["maxlat"], b["maxlon"]), (b["maxlat"], b["minlon"]), (b["minlat"], b["minlon"]))]]
            else:
                continue
        out.append(_generator(f'{e["type"][0]}{e["id"]}', t, lat, lon, shape))
    return out


def _generator(gid: str, t: dict, lat: float, lon: float, shape: list[list[dict]]) -> dict:
    prefix = "generator" if t["power"] == "generator" else "plant"
    output = str(t.get(f"{prefix}:output:electricity", "")).strip()[:40]
    return {
        "id": gid, "lat": lat, "lon": lon, "power": t["power"],
        "source": str(t.get(f"{prefix}:source", "")).split(";")[0].strip().lower(),
        "method": str(t.get(f"{prefix}:method", "")).strip().lower(),
        # Spesso il valore è "yes": conta solo se contiene un numero.
        "output": output if re.search(r"\d", output) else "",
        "output_mw": output_mw(output),
        "shape": shape,      # linee o contorni con cui si misura la distanza dal sito
    }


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


def mainland(sites: list[Site], country: str) -> tuple[list[Site], int]:
    """Siti dentro il territorio stimato del paese (MAINLAND) e quanti ne restano fuori."""
    box = MAINLAND.get(country)
    if not box:
        return sites, 0
    inside = [s for s in sites if box[0] <= s.lon <= box[2] and box[1] <= s.lat <= box[3]]
    return inside, len(sites) - len(inside)


def attach_generation(sites: list[Site], generators: list[dict], max_m: float,
                      combustion: frozenset[str], renewable: frozenset[str], grid_plant_min_mw: float = GRID_PLANT_MIN_MW) -> int:
    """Associa ogni generatore al sito che lo contiene o al più vicino entro max_m. Restituisce quanti ne associa."""
    attached = 0
    shapes = [(s, _site_shape(s), _bounds(_site_shape(s))) for s in sites]
    for g in generators:
        box = _bounds(g["shape"])
        near = [(distance_between_m(shape, g["shape"]), s) for s, shape, b in shapes if _gap_m(b, box) <= max_m]
        best = min(near, default=None, key=lambda d: d[0])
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
