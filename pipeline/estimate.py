"""Motore di stima deterministico: potenza IT -> energia -> emissioni.

emissioni (tCO2/anno) = potenza IT (MW) × fattore di carico × PUE × 8760 h × intensità (gCO2/kWh) / 1000
"""
from __future__ import annotations

from .config import CALIBRATION, DECLARED, HOURS_PER_YEAR, Assumptions, Range
from .declared import IDLE, refute
from .osm import Site

CONFIDENCE = {"building": "media", "campus": "bassa", "point": "molto bassa"}
ZERO = Range(0.0, 0.0, 0.0)


def raw_power_mw(site: Site, a: Assumptions) -> Range:
    """Potenza IT stimata dalla sola superficie, prima di ogni calibrazione: quella del contorno OSM o, dove il contorno è
    più grande del data center, quella documentata (issue #199)."""
    area = site.area_m2 or site.footprint_m2
    if site.kind == "point":
        return a.point_mw
    if site.kind == "campus":
        floor_m2 = area * a.campus_coverage
    else:
        floor_m2 = area * (site.levels or a.default_levels)
    return a.density_kw_m2.scale(floor_m2 / 1000)  # kW -> MW


def energy_mwh(power_mw: Range, a: Assumptions, pue: float | None = None) -> Range:
    """Energia annua. Con un PUE dichiarato dal sito si usa quello al posto della forbice ipotizzata."""
    p = Range(pue, pue, pue) if pue else a.pue
    return Range(
        power_mw.low * a.load_factor.low * p.low * HOURS_PER_YEAR,
        power_mw.central * a.load_factor.central * p.central * HOURS_PER_YEAR,
        power_mw.high * a.load_factor.high * p.high * HOURS_PER_YEAR,
    )


def emissions_tco2(mwh: Range, ci_g_kwh: float) -> Range:
    return mwh.scale(ci_g_kwh / 1000)


def declared_range(mw: float) -> Range:
    """Forbice attorno a una potenza dichiarata idonea: stretta, perché il valore è documentato."""
    d = DECLARED["range"]
    return Range(mw * (1 - d), mw, mw * (1 + d))


def declared_energy_range(mwh: float) -> Range:
    """Forbice attorno a un consumo annuo dichiarato idoneo (issue #126)."""
    d = DECLARED["energy_range"]
    return Range(mwh * (1 - d), mwh, mwh * (1 + d))


def feature(s: Site, p: Range, ci_g_kwh: float, a: Assumptions, declared: dict | None = None,
            calibration: dict | None = None, energy: Range | None = None) -> dict:
    used = declared is not None and declared["status"] == "used"
    mwh = energy or energy_mwh(p, a, declared["pue"] if used else None)
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [round(s.lon, 6), round(s.lat, 6)]},
        "properties": {
            "id": s.osm_id, "name": s.name, "operator": s.operator, "kind": s.kind,
            "footprint_m2": round(s.footprint_m2), "levels": s.levels,
            "it_mw": p.round(3), "mwh_y": mwh.round(0), "tco2_y": emissions_tco2(mwh, ci_g_kwh).round(0),
            # intensità della rete usata per questo sito: nazionale, o regionale dove c'è (issue #14)
            "ci_g_kwh": round(ci_g_kwh, 1),
            "confidence": "alta" if used else CONFIDENCE[s.kind], "osm_url": s.osm_url,
            "onsite_generation": s.onsite,
            "declared": declared,
            # da dove viene il numero (Fase A): geometria, fattore di calibrazione, eventuale massimo documentato
            "calibration": calibration,
        },
    }


def total_energy(powers: dict[str, Range], pues: dict[str, float | None], a: Assumptions, calibrated: bool,
                 energy: dict[str, Range] | None = None) -> Range:
    """Energia totale con la regola nazionale, sito per sito per rispettare i PUE dichiarati.

    Con la calibrazione la potenza di ogni sito vale come dato (valore centrale) e la forbice viene solo
    da carico e PUE; senza, contano anche i valori bassi e alti della potenza.
    Un sito in `energy` porta il suo consumo dichiarato, con la sua forbice (issue #126).
    """
    lo = ce = hi = 0.0
    for i, p in powers.items():
        q = Range(p.central, p.central, p.central) if calibrated else p
        e = (energy or {}).get(i) or energy_mwh(q, a, pues.get(i))
        lo, ce, hi = lo + e.low, ce + e.central, hi + e.high
    return Range(lo, ce, hi)


