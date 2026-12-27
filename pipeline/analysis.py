"""Analisi dei risultati di un'esecuzione (issue #22): aggregati, sensibilità alle ipotesi, controlli
sui valori e confronto con l'esecuzione precedente.

Tutte funzioni pure: ricevono siti, stime e ipotesi e restituiscono dizionari. Nessun modello entra
qui: l'analisi è calcolo. I valori centrali degli aggregati sommano al totale dei siti mappati; quelli bassi e alti
no, perché ogni gruppo tiene conto di quanto può muoversi il resto del paese (subset_powers, issue #115).
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import replace

from .config import ANALYSIS, Assumptions, Range
from .estimate import estimate, total_emissions
from .osm import Site

UNATTRIBUTED = "non attribuito"
KINDS = ("building", "campus", "point")
CONFIDENCES = ("alta", "media", "bassa", "molto bassa")

# Forme societarie tolte dal nome dell'operatore prima del confronto: "Aruba S.p.A." e "Aruba" sono lo stesso.
LEGAL_FORMS = re.compile(
    r"\b(s\.?\s?p\.?\s?a|s\.?\s?r\.?\s?l|s\.?\s?a\.?\s?s|s\.?\s?n\.?\s?c|soc\.?\s?coop|ltd|limited|inc|corp|corporation"
    r"|gmbh|ag|sa|sas|bv|nv|plc|llc|co)\.?$")


# ---------- somme con forbice ----------

def power_sum(features: list[dict]) -> dict:
    """Somma semplice delle potenze IT basse, centrali e alte."""
    return {k: round(sum(f["properties"]["it_mw"][k] for f in features), 6) for k in ("low", "central", "high")}


def subset_powers(features: list[dict], outside: list[dict] = ()) -> dict[str, Range]:
    """Potenze da usare nella somma di una parte dei siti quando il totale nazionale è noto (issue #115).

    Il totale dei siti è un dato: una parte può valere di più solo se il resto vale di meno, e viceversa. La somma
    della parte sta quindi fra max(somma dei bassi, totale − alti del resto) e min(somma degli alti, totale − bassi del
    resto). Senza resto la potenza è il dato nazionale; con un solo sito fra molti vale la forbice del sito.
    Lo scarto dal valore centrale si divide fra i siti in proporzione alla forbice di ciascuno.
    """
    p, r = power_sum(features), power_sum(outside)
    down, up = p["central"] - p["low"], p["high"] - p["central"]
    down = min(1.0, (r["high"] - r["central"]) / down) if down > 0 else 0.0
    up = min(1.0, (r["central"] - r["low"]) / up) if up > 0 else 0.0
    out = {}
    for f in features:
        q = f["properties"]["it_mw"]
        out[f["properties"]["id"]] = Range(q["central"] - down * (q["central"] - q["low"]), q["central"],
                                           q["central"] + up * (q["high"] - q["central"]))
    return out


def subtotal(features: list[dict], a: Assumptions, ci_g_kwh: float, calibrated: bool, outside: list[dict] = ()) -> dict:
    """Somma delle emissioni (t CO2/anno) di un gruppo di siti.

    `outside` sono gli altri siti del paese. Con la calibrazione limitano la forbice della potenza (subset_powers):
    senza altri siti è la regola del totale nazionale, dove la potenza è un dato e contano solo carico e PUE.
    Senza calibrazione si sommano i valori bassi e alti della potenza. È la stessa regola della pagina (web/sums.js).
    """
    powers = subset_powers(features, outside) if calibrated else \
        {f["properties"]["id"]: Range(**f["properties"]["it_mw"]) for f in features}
    p = Range(*(sum(getattr(q, k) for q in powers.values()) for k in ("low", "central", "high")))
    # ogni sito con la sua intensità della rete (regionale dove c'è, issue #14)
    ci = {f["properties"]["id"]: f["properties"].get("ci_g_kwh") or ci_g_kwh for f in features}
    t = total_emissions(powers, {f["properties"]["id"]: declared_pue(f) for f in features}, a, False, ci, declared_energies(features))
    return {"it_mw": p.round(1), "tco2_y": t.round(0)}


def unattributed_feature(mw: float) -> dict:
    """Quota del totale nazionale non attribuita a siti mappati (Fase A), come pseudo-sito per le somme."""
    return {"properties": {"id": "__non_attribuita__", "it_mw": {"low": mw, "central": mw, "high": mw}, "declared": None}}


def declared_pue(f: dict) -> float | None:
    d = f["properties"].get("declared")
    return d["pue"] if d and d["status"] == "used" else None


def declared_energies(features: list[dict]) -> dict[str, Range]:
    """Energia dei siti con un consumo dichiarato usato nella stima (issue #126): quella già scritta nel sito."""
    props = [f["properties"] for f in features]
    return {p["id"]: Range(**p["mwh_y"]) for p in props if (p.get("declared_energy") or {}).get("status") == "used"}


def group(features: list[dict], key, label=None, a: Assumptions | None = None, ci_g_kwh: float = 0.0,
          calibrated: bool = False, outside: list[dict] = ()) -> list[dict]:
    """Aggrega i siti per chiave. Chiave vuota → «non attribuito»: nessun sito sparisce.

    La forbice di ogni gruppo tiene conto degli altri siti del paese (subset_powers): i valori centrali dei gruppi
    sommano al totale, quelli bassi e alti no, perché i gruppi non possono stare tutti al minimo o al massimo insieme."""
    a = a or Assumptions()
    groups: dict[str, list[dict]] = defaultdict(list)
    for f in features:
        groups[key(f["properties"]) or UNATTRIBUTED].append(f)
    total = sum(f["properties"]["it_mw"]["central"] for f in features) or 1.0
    out = []
    for k, fs in groups.items():
        ids = {f["properties"]["id"] for f in fs}
        s = subtotal(fs, a, ci_g_kwh, calibrated, [f for f in features if f["properties"]["id"] not in ids] + list(outside))
        out.append({"key": k, "label": label(k, fs) if label else k, "sites": len(fs), **s,
                     "share": round(sum(f["properties"]["it_mw"]["central"] for f in fs) / total, 4)})
    out.sort(key=lambda g: (g["key"] == UNATTRIBUTED, -g["tco2_y"]["central"], g["key"]))
    return out


# ---------- operatori ----------

def normalize_operator(name: str | None) -> str:
    """Chiave di confronto: minuscole, senza accenti, punteggiatura e forma societaria. Vuota se manca."""
    if not name:
        return ""
    # si tolgono gli accenti e i simboli, non le lettere: un nome cinese o cirillico resta una chiave distinta
    s = "".join(c for c in unicodedata.normalize("NFKD", name) if not "\u0300" <= c <= "\u036f"
                and (c.isascii() or c.isalnum() or unicodedata.category(c)[0] == "M")).lower()
    s = re.sub(r"[,;:()\"'’`]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .-&")
    for _ in range(2):                                   # "Foo S.p.A. Ltd" → due forme di seguito
        s = LEGAL_FORMS.sub("", s).strip(" .-&")
    return re.sub(r"[.\-]", " ", s).replace("  ", " ").strip()


def _operator_label(key: str, features: list[dict]) -> str:
    """Nome mostrato: la grafia più frequente fra quelle che danno la stessa chiave (a pari merito la più corta)."""
    if key == UNATTRIBUTED:
        return UNATTRIBUTED
    counts: dict[str, int] = defaultdict(int)
    for f in features:
        counts[f["properties"]["operator"]] += 1
    return min(counts, key=lambda n: (-counts[n], len(n), n))


def by_operator(features: list[dict], **kw) -> list[dict]:
    return group(features, lambda p: normalize_operator(p.get("operator")), _operator_label, **kw)


# ---------- regioni ----------

def _in_ring(x: float, y: float, ring: list) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1], strict=True):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _in_polygon(x: float, y: float, rings: list) -> bool:
    return _in_ring(x, y, rings[0]) and not any(_in_ring(x, y, h) for h in rings[1:])


