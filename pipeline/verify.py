"""Stato di verifica satellitare di ogni sito.

Il satellite non conferma le tonnellate di CO2 stimate: controlla due ingredienti
del calcolo e può smentirli. Gli esiti possibili sono quattro.

    coerente         l'impronta risulta costruita e, dove il segnale è misurabile,
                     l'NO2 non è aumentato dopo l'apertura
    sottostimato     l'NO2 attorno al sito è aumentato dopo l'apertura: probabile
                     combustione in loco, che la stima da rete non contiene
    smentito         l'impronta è ancora terreno vegetato: la stima viene azzerata
    non verificabile sito senza geometria, troppo piccolo o senza osservazioni utili

Le funzioni di classificazione sono pure: decidono solo in base alle serie ricevute.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from . import s5p, sentinel2
from .osm import Site, ring_area_m2


@dataclass(frozen=True)
class Rules:
    """Soglie di decisione. Sono scelte dichiarate, da tarare sui primi dati reali."""

    ndvi_vegetated: float = 0.40      # sopra: terreno vegetato
    ndvi_built: float = 0.25          # sotto: costruito o suolo nudo
    min_footprint_m2: float = 1000    # sotto circa 10 pixel Sentinel-2 il valore non è affidabile
    recent_months: int = 12           # un anno intero, per non scambiare un campo arato per un edificio
    min_months: int = 6               # osservazioni valide minime per decidere
    no2_min_it_mw: float = 20         # sotto questa potenza il segnale è sotto la sensibilità di TROPOMI
    no2_increase: float = 1.20        # aumento del rapporto sito/sfondo che conta come anomalia
    no2_before_months: int = 24       # finestra prima dell'apertura
    no2_after_gap_months: int = 6     # mesi di avviamento da ignorare dopo l'apertura

    def to_dict(self) -> dict:
        return asdict(self)


def _idx(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:7])


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def building_check(series: list[dict], rules: Rules) -> dict:
    """Esito del controllo Sentinel-2 da una serie [{"month": "AAAA-MM", "ndvi": x}]."""
    valid = sorted(series, key=lambda m: m["month"])
    if len(valid) < rules.min_months:
        return {"result": "non_verificabile", "reason": "osservazioni Sentinel-2 insufficienti",
                "reason_en": "not enough Sentinel-2 observations"}
    last = _idx(valid[-1]["month"])
    recent = [m["ndvi"] for m in valid if _idx(m["month"]) > last - rules.recent_months]
    ndvi = round(_mean(recent), 3)
    if ndvi >= rules.ndvi_vegetated:
        return {"result": "non_costruito", "ndvi_recent": ndvi, "reason": "l'impronta risulta terreno vegetato",
                "reason_en": "the footprint is still vegetated land"}
    if ndvi > rules.ndvi_built:
        return {"result": "non_verificabile", "ndvi_recent": ndvi, "reason": "superficie mista, né vegetata né costruita",
                "reason_en": "mixed surface, neither vegetated nor built"}
    # Costruito o suolo nudo. L'ultimo mese vegetato data la rimozione della vegetazione.
    vegetated = [m["month"] for m in valid if m["ndvi"] >= rules.ndvi_vegetated]
    since = None
    if vegetated:
        after = [m["month"] for m in valid if m["month"] > vegetated[-1]]
        since = after[0] if after else None
    return {"result": "compatibile", "ndvi_recent": ndvi, "built_since": since,
            "reason": "vegetazione rimossa da " + since if since else "già costruito all'inizio della serie",
            "reason_en": "vegetation removed since " + since if since else "already built at the start of the series"}


def no2_check(series: list[dict], opened: str | None, it_mw: float, rules: Rules) -> dict:
    """Confronto del rapporto NO2 sito/sfondo prima e dopo l'apertura.

    Il confronto prima/dopo sullo stesso luogo elimina l'effetto della città vicina,
    che renderebbe ingannevole il solo valore assoluto.
    """
    if it_mw < rules.no2_min_it_mw:
        return {"result": "non_verificabile", "reason": f"potenza stimata sotto {rules.no2_min_it_mw:g} MW: segnale sotto la sensibilità",
                "reason_en": f"estimated power below {rules.no2_min_it_mw:g} MW: signal below sensitivity"}
    if not opened:
        return {"result": "non_verificabile", "reason": "data di apertura non ricavabile nel periodo osservato",
                "reason_en": "opening date cannot be derived from the observed period"}
    o = _idx(opened)
    ratios = [(_idx(m["month"]), m["no2_mol_m2"] / m["background_mol_m2"])
              for m in series if m.get("background_mol_m2") and m.get("no2_mol_m2") is not None]
    before = [r for i, r in ratios if o - rules.no2_before_months <= i < o]
    after = [r for i, r in ratios if i >= o + rules.no2_after_gap_months]
    if len(before) < rules.min_months or len(after) < rules.min_months:
        return {"result": "non_verificabile", "reason": "mesi insufficienti prima o dopo l'apertura",
                "reason_en": "not enough months before or after opening"}
    change = round(_mean(after) / _mean(before), 3)
    return {"result": "anomalia" if change >= rules.no2_increase else "nessuna_anomalia", "change": change,
            "months_before": len(before), "months_after": len(after),
            "reason": f"rapporto sito/sfondo dopo l'apertura {(change - 1) * 100:+.0f}%",
            "reason_en": f"site/background ratio after opening {(change - 1) * 100:+.0f}%"}


def status(building: dict, no2: dict) -> str:
    if building["result"] == "non_costruito":
        return "smentito"
    if no2["result"] == "anomalia":
        return "sottostimato"
    if building["result"] == "compatibile":
        return "coerente"
    return "non verificabile"


def onsite_note(state: str, onsite: dict | None, lang: str = "it") -> str | None:
    """Avviso quando OSM mappa combustione in loco e il satellite non ha visto un aumento di NO2.

    Scelta (issue #6): gli stati restano quattro. La combustione mappata non è una misura e non
    dice quante ore funziona; diventa una nota sul sito, che impedisce di leggere "coerente"
    come "nessuna emissione diretta".
    """
    if not onsite or not onsite.get("combustion") or state in ("smentito", "sottostimato"):
        return None
    if lang == "en":
        return ("combustion generation mapped in OSM within the perimeter: the grid-based estimate does not "
                "include its direct emissions, and the NO2 check did not detect them")
    return ("generazione a combustione mappata in OSM nel perimetro: la stima da rete non contiene "
            "le sue emissioni dirette, e il controllo NO2 non le ha rilevate")


# ---------- raccolta delle osservazioni ----------

def cached_series(cache, osm_id: str, sensor: str, date_from: str, date_to: str, get):
    """Serie dal registro se è già stata letta per lo stesso periodo (issue #10), altrimenti la scarica e la registra."""
    series = cache.get_series(osm_id, sensor, date_from, date_to) if cache else None
    if series is None:
        series = get()
        if cache:
            cache.put_series(osm_id, sensor, date_from, date_to, series)
    return series


def check_buildings(token: str, sites: list[Site], date_from: str, date_to: str, rules: Rules, fetch=None,
                    cache=None) -> dict[str, dict]:
    fetch = fetch or sentinel2.site_ndvi_series
    out = {}
    for s in sites:
        if not s.rings:
            out[s.osm_id] = {"result": "non_verificabile", "reason": "sito mappato come punto, senza impronta",
                             "reason_en": "site mapped as a point, without footprint"}
        elif s.footprint_m2 < rules.min_footprint_m2:
            out[s.osm_id] = {"result": "non_verificabile", "reason": f"impronta sotto {rules.min_footprint_m2:g} m²",
                             "reason_en": f"footprint below {rules.min_footprint_m2:g} m²"}
        else:
            try:
                series = cached_series(cache, s.osm_id, "ndvi", date_from, date_to,
                                       lambda s=s: fetch(token, max(s.rings, key=ring_area_m2), date_from, date_to))
                out[s.osm_id] = building_check(series, rules)
            except Exception as e:  # un sito che fallisce non deve fermare gli altri
                out[s.osm_id] = {"result": "non_verificabile", "reason": "servizio Copernicus non disponibile: " + str(e)[:120],
                                 "reason_en": "Copernicus service unavailable: " + str(e)[:120]}
    return out


def check_no2(token: str, features: list[dict], buildings: dict[str, dict], date_from: str, date_to: str,
              rules: Rules, top: int = 25, fetch=None, cache=None) -> dict[str, dict]:
    """Interroga Sentinel-5P solo dove il confronto è possibile, partendo dai siti più grandi."""
    fetch = fetch or s5p.site_series
    out, asked = {}, 0
    for f in sorted(features, key=lambda f: -f["properties"]["it_mw"]["central"]):
        p = f["properties"]
        mw, opened = p["it_mw"]["central"], buildings.get(p["id"], {}).get("built_since")
        if mw < rules.no2_min_it_mw or not opened:
            out[p["id"]] = no2_check([], opened, mw, rules)  # non misurabile: nessuna chiamata al servizio
        elif asked >= top:
            out[p["id"]] = {"result": "non_verificabile", "reason": f"fuori dai {top} siti più grandi osservati",
                            "reason_en": f"outside the {top} largest sites observed"}
        else:
            asked += 1
            lon, lat = f["geometry"]["coordinates"]
            try:
                series = cached_series(cache, p["id"], "no2", date_from, date_to,
                                       lambda lat=lat, lon=lon: fetch(token, lat, lon, date_from, date_to)["series"])
                out[p["id"]] = no2_check(series, opened, mw, rules)
            except Exception as e:
                out[p["id"]] = {"result": "non_verificabile", "reason": "servizio Copernicus non disponibile: " + str(e)[:120],
                                "reason_en": "Copernicus service unavailable: " + str(e)[:120]}
    return out
