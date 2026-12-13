"""Motore di stima deterministico: potenza IT -> energia -> emissioni.

emissioni (tCO2/anno) = potenza IT (MW) × fattore di carico × PUE × 8760 h × intensità (gCO2/kWh) / 1000
"""
from __future__ import annotations

from .config import HOURS_PER_YEAR, Assumptions, Range
from .osm import Site

CONFIDENCE = {"building": "media", "campus": "bassa", "point": "molto bassa"}
ZERO = Range(0.0, 0.0, 0.0)


def raw_power_mw(site: Site, a: Assumptions) -> Range:
    """Potenza IT stimata dalla sola geometria OSM, prima di ogni calibrazione."""
    if site.kind == "point":
        return a.point_mw
    if site.kind == "campus":
        floor_m2 = site.footprint_m2 * a.campus_coverage
    else:
        floor_m2 = site.footprint_m2 * (site.levels or a.default_levels)
    return a.density_kw_m2.scale(floor_m2 / 1000)  # kW -> MW


def energy_mwh(power_mw: Range, a: Assumptions) -> Range:
    return Range(
        power_mw.low * a.load_factor.low * a.pue.low * HOURS_PER_YEAR,
        power_mw.central * a.load_factor.central * a.pue.central * HOURS_PER_YEAR,
        power_mw.high * a.load_factor.high * a.pue.high * HOURS_PER_YEAR,
    )


def emissions_tco2(mwh: Range, ci_g_kwh: float) -> Range:
    return mwh.scale(ci_g_kwh / 1000)


def feature(s: Site, p: Range, ci_g_kwh: float, a: Assumptions) -> dict:
    mwh = energy_mwh(p, a)
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [round(s.lon, 6), round(s.lat, 6)]},
        "properties": {
            "id": s.osm_id, "name": s.name, "operator": s.operator, "kind": s.kind,
            "footprint_m2": round(s.footprint_m2), "levels": s.levels,
            "it_mw": p.round(3), "mwh_y": mwh.round(0), "tco2_y": emissions_tco2(mwh, ci_g_kwh).round(0),
            "confidence": CONFIDENCE[s.kind], "osm_url": s.osm_url,
            "onsite_generation": s.onsite,
        },
    }


def estimate(sites: list[Site], ci_g_kwh: float, a: Assumptions, national_it_mw: float | None = None,
             excluded: frozenset[str] | set[str] = frozenset()) -> tuple[list[dict], dict]:
    """Stima per sito e totale nazionale.

    Se è noto il totale nazionale di potenza IT (national_it_mw), le stime centrali
    dei siti vengono riscalate perché la loro somma coincida con quel totale: OSM
    decide allora solo come la potenza si RIPARTISCE tra i siti. Il fattore k
    riportato nel riepilogo misura quanto le densità ipotizzate si discostano.

    I siti in `excluded` (smentiti dal satellite) restano in elenco a zero e non
    partecipano né alla somma né alla ripartizione.
    """
    active = [s for s in sites if s.osm_id not in excluded]
    raw = {s.osm_id: raw_power_mw(s, a) for s in active}
    raw_total = sum(p.central for p in raw.values())
    k = national_it_mw / raw_total if national_it_mw and raw_total > 0 else 1.0
    features = [feature(s, raw[s.osm_id].scale(k) if s.osm_id in raw else ZERO, ci_g_kwh, a) for s in sites]

    # Totale nazionale: con calibrazione la potenza è un dato, l'incertezza resta su carico e PUE.
    if national_it_mw:
        total_p = Range(national_it_mw, national_it_mw, national_it_mw)
    else:
        total_p = Range(sum(p.low for p in raw.values()), raw_total, sum(p.high for p in raw.values()))
    total_mwh = energy_mwh(total_p, a)
    summary = {
        "sites_by_kind": {kd: sum(1 for s in sites if s.kind == kd) for kd in ("building", "campus", "point")},
        "raw_it_mw_from_geometry": round(raw_total, 1),
        "national_it_mw_reference": national_it_mw,
        "calibration_factor_k": round(k, 3),
        "total_it_mw": total_p.round(1),
        "total_twh_y": total_mwh.scale(1e-6).round(2),
        "total_mtco2_y": emissions_tco2(total_mwh, ci_g_kwh).scale(1e-6).round(2),
    }
    return features, summary