def region_code_of(lon: float, lat: float, regions: dict | None) -> str:
    """Codice ISO 3166-2 della regione che contiene il punto, o stringa vuota."""
    for f in (regions or {}).get("features", []):
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        if any(_in_polygon(lon, lat, p) for p in polys):
            return f["properties"].get("region_code", "")
    return ""


def region_of(lon: float, lat: float, regions: dict | None) -> str:
    """Regione che contiene il punto, o stringa vuota se nessuna (costa approssimata, confine, mare)."""
    for f in (regions or {}).get("features", []):
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        if any(_in_polygon(lon, lat, p) for p in polys):
            return f["properties"]["region"]
    return ""


# ---------- concentrazione ----------

def concentration(features: list[dict], n: int) -> dict:
    """Quota delle emissioni centrali stimate dovuta ai primi n siti."""
    vals = sorted((f["properties"]["tco2_y"]["central"] for f in features), reverse=True)
    total = sum(vals)
    return {"top": n, "sites": len(vals), "share": round(sum(vals[:n]) / total, 4) if total else 0.0}


# ---------- sensibilità ----------

SENSITIVITY_PARAMS = ("density_kw_m2", "load_factor", "pue", "campus_coverage", "point_mw")


def _pinned(a: Assumptions, param: str, value: float) -> Assumptions:
    """Ipotesi con tutte le forbici chiuse sul valore centrale e un solo parametro sul valore dato.

    Densità e potenza dei punti tengono invece la proporzione fra basso, centrale e alto: un massimo documentato riduce la
    stima guardando il valore alto (issue #197), e senza forbice tornerebbe a essere il valore centrale. Le letture usano
    solo i valori centrali.
    """
    shaped = ("density_kw_m2", "point_mw")
    fixed = {k: Range(v.central, v.central, v.central) for k, v in vars(a).items() if isinstance(v, Range) and k not in shaped}
    r = getattr(a, param)
    given = r.scale(value / r.central) if param in shaped else Range(value, value, value) if isinstance(r, Range) else value
    return replace(a, **{**fixed, param: given})