def total_emissions(powers: dict[str, Range], pues: dict[str, float | None], a: Assumptions, calibrated: bool,
                    ci: dict[str, float], energy: dict[str, Range] | None = None) -> Range:
    """Emissioni totali (t CO2/anno) sito per sito, ciascuno con la sua intensità della rete (issue #14)."""
    lo = ce = hi = 0.0
    for i, p in powers.items():
        e = emissions_tco2(total_energy({i: p}, pues, a, calibrated, energy), ci[i])
        lo, ce, hi = lo + e.low, ce + e.central, hi + e.high
    return Range(lo, ce, hi)


UNATTRIBUTED = "__non_attribuita__"


def allocate(raw: dict[str, Range], fixed: dict[str, Range], k: float, declared: dict,
             max_factor: float | None, assumed: dict[str, float] | None = None,
             ) -> tuple[dict[str, Range], dict[str, dict], dict[str, float]]:
    """Potenza di ogni sito dalla geometria e dal fattore k, con i suoi limiti. Funzione pura.

    - Con `max_factor`, nessun sito riceve più di `max_factor` volte la sua stima geometrica.
    - Un massimo documentato (`cap`, issue #103) è il limite alto della forbice, non il valore più probabile: se il
      valore alto lo supera, tutta la forbice si riduce nella stessa proporzione (issue #197).
    - `assumed`: potenze centrali supposte da uno scenario di sensibilità, mai dalla stima principale. Non sono
      massimi: spostano il centro e la forbice si riduce nella stessa proporzione.
    La potenza tolta al valore centrale non va agli altri siti: è la quota non attribuita, divisa per motivo.
    Restituisce (potenze, scomposizione per sito, MW non attribuiti per motivo).
    """
    powers, breakdown = {}, {}
    left = {"documented_limits": 0.0, "max_site_factor": 0.0, "scenario_assumption": 0.0}
    for i, r in raw.items():
        if i in fixed:
            powers[i] = fixed[i]
            continue
        f = min(k, max_factor) if max_factor is not None and k > 1 else k
        p = r.scale(f)
        left["max_site_factor"] += r.central * (k - f)
        d = declared.get(i) or {}
        cap = d["it_mw"] if d.get("cap") else None
        capped = cap is not None and p.central > cap
        limited, scale = cap is not None and p.high > cap, None
        if limited:
            scale = cap / p.high
            left["documented_limits"] += p.central * (1 - scale)
            p = Range(p.low * scale, p.central * scale, cap)
        target = (assumed or {}).get(i)
        if target is not None and p.central > target:
            left["scenario_assumption"] += p.central - target
            p = p.scale(target / p.central)
        powers[i] = p
        breakdown[i] = {"geometry_mw": round(r.central, 3), "factor": round(f, 3), "calibrated_mw": round(r.central * f, 3),
                        "capped_at_mw": cap if capped else None,
                        "cap_value_type": d.get("value_type") if capped else None,
                        # il massimo ferma la forbice anche quando il valore centrale è già sotto
                        "range_limit_mw": cap if limited else None,
                        # di quanto il massimo ha ridotto i tre valori; le istantanee prima della #197 non hanno il campo
                        "range_scale": None if scale is None else round(scale, 4)}
    return powers, breakdown, left


