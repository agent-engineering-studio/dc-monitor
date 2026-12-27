"""Zona geografica dell'installazione (issue #115): un riquadro di coordinate fissato nell'ambiente.

    DC_MONITOR_COUNTRY=IT                          solo per i calcoli: totale nazionale e rete elettrica
    DC_MONITOR_BBOX=8.498,44.679,11.421,46.627     ovest,sud,est,nord: che cosa si vede
    DC_MONITOR_ZONE_NAME=Lombardia                 solo il nome mostrato, facoltativo

La stima resta nazionale, perché ripartisce fra tutti i siti la potenza IT del paese: qui si filtra ciò che si
mostra, senza ricalcolare. Funzioni pure, tranne from_env.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

from . import analysis, cited
from .config import ANALYSIS, Assumptions, Range
from .estimate import total_energy

COUNTRY_ENV, BBOX_ENV, NAME_ENV = "DC_MONITOR_COUNTRY", "DC_MONITOR_BBOX", "DC_MONITOR_ZONE_NAME"
NAME_MAX = 80        # caratteri del nome mostrato nella pagina
MARGIN_DEG = 0.25    # circa 25 km attorno al riquadro, solo per il controllo di touches


# Conteggi del riepilogo che valgono per tutto il paese
NATIONAL_COUNTS = ("osm_elements", "dropped_duplicates", "unusable_geometry", "onsite_generators", "places", "air_stations",
                   "declared_energy", "national_consumption", "outside_mainland", "built", "osm_gaps", "views")


class ZoneError(ValueError):
    """Configurazione della zona non valida: il messaggio dice quale riga correggere."""


@dataclass(frozen=True)
class Zone:
    country: str
    bbox: tuple[float, float, float, float]
    name: str = ""

    def contains(self, lon: float, lat: float) -> bool:
        w, s, e, n = self.bbox
        return w <= lon <= e and s <= lat <= n


def parse_bbox(text: str) -> tuple[float, float, float, float]:
    """«ovest,sud,est,nord» in gradi: quattro numeri dentro i limiti del globo, ovest < est e sud < nord."""
    try:
        w, s, e, n = (float(x) for x in text.split(","))
    except ValueError:
        raise ValueError("quattro numeri separati da virgola, ovest,sud,est,nord") from None
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90):      # falso anche con nan
        raise ValueError("coordinate fuori dai limiti o con ovest/est, sud/nord invertiti")
    return w, s, e, n


def country_from_env(env=None) -> str:
    env = os.environ if env is None else env
    country = (env.get(COUNTRY_ENV) or "IT").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise ZoneError(f"{COUNTRY_ENV}: serve un codice di due lettere, per esempio IT")
    return country


def from_env(env=None) -> Zone | None:
    """La zona dell'installazione, oppure None se non c'è un riquadro: si vede tutta la nazione."""
    env = os.environ if env is None else env
    box, name = (env.get(BBOX_ENV) or "").strip(), (env.get(NAME_ENV) or "").strip()
    if not box:
        if name:
            raise ZoneError(f"{NAME_ENV} è impostata ma manca {BBOX_ENV}: il nome da solo non limita nulla")
        return None
    if len(name) > NAME_MAX:
        raise ZoneError(f"{NAME_ENV}: al massimo {NAME_MAX} caratteri")
    try:
        bbox = parse_bbox(box)
    except ValueError as e:
        raise ZoneError(f"{BBOX_ENV}: {e}. Esempio: 8.498,44.679,11.421,46.627") from None
    return Zone(country_from_env(env), bbox, name)


def _points(coords):
    if isinstance(coords[0], (int, float)):
        yield coords
    else:
        for c in coords:
            yield from _points(c)


def touches(zone: Zone, regions: dict | None) -> bool:
    """Il riquadro sta sul territorio del paese, o a meno di MARGIN_DEG? Senza confini nel progetto non si può dire: vale sì.

    Serve a scoprire coordinate invertite o di un altro paese. Il margine lascia passare coste e isole, che i confini
    semplificati possono non avere: un riquadro valido non deve fermare l'avvio.
    """
    if not regions:
        return True
    w, s, e, n = zone.bbox
    wide = Zone(zone.country, (w - MARGIN_DEG, s - MARGIN_DEG, e + MARGIN_DEG, n + MARGIN_DEG))
    if any(wide.contains(p[0], p[1]) for f in regions["features"] for p in _points(f["geometry"]["coordinates"])):
        return True              # con questo margine un confine che attraversa il riquadro ha sempre un vertice dentro
    return bool(analysis.region_of((w + e) / 2, (s + n) / 2, regions))       # tutto dentro una regione


def check(zone: Zone | None, regions: dict | None) -> None:
    if zone and not touches(zone, regions):
        raise ZoneError(f"{BBOX_ENV}: il riquadro non tocca il territorio di {zone.country}. Controlla l'ordine "
                        f"ovest,sud,est,nord (prima la longitudine) e {COUNTRY_ENV}")


def searches_for(rows: list[dict], props: list[dict]) -> list[dict]:
    """Ricerche che riguardano questi siti: quelle sul paese, sulle loro regioni e su ciascun sito (issue #127)."""
    here = {"*"} | {p["id"] for p in props} | {((p.get("place") or {}).get("region") or {}).get("code") for p in props}
    return [r for r in rows if r["scope"] in here]


def open_facts(s: dict, props: list[dict]) -> dict:
    """Ricerche e centraline per i siti della zona. Ciò che l'istantanea non ha resta assente: un elenco vuoto
    direbbe «non ancora cercato» di ricerche che nessuno ha registrato."""
    out = {}
    if s.get("source_searches") is not None:
        out["source_searches"] = searches_for(s["source_searches"], props)
    if air := s.get("air_stations"):
        out["air_stations"] = {**air, "sites": sum("air_station" in p for p in props)} if air["performed"] else air
    return out


def split(features: list[dict], zone: Zone) -> tuple[list[dict], list[dict]]:
    """Siti dentro e fuori dal riquadro."""
    inside, outside = [], []
    for f in features:
        (inside if zone.contains(*f["geometry"]["coordinates"]) else outside).append(f)
    return inside, outside


def assumptions_of(summary: dict) -> Assumptions:
    """Carico e PUE con cui è stato fatto il calcolo, non quelli del codice di oggi."""
    a = summary.get("assumptions") or {}
    return Assumptions(**{k: Range(**a[k]) for k in ("load_factor", "pue") if k in a})


def collection(fc: dict, zone: Zone) -> dict:
    return {**fc, "features": split(fc["features"], zone)[0]}


def _keys(f: dict) -> tuple[str, str]:
    """Territorio e Comune di un sito, con le chiavi di web/gaps.js: codice o nome, e la provincia dove mancano le regioni."""
    place = f["properties"].get("place") or {}
    first, town = place.get("region") or place.get("province") or {}, place.get("municipality") or {}
    return first.get("code") or first.get("name") or "", town.get("code") or town.get("name") or ""


def areas(inside: list[dict], features: list[dict]) -> dict:
    """Siti mappati in tutto il paese per ogni territorio che ne ha almeno uno nel riquadro: quando sono di più di quelli
    nel riquadro la pagina dice che il territorio è tagliato. Solo conteggi, mai quali siti restano fuori."""
    here = {_keys(f) for f in inside}
    out = {a: {"sites": 0, "municipalities": {t: 0 for b, t in here if b == a and t}} for a, _ in here if a}
    for area, town in map(_keys, features):
        if area in out:
            out[area]["sites"] += 1
            if town in out[area]["municipalities"]:
                out[area]["municipalities"][town] += 1
    return out


def unplaced(outside: list[dict]) -> int:
    """Siti fuori dal riquadro di cui manca il territorio o il Comune: potrebbero stare in un territorio mostrato."""
    return sum(not all(_keys(f)) for f in outside)


def _by_region(inside, outside, a, ci, calibrated, regions):
    if not regions:
        return None
    where = {f["properties"]["id"]: analysis.region_of(*f["geometry"]["coordinates"], regions) for f in inside}
    return analysis.group(inside, lambda p: where[p["id"]], a=a, ci_g_kwh=ci, calibrated=calibrated, outside=outside)


def summary(s: dict, features: list[dict], zone: Zone, regions: dict | None = None) -> dict:
    """Riepilogo dei soli siti nel riquadro. `features` sono tutti i siti del paese: quelli fuori servono alla forbice."""
    inside, outside = split(features, zone)
    a, ci, cal = assumptions_of(s), s["carbon_intensity_g_kwh"], bool(s.get("national_it_mw_reference"))
    tot = analysis.subtotal(inside, a, ci, cal, outside)
    powers = analysis.subset_powers(inside, outside) if cal else {f["properties"]["id"]: Range(**f["properties"]["it_mw"]) for f in inside}
    twh = total_energy(powers, {f["properties"]["id"]: analysis.declared_pue(f) for f in inside}, a, False,
                       analysis.declared_energies(inside)).scale(1e-6)
    props = [f["properties"] for f in inside]
    ids = {p["id"] for p in props}
    # il totale nazionale rifatto dai siti, non quello arrotondato del riepilogo
    rest = [analysis.unattributed_feature(s["unattributed_it_mw"])] if s.get("unattributed_it_mw") else []
    nation = analysis.subtotal(features + rest, a, ci, cal)["tco2_y"]["central"]
    out = {
        # conteggi della lettura di tutto il paese: in una zona direbbero il falso
        **{k: v for k, v in s.items() if k not in NATIONAL_COUNTS},
        **open_facts(s, props),
        "sites": len(inside),
        "sites_by_kind": {k: sum(p["kind"] == k for p in props) for k in ("building", "campus", "point")},
        "total_it_mw": tot["it_mw"], "total_twh_y": twh.round(4),
        "total_mtco2_y": {k: round(v / 1e6, 6) for k, v in tot["tco2_y"].items()},
        "sites_capped": [i for i in s.get("sites_capped") or [] if i in ids],
        # la potenza non attribuita e la copertura di OSM sono dati nazionali: nessuno dice quanto ne tocchi alla zona
        "unattributed_it_mw": 0.0, "unattributed_by_reason": {}, "coverage": None,
        "zone": {
            "name": zone.name, "bbox": list(zone.bbox), "country": zone.country,
            "by_region": _by_region(inside, outside, a, ci, cal, regions),
            "areas": areas(inside, features), "unplaced_outside": unplaced(outside),
            # quello che serve alla pagina per la forbice di un elenco filtrato
            "outside_it_mw": analysis.power_sum(outside),
            "national": {"sites": len(features), "total_mtco2_y": s["total_mtco2_y"],
                         "share": round(tot["tco2_y"]["central"] / nation, 4) if nation else None},
        },
    }
    if "cited" in s:
        out["cited"] = cited.count(inside)
    if s.get("service"):
        out["service"] = {**s["service"], "not_in_service": [i for i in s["service"]["not_in_service"] if i in ids], "unused": []}
        out["not_in_service_it_mw"] = {i: mw for i, mw in (s.get("not_in_service_it_mw") or {}).items() if i in ids}
    if (s.get("verification") or {}).get("performed"):
        st = [(p.get("verification") or {}).get("status", "non verificabile") for p in props]
        out["verification"] = {**s["verification"], "by_status": {k: st.count(k) for k in s["verification"]["by_status"]},
                               "openings_used": [i for i in s["verification"].get("openings_used") or [] if i in ids]}
    if (s.get("criticality") or {}).get("performed"):
        sig = [[x["code"] for x in (p.get("criticality") or {}).get("signals", [])] for p in props]
        out["criticality"] = {**s["criticality"], "by_signal": {k: sum(k in x for x in sig) for k in s["criticality"]["by_signal"]},
                              "none": sum(not x for x in sig)}
    if s.get("declared_power"):
        used = [p for p in props if (p.get("declared") or {}).get("status") == "used"]
        out["declared_power"] = {"reference_date": s["declared_power"].get("reference_date"), "sites_used": len(used),
                                 "it_mw": round(sum(p["it_mw"]["central"] for p in used), 1)}
    if (s.get("carbon_intensity_regional") or {}).get("performed"):
        here = sum(bool(analysis.region_code_of(*f["geometry"]["coordinates"], regions)) for f in inside)
        out["carbon_intensity_regional"] = {**s["carbon_intensity_regional"], "sites": here, "outside_regions": len(inside) - here}
    if s.get("changes"):         # di un sito sparito da OSM non resta la posizione: nella zona non si può contare
        kinds = [(p.get("change") or {}).get("kind") for p in props]
        out["changes"] = {**s["changes"], "new": kinds.count("nuovo"), "status_changed": kinds.count("stato_cambiato"), "gone": None}
    return out


def analyse(an: dict, s: dict, features: list[dict], zone: Zone, regions: dict | None = None) -> dict:
    """Aggregati dei soli siti nel riquadro. Sensibilità e scenari riguardano il totale nazionale e non si riportano."""
    inside, outside = split(features, zone)
    a, ci, cal = assumptions_of(s), s["carbon_intensity_g_kwh"], bool(an["calibrated"])
    kw = {"a": a, "ci_g_kwh": ci, "calibrated": cal, "outside": outside}
    total = analysis.subtotal(inside, a, ci, cal, outside)
    return {
        **{k: an[k] for k in ("country", "generated_at", "calibrated", "limits", "sources", "license") if k in an},
        "zone": {"name": zone.name, "bbox": list(zone.bbox)},
        "total": total, "mapped": total,
        "by_operator": analysis.by_operator(inside, **kw),
        "by_kind": analysis.group(inside, lambda p: p["kind"], **kw),
        "by_confidence": analysis.group(inside, lambda p: p["confidence"], **kw),
        "by_region": _by_region(inside, outside, a, ci, cal, regions),
        "concentration": analysis.concentration(inside, ANALYSIS["top_n"]),
    }