def _central(a: Assumptions, param: str) -> float:
    v = getattr(a, param)
    return v.central if isinstance(v, Range) else v


def _bounds(a: Assumptions, param: str) -> tuple[float, float]:
    v = getattr(a, param)
    return (v.low, v.high) if isinstance(v, Range) else ANALYSIS["campus_coverage_bounds"]


def _reading(sites: list[Site], ci: float, a: Assumptions, national_mw: float | None, excluded, declared=None,
             site_ci=None, energy=None, idle=frozenset()) -> dict:
    features, summary = estimate(sites, ci, a, national_mw, excluded, declared, site_ci=site_ci, energy=energy, idle=idle)
    total = sum(f["properties"]["tco2_y"]["central"] for f in features)
    if summary["unattributed_it_mw"]:   # la quota non attribuita fa parte del totale (Fase A)
        total += subtotal([unattributed_feature(summary["unattributed_it_mw"])], a, ci, bool(national_mw))["tco2_y"]["central"]
    by_kind = {k: sum(f["properties"]["tco2_y"]["central"] for f in features if f["properties"]["kind"] == k) for k in KINDS}
    return {"tco2_y": round(total), "share_by_kind": {k: round(v / total, 4) if total else 0.0 for k, v in by_kind.items()},
            "top_share": concentration(features, ANALYSIS["top_n"])["share"]}