def estimate(sites: list[Site], ci_g_kwh: float, a: Assumptions, national_it_mw: float | None = None,
             excluded: frozenset[str] | set[str] = frozenset(), declared: dict | None = None,
             max_factor: float | None = CALIBRATION["max_site_factor"],
             site_ci: dict[str, float] | None = None, assumed: dict[str, float] | None = None,
             energy: dict[str, float] | None = None,
             idle: frozenset[str] | set[str] = frozenset()) -> tuple[list[dict], dict]:
    """Stima per sito e totale nazionale.

    I siti con una potenza dichiarata idonea (issue #5) usano quel valore, con una forbice stretta.
    Se è noto il totale nazionale di potenza IT (national_it_mw), la quota residua (totale meno i
    dichiarati) si ripartisce fra gli altri siti in proporzione alla stima geometrica: OSM decide
    allora solo come il residuo si RIPARTISCE. I dichiarati non si riscalano mai. Se superano il
    totale nazionale, gli altri restano alla stima geometrica e il riepilogo segnala l'incoerenza.

    I siti in `excluded` (smentiti dal satellite) restano in elenco a zero e non partecipano né alla
    somma né alla ripartizione.

    I siti in `idle` (non ancora in funzione alla data dello scenario, issue #140) restano in elenco a zero, ma
    partecipano alla ripartizione: la loro parte diventa quota non attribuita, così gli altri siti non cambiano.

    `assumed` serve solo agli scenari di sensibilità (vedi `allocate`).
    `site_ci` dà l'intensità della rete per sito (regionale, issue #14); un sito che non c'è usa `ci_g_kwh`.
    `energy` dà il consumo annuo dichiarato (MWh) dei siti che ne hanno uno idoneo: prende il posto dell'energia
    calcolata, mentre potenza, calibrazione e affidabilità restano le stesse (issue #126).
    """
    site_ci = site_ci or {}
    ci = {s.osm_id: site_ci.get(s.osm_id, ci_g_kwh) for s in sites}
    declared = declared or {}
    active = [s for s in sites if s.osm_id not in excluded]
    fixed = {s.osm_id: declared_range(declared[s.osm_id]["it_mw"]) for s in active
             if declared.get(s.osm_id, {}).get("status") == "used"}
    raw = {s.osm_id: raw_power_mw(s, a) for s in active}
    raw_total = sum(p.central for p in raw.values())
    raw_others = sum(p.central for i, p in raw.items() if i not in fixed)
    declared_mw = sum(p.central for p in fixed.values())
    incoherent = bool(national_it_mw) and declared_mw > national_it_mw
    residual = national_it_mw - declared_mw if national_it_mw else None
    k = residual / raw_others if national_it_mw and not incoherent and raw_others > 0 else 1.0
    powers, breakdown, left = allocate(raw, fixed, k, declared, max_factor, assumed)
    removed = {i: powers.pop(i).central for i in sorted(idle) if i in powers}
    breakdown = {i: b for i, b in breakdown.items() if i not in removed}
    left["not_in_service"] = sum(removed.values())
    if not national_it_mw:      # nessun totale da ripartire: ciò che un limite toglie era solo una stima troppo alta
        left = dict.fromkeys(left, 0.0)
    unattributed = sum(left.values())
    # un sito smentito o non ancora in funzione non ha potenza e resta a zero anche con un consumo dichiarato
    known = {i: declared_energy_range(mwh) for i, mwh in (energy or {}).items() if i in powers}
    # il dato dichiarato di un sito non in funzione serve a sapere quanta potenza togliere, ma il sito non lo usa
    shown = refute(declared, removed.keys(), IDLE)
    features = [feature(s, powers.get(s.osm_id, ZERO), ci[s.osm_id], a, shown.get(s.osm_id), breakdown.get(s.osm_id),
                        known.get(s.osm_id)) for s in sites]

    # Totale: con calibrazione la potenza è un dato, l'incertezza resta su carico e PUE.
    calibrated = bool(national_it_mw)
    # La potenza non attribuita resta nel totale nazionale, con le ipotesi generali di carico e PUE.
    counted = {**powers, UNATTRIBUTED: Range(unattributed, unattributed, unattributed)} if unattributed else powers
    central = sum(p.central for p in counted.values())
    total_p = Range(central, central, central) if calibrated else Range(
        sum(p.low for p in counted.values()), central, sum(p.high for p in counted.values()))
    pues = {i: declared[i]["pue"] for i in fixed}
    total_mwh = total_energy(counted, pues, a, calibrated, known)
    summary = {
        "sites_by_kind": {kd: sum(1 for s in sites if s.kind == kd) for kd in ("building", "campus", "point")},
        "raw_it_mw_from_geometry": round(raw_total, 1),
        "national_it_mw_reference": national_it_mw,
        "calibration_factor_k": round(k, 3),
        # Fase A: potenza del totale nazionale tolta ai siti mappati dai limiti, e per quale motivo. Non è potenza
        # «mancante» nota: è la parte della ripartizione che nessun dato permette di assegnare.
        "unattributed_it_mw": round(unattributed, 1),
        "unattributed_by_reason": {why: round(mw, 1) for why, mw in left.items() if mw},
        # siti non ancora in funzione alla data dello scenario, con la potenza che la ripartizione dava loro
        "not_in_service_it_mw": {i: round(mw, 1) for i, mw in removed.items()},
        "sites_capped": sorted(i for i, b in breakdown.items() if b["range_limit_mw"] is not None),
        "max_site_factor": max_factor,
        "declared_power": {"sites_used": len(fixed.keys() - removed.keys()),
                           "it_mw": round(sum(p.central for i, p in fixed.items() if i not in removed), 1),
                           "residual_it_mw": None if residual is None else round(residual, 1),
                           "exceeds_national_total": incoherent},
        "total_it_mw": total_p.round(1),
        "total_twh_y": total_mwh.scale(1e-6).round(2),
        # la quota non attribuita non ha una regione: usa l'intensità nazionale
        "total_mtco2_y": total_emissions(counted, pues, a, calibrated, {**ci, UNATTRIBUTED: ci_g_kwh}, known).scale(1e-6).round(2),
    }
    return features, summary