def sensitivity(sites: list[Site], ci: float, a: Assumptions, national_mw: float | None,
                excluded: frozenset[str] = frozenset(), declared: dict | None = None, site_ci=None,
                energy: dict[str, float] | None = None, idle: frozenset[str] = frozenset()) -> list[dict]:
    """Un'ipotesi alla volta dal valore basso a quello alto, le altre al centrale, con e senza calibrazione.

    Con la calibrazione densità, copertura del campus e potenza dei punti spostano solo la ripartizione:
    il totale resta quello nazionale. Carico e PUE spostano il totale in entrambi i casi.
    """
    out = []
    for param in SENSITIVITY_PARAMS:
        lo, hi = _bounds(a, param)
        row = {"param": param, "low": lo, "high": hi}
        for mode, ref in (("uncalibrated", None), ("calibrated", national_mw)):
            if mode == "calibrated" and not national_mw:
                continue
            values = (("low", lo), ("central", _central(a, param)), ("high", hi))
            row[mode] = {side: _reading(sites, ci, _pinned(a, param, v), ref, excluded, declared, site_ci, energy, idle)
                         for side, v in values}
        out.append(row)
    return out


# ---------- scenari di sensibilità su un sito (issue #103) ----------

def scenarios(defs, sites: list[Site], features: list[dict], summary: dict, ci: float, a: Assumptions,
              national_mw: float | None, excluded: frozenset[str] = frozenset(), declared: dict | None = None,
              site_ci: dict | None = None, no2_min_mw: float | None = None, min_footprint_m2: float = 0,
              energy: dict[str, float] | None = None, idle: frozenset[str] = frozenset()) -> list[dict]:
    """Rifà la stima con la potenza supposta da ogni scenario e la confronta con quella principale.

    Siti, calibrazione, dati dichiarati, carico, PUE e intensità sono gli stessi: la differenza viene solo
    dall'ipotesi. La stima principale non cambia: il sito riceve solo il campo `sensitivity`, con i due valori.
    Uno scenario che non cambia nulla (sito assente, smentito, non ancora in funzione, con potenza installata o già sotto) non esce.
    """
    from .criticality import signals

    if not national_mw:      # l'ipotesi riguarda la ripartizione di un totale nazionale
        return []
    base = {f["properties"]["id"]: f["properties"] for f in features}
    out = []
    for d in defs:
        p = base.get(d["osm_id"])
        if p is None or d["osm_id"] in excluded or d["osm_id"] in idle:
            continue
        alt, s = estimate(sites, ci, a, national_mw, excluded, declared, site_ci=site_ci,
                          assumed={d["osm_id"]: d["it_mw"]}, energy=energy, idle=idle)
        q = next(f["properties"] for f in alt if f["properties"]["id"] == d["osm_id"])
        moved = p["it_mw"]["central"] - q["it_mw"]["central"]
        if moved <= 0:
            continue
        side = lambda x, t: {"it_mw": x["it_mw"], "mwh_y": x["mwh_y"], "tco2_y": x["tco2_y"],  # noqa: E731
                             "unattributed_it_mw": t["unattributed_it_mw"], "total_it_mw": t["total_it_mw"],
                             "total_mtco2_y": t["total_mtco2_y"]}
        row = {**d, "kind": "ipotesi", "moved_mw": round(moved, 1), "baseline": side(p, summary), "scenario": side(q, s)}
        if p.get("criticality") and no2_min_mw is not None:
            q = {**q, "verification": p.get("verification")}      # stessa osservazione, altra potenza
            codes = {x["code"] for x in signals(q, None, no2_min_mw, min_footprint_m2)}
            row["scenario"]["signals"] = [x["code"] for x in p["criticality"]["signals"] if x["code"] in codes or x["code"] == "aria"]
            row["baseline"]["signals"] = [x["code"] for x in p["criticality"]["signals"]]
        p["sensitivity"] = {k: row[k] for k in ("id", "version", "name", "name_en", "reason", "reason_en", "source_url",
                                                "it_mw", "moved_mw")} | {"scenario_it_mw": q["it_mw"], "scenario_tco2_y": q["tco2_y"]}
        out.append(row)
    return out


# ---------- stima senza il dato dichiarato (issue #167) ----------

def without_declared(sites: list[Site], features: list[dict], ci: float, a: Assumptions, national_mw: float | None,
                     excluded: frozenset[str] = frozenset(), declared: dict | None = None, site_ci: dict | None = None,
                     energy: dict[str, float] | None = None, idle: frozenset[str] = frozenset()) -> None:
    """Scrive in ogni sito con un dato dichiarato usato che cosa direbbe il modello senza quel dato.

    Un sito alla volta: si tolgono la sua potenza, il suo PUE e il suo consumo, gli altri dati dichiarati restano.
    Si confronta la potenza con la potenza e il consumo con il consumo. La stima principale non legge questo campo.
    """
    declared, energy = declared or {}, energy or {}
    for f in features:
        p = f["properties"]
        i = p["id"]
        if i in excluded or i in idle:
            continue
        fields = [k for k, used in (("it_mw", (p.get("declared") or {}).get("status") == "used"), ("mwh_y", i in energy)) if used]
        if not fields:
            continue
        alt, _ = estimate(sites, ci, a, national_mw, excluded, {k: v for k, v in declared.items() if k != i},
                          site_ci=site_ci, energy={k: v for k, v in energy.items() if k != i}, idle=idle)
        q = next(x["properties"] for x in alt if x["properties"]["id"] == i)
        p["estimate_without_declared"] = {**{k: q[k] for k in fields}, "confidence": q["confidence"]}


# ---------- controlli sui valori ----------

def _distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def checks(features: list[dict], k: float, limits: dict | None = None) -> list[dict]:
    """Valori da guardare a mano. Ogni voce: sito, controllo, valore, soglia. Non cambia la stima."""
    lim = limits or ANALYSIS
    out = []
    for f in features:
        p = f["properties"]
        raw_mw = p["it_mw"]["central"] / k if k else p["it_mw"]["central"]
        is_declared = (p.get("declared") or {}).get("status") == "used"      # dato documentato: niente controllo geometrico
        if raw_mw > lim["raw_mw_max"] and not is_declared:
            out.append({"id": p["id"], "check": "raw_mw_high", "value": round(raw_mw, 1), "limit": lim["raw_mw_max"]})
        if p["footprint_m2"] > lim["footprint_m2_max"]:
            out.append({"id": p["id"], "check": "footprint_large", "value": p["footprint_m2"], "limit": lim["footprint_m2_max"]})
        if not p.get("operator"):
            out.append({"id": p["id"], "check": "operator_missing", "value": None, "limit": None})
    # Siti molto vicini: forse lo stesso data center mappato due volte. Celle di ~1 km per non confrontare tutti con tutti.
    cells: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for f in features:
        lon, lat = f["geometry"]["coordinates"]
        cells[(math.floor(lon * 100), math.floor(lat * 100))].append(f)
    seen = set()
    for (cx, cy), fs in cells.items():
        near = [g for dx in (-1, 0, 1) for dy in (-1, 0, 1) for g in cells.get((cx + dx, cy + dy), [])]
        for f in fs:
            for g in near:
                a, b = f["properties"]["id"], g["properties"]["id"]
                if a >= b or (a, b) in seen:
                    continue
                d = _distance_m(*f["geometry"]["coordinates"], *g["geometry"]["coordinates"])
                if d < lim["near_sites_m"]:
                    seen.add((a, b))
                    out.append({"id": a, "other": b, "check": "sites_close", "value": round(d), "limit": lim["near_sites_m"]})
    out.sort(key=lambda c: (c["check"], c["id"], c.get("other", "")))
    return out


# ---------- confronto con l'esecuzione precedente ----------

def compare(previous: dict | None, features: list[dict], min_change: float) -> dict | None:
    """Siti nuovi, spariti e con emissioni centrali cambiate oltre la soglia relativa."""
    if not previous:
        return None
    before = {f["properties"]["id"]: f["properties"] for f in previous.get("features", [])}
    now = {f["properties"]["id"]: f["properties"] for f in features}
    changed = []
    for i in sorted(before.keys() & now.keys()):
        b, n = before[i]["tco2_y"]["central"], now[i]["tco2_y"]["central"]
        rel = (n - b) / b if b else (math.inf if n else 0.0)
        if abs(rel) > min_change:
            changed.append({"id": i, "before": b, "now": n, "change": None if math.isinf(rel) else round(rel, 3)})
    return {"new": sorted(now.keys() - before.keys()), "gone": sorted(before.keys() - now.keys()),
            "changed": changed, "min_change": min_change}


def changes(previous: dict | None, features: list[dict], previous_generated_at: str | None = None) -> dict | None:
    """Cambi da mostrare sulla mappa (issue #10): siti nuovi, scomparsi da OSM, cambi di stato di verifica.

    Annota le feature con `change` e restituisce il riepilogo. Senza esecuzione precedente non dice nulla:
    al primo giro nessun sito è «nuovo».
    """
    if not previous:
        return None
    status = lambda p: (p.get("verification") or {}).get("status")  # noqa: E731
    before = {f["properties"]["id"]: f["properties"] for f in previous.get("features", [])}
    now_ids = set()
    new = changed = 0
    for f in features:
        p = f["properties"]
        now_ids.add(p["id"])
        b = before.get(p["id"])
        if b is None:
            p["change"] = {"kind": "nuovo"}
            new += 1
        elif status(b) and status(p) and status(b) != status(p):
            p["change"] = {"kind": "stato_cambiato", "status_before": status(b)}
            changed += 1
    gone = [{"id": i, "name": b.get("name") or "", "operator": b.get("operator") or ""}
            for i, b in sorted(before.items()) if i not in now_ids]
    return {"previous_generated_at": previous_generated_at, "new": new, "gone": gone, "status_changed": changed}


# ---------- tutto insieme ----------

def analyse(sites: list[Site], features: list[dict], summary: dict, a: Assumptions, ci: float,
            national_mw: float | None, excluded: frozenset[str] = frozenset(), declared: dict | None = None,
            regions: dict | None = None, previous: dict | None = None, site_ci: dict | None = None,
            scenario_rows: list[dict] | None = None, energy: dict[str, float] | None = None,
            idle: frozenset[str] = frozenset()) -> dict:
    calibrated = bool(national_mw)
    kw = {"a": a, "ci_g_kwh": ci, "calibrated": calibrated}
    region_rows = None
    if regions:
        where = {f["properties"]["id"]: region_of(*f["geometry"]["coordinates"], regions) for f in features}
        region_rows = group(features, lambda p: where[p["id"]], **kw)
    return {
        "country": summary["country"],
        "generated_at": summary["generated_at"],
        "calibrated": calibrated,
        # totale nazionale = siti mappati + potenza non attribuita (Fase A); i raggruppamenti sommano i siti mappati
        "total": subtotal(features + ([unattributed_feature(summary["unattributed_it_mw"])]
                                      if summary.get("unattributed_it_mw") else []), a, ci, calibrated),
        "mapped": subtotal(features, a, ci, calibrated),
        "unattributed_it_mw": summary.get("unattributed_it_mw") or 0.0,
        "unattributed_by_reason": summary.get("unattributed_by_reason") or {},
        "by_operator": by_operator(features, **kw),
        "by_kind": group(features, lambda p: p["kind"], **kw),
        "by_confidence": group(features, lambda p: p["confidence"], **kw),
        "by_region": region_rows,
        "concentration": concentration(features, ANALYSIS["top_n"]),
        "sensitivity": sensitivity(sites, ci, a, national_mw, frozenset(excluded), declared, site_ci, energy, idle),
        "scenarios": scenario_rows or [],
        "checks": checks(features, summary.get("calibration_factor_k") or 1.0),
        "compared_with_previous": compare(previous, features, ANALYSIS["change_min"]),
        "limits": dict(ANALYSIS),
    }
