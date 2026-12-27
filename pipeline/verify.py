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

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import s5p, sentinel2
from .config import VERIFY_UPDATE
from .osm import Site, ring_area_m2


@dataclass(frozen=True)
class Rules:
    """Soglie di decisione. Taratura del 23/12/2026 (issue #4, scripts/calibrate_rules.py): 14 siti dalla storia
    documentata (data_reference/calibration_sites.csv) e 12 controlli negativi (campi, parcheggi, capannoni)."""

    # Tarata: i 34 siti italiani osservati hanno NDVI recente fino a 0,22, i 4 campi di controllo fra 0,39 e 0,51.
    # 0,35 classificherebbe vegetato anche il campo a 0,39 senza cambiare alcun sito; resta 0,40 perché quattro campi
    # sono pochi e un falso «smentito» azzera la stima di un sito vero.
    ndvi_vegetated: float = 0.40      # sopra: terreno vegetato
    # Tarata: sopra il massimo dei siti veri (0,22, Eni Ferrera); da 0,25 a 0,30 gli esiti sui siti noti non cambiano.
    ndvi_built: float = 0.25          # sotto: costruito o suolo nudo
    min_footprint_m2: float = 1000    # ipotesi: sotto circa 10 pixel Sentinel-2 il valore non è affidabile
    recent_months: int = 12           # ipotesi: un anno intero, per non scambiare un campo arato per un edificio
    min_months: int = 6               # ipotesi: osservazioni valide minime per decidere
    no2_min_it_mw: float = 20         # ipotesi: sotto questa potenza il segnale è sotto la sensibilità di TROPOMI
    # Rumore misurato, non sensibilità: su 9 siti con entrata in esercizio documentata e alimentati dalla rete il
    # rapporto sito/sfondo cambia fra -8% e +3% dopo l'avvio; 1,20 sta oltre il doppio. Nessun sito di riferimento ha
    # generazione in loco documentata dopo il 2018: che il controllo veda una combustione vera resta da provare.
    no2_increase: float = 1.20        # aumento del rapporto sito/sfondo che conta come anomalia
    no2_before_months: int = 24       # ipotesi: finestra prima dell'apertura
    no2_after_gap_months: int = 6     # ipotesi: mesi di avviamento da ignorare dopo l'apertura
    no2_after_months: int = 24        # finestra dopo l'avviamento: limita le richieste Sentinel-5P, che costano tempo
    # Qualità minima di un mese (issue #3, dati osservati il 22/12/2026). Ipotesi, non tarate.
    s2_min_valid_fraction: float = 0.5  # quota di pixel del poligono senza nubi: sotto, la media del mese non descrive il sito
    no2_min_days: int = 5             # giorni con NO2 valido nel mese: sotto, la media mensile è dominata da pochi passaggi

    def to_dict(self) -> dict:
        return asdict(self)


def _idx(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:7])


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def building_check(series: list[dict], rules: Rules, kind: str = "building") -> dict:
    """Esito del controllo Sentinel-2 da una serie [{"month": "AAAA-MM", "ndvi": x, "valid_fraction": f}].

    Il contorno di un campus è un terreno, in gran parte non edificato: la vegetazione media non dice se dentro ci sono
    edifici, quindi non lo smentisce (issue #199).
    """
    valid = sorted((m for m in series if m.get("valid_fraction", 1.0) >= rules.s2_min_valid_fraction),
                   key=lambda m: m["month"])
    if len(valid) < rules.min_months:
        return {"result": "non_verificabile", "reason": "osservazioni Sentinel-2 insufficienti",
                "reason_en": "not enough Sentinel-2 observations"}
    last = _idx(valid[-1]["month"])
    recent = [m["ndvi"] for m in valid if _idx(m["month"]) > last - rules.recent_months]
    ndvi = round(_mean(recent), 3)
    if ndvi >= rules.ndvi_vegetated and kind == "campus":
        return {"result": "non_verificabile", "ndvi_recent": ndvi,
                "reason": "il contorno è un terreno: il verde non dice se dentro ci sono edifici",
                "reason_en": "the outline is a plot of land: greenery does not show whether there are buildings inside"}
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
              for m in series if m.get("background_mol_m2") and m.get("no2_mol_m2") is not None
              and m.get("days", rules.no2_min_days) >= rules.no2_min_days]
    before = [r for i, r in ratios if o - rules.no2_before_months <= i < o]
    after = [r for i, r in ratios
             if o + rules.no2_after_gap_months <= i < o + rules.no2_after_gap_months + rules.no2_after_months]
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

# ---------- registro delle osservazioni per mese (issue #56) ----------
#
# Il registro tiene, per sito e sensore, i mesi già chiesti al servizio con la data della lettura, compresi
# quelli rimasti senza osservazioni valide, e i valori dei mesi con dati. Una nuova esecuzione chiede solo i
# mesi mancanti e, fra gli ultimi `refresh_months`, quelli letti in un mese precedente: il servizio può ancora
# completarli, ma due esecuzioni nello stesso mese non li richiedono. Due implementazioni con la stessa
# interfaccia: FileCache su disco e lo Store PostGIS (store.py).
#
#   get_months(osm_id, sensor) -> (mesi chiesti: dict mese -> data di lettura, punti: dict mese -> punto)
#   put_months(osm_id, sensor, mesi chiesti: list, punti: list, read_at: AAAA-MM-GG)

SENSORS = ("ndvi", "no2")


def months_between(date_from: str, date_to: str) -> list[str]:
    """Mesi AAAA-MM coperti da [date_from, date_to): date_to è esclusiva, come nella timeRange del servizio."""
    first, last = _idx(date_from), _idx(date_to) - (1 if date_to[8:10] == "01" else 0)
    return [f"{(i - 1) // 12:04d}-{(i - 1) % 12 + 1:02d}" for i in range(first, last + 1)]


def missing_ranges(wanted: list[str], asked: dict[str, str], refresh_from: str | None, today: str = "9999-12-31") -> list[tuple[str, str]]:
    """Tratti contigui di mesi da chiedere: quelli mai chiesti e quelli da `refresh_from` in poi letti in un mese
    precedente a quello di `today`.

    Restituisce coppie (primo giorno del primo mese, primo giorno del mese dopo l'ultimo), pronte per una richiesta.
    """
    def stale(m: str) -> bool:
        return refresh_from is not None and m >= refresh_from and asked[m][:7] < today[:7]

    todo = [m for m in wanted if m not in asked or stale(m)]
    out, start, prev = [], None, None
    for m in todo:
        if start is None:
            start = m
        elif _idx(m) != _idx(prev) + 1:
            out.append((start + "-01", _add_months(prev + "-01", 1)))
            start = m
        prev = m
    if start is not None:
        out.append((start + "-01", _add_months(prev + "-01", 1)))
    return out


def refresh_from_month(today: str, refresh_months: int) -> str:
    """Primo mese da rileggere comunque: il mese di `today` e i `refresh_months` - 1 precedenti."""
    return _add_months(today[:7] + "-01", -(refresh_months - 1))[:7]


class FileCache:
    """Registro su disco, quando non c'è l'archivio PostGIS: un file per sito e sensore."""

    def __init__(self, directory: Path):
        self.dir = Path(directory)

    def _path(self, osm_id: str, sensor: str) -> Path:
        return self.dir / f"{sensor}_{re.sub(r'[^A-Za-z0-9_-]', '_', osm_id)}.json"

    def get_months(self, osm_id, sensor):
        p = self._path(osm_id, sensor)
        if not p.exists():
            return {}, {}
        d = json.loads(p.read_text(encoding="utf-8"))
        return dict(d["asked"]), {m["month"]: m for m in d["points"]}

    def put_months(self, osm_id, sensor, asked, points, read_at=None):
        read_at = read_at or _today()
        old_asked, old = self.get_months(osm_id, sensor)
        # un mese richiesto di nuovo sostituisce il precedente, anche se ora risulta vuoto
        merged = {m: v for m, v in old.items() if m not in set(asked)} | {m["month"]: m for m in points}
        self.dir.mkdir(parents=True, exist_ok=True)
        self._path(osm_id, sensor).write_text(json.dumps({
            "asked": dict(sorted((old_asked | dict.fromkeys(asked, read_at)).items())),
            "points": [merged[m] for m in sorted(merged)]}), encoding="utf-8")


def _add_months(day: str, n: int) -> str:
    """Primo giorno del mese spostato di n mesi, da una data AAAA-MM-GG."""
    i = _idx(day) - 1 + n
    return f"{i // 12:04d}-{i % 12 + 1:02d}-01"


def no2_window(opened: str, date_from: str, date_to: str, rules: Rules) -> tuple[str, str]:
    """Periodo da chiedere a Sentinel-5P: solo i mesi che il confronto prima/dopo usa, dentro il periodo osservato."""
    start = max(date_from, _add_months(opened + "-01", -rules.no2_before_months))
    end = min(date_to, _add_months(opened + "-01", rules.no2_after_gap_months + rules.no2_after_months))
    return start, end


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def plan_fetch(cache, osm_id: str, sensor: str, date_from: str, date_to: str, today: str, offline: bool):
    """Che cosa serve chiedere per una serie: (punti già noti, tratti da chiedere). Nessuna chiamata di rete."""
    if cache is None:
        return {}, ([] if offline else [(date_from, date_to)])
    asked, points = cache.get_months(osm_id, sensor)
    if offline:
        return points, []
    return points, missing_ranges(months_between(date_from, date_to), asked,
                                  refresh_from_month(today, VERIFY_UPDATE["refresh_months"]), today)


def store_fetched(cache, osm_id: str, sensor: str, points: dict, chunk: tuple[str, str], series: list[dict], today: str):
    """Registra un tratto letto: ogni punto porta la data di lettura; i mesi del tratto risultano chiesti."""
    stamped = [{**m, "read_at": today} for m in series]
    if cache is not None:
        cache.put_months(osm_id, sensor, months_between(*chunk), stamped, today)
    for m in months_between(*chunk):
        points.pop(m, None)
    points.update({m["month"]: m for m in stamped})


def cached_series(cache, osm_id: str, sensor: str, date_from: str, date_to: str, get, today: str | None = None,
                  offline: bool = False) -> list[dict]:
    """Serie del periodo: dal registro i mesi già letti, dal servizio (get(da, a)) solo quelli mancanti.

    Con offline=True non si chiede nulla: si usa ciò che c'è nel registro, per esempio un pacchetto importato.
    """
    today = today or _today()
    points, chunks = plan_fetch(cache, osm_id, sensor, date_from, date_to, today, offline)
    for chunk in chunks:
        store_fetched(cache, osm_id, sensor, points, chunk, get(*chunk), today)
    wanted = months_between(date_from, date_to)
    return [points[m] for m in wanted if m in points]


def check_buildings(token, sites: list[Site], date_from: str, date_to: str, rules: Rules, fetch=None,
                    cache=None, offline: bool = False, today: str | None = None) -> dict[str, dict]:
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
            ring = max(s.rings, key=ring_area_m2)
            try:
                series = cached_series(cache, s.osm_id, "ndvi", date_from, date_to,
                                       lambda a, b, ring=ring: fetch(token, ring, a, b), today=today, offline=offline)
                out[s.osm_id] = building_check(series, rules, s.kind)
            except Exception as e:  # un sito che fallisce non deve fermare gli altri
                out[s.osm_id] = {"result": "non_verificabile", "reason": "servizio Copernicus non disponibile: " + str(e)[:120],
                                 "reason_en": "Copernicus service unavailable: " + str(e)[:120]}
    return out


def opening(osm_id: str, building: dict, declared: dict[str, str] | None) -> tuple[str | None, str | None]:
    """Mese di apertura per il confronto NO2: la data di entrata in esercizio documentata se c'è, altrimenti la
    rimozione della vegetazione vista da Sentinel-2, che è l'inizio dei lavori (issue #4: a Noviglio i lavori
    risultano da novembre 2023, l'esercizio da settembre 2026)."""
    if declared and declared.get(osm_id):
        return declared[osm_id], "dichiarata"
    since = building.get("built_since")
    return (since, "sentinel2") if since else (None, None)


def too_recent(opened: str, date_to: str, rules: Rules) -> bool:
    """Dopo l'apertura servono l'avviamento e almeno min_months mesi osservati: altrimenti non si chiede nulla."""
    return _add_months(opened + "-01", rules.no2_after_gap_months + rules.min_months) > date_to


def too_old(opened: str, date_from: str, rules: Rules) -> bool:
    """Prima dell'apertura servono almeno min_months mesi osservati: con un'apertura troppo vecchia non si chiede nulla."""
    return _add_months(opened + "-01", -rules.min_months) < max(date_from, s5p.S5P_FIRST_DAY)[:7] + "-01"


def check_no2(token, features: list[dict], buildings: dict[str, dict], date_from: str, date_to: str,
              rules: Rules, top: int = 25, fetch=None, cache=None, workers: int = 4, offline: bool = False,
              today: str | None = None, opened_dates: dict[str, str] | None = None) -> dict[str, dict]:
    """Interroga Sentinel-5P solo dove il confronto è possibile, partendo dai siti più grandi.

    Le richieste partono in parallelo (ciascuna richiede circa un minuto di elaborazione per anno); registro e
    classificazione restano nel filo principale, perché il registro PostGIS non è condiviso fra fili.
    """
    fetch = fetch or s5p.site_series
    today = today or _today()
    out, todo = {}, []
    for f in sorted(features, key=lambda f: -f["properties"]["it_mw"]["central"]):
        p = f["properties"]
        mw = p["it_mw"]["central"]
        opened, source = opening(p["id"], buildings.get(p["id"], {}), opened_dates)
        if mw < rules.no2_min_it_mw or not opened:
            out[p["id"]] = no2_check([], opened, mw, rules)  # non misurabile: nessuna chiamata al servizio
        elif too_recent(opened, date_to, rules):
            out[p["id"]] = {"result": "non_verificabile", "opened": opened, "opened_source": source,
                            "reason": f"entrata in esercizio {opened}: mancano ancora i mesi da confrontare dopo l'avvio",
                            "reason_en": f"in service since {opened}: the months to compare after start-up are not there yet"}
        elif too_old(opened, date_from, rules):          # prima del tetto: non deve togliere il posto a un sito osservabile
            out[p["id"]] = {"result": "non_verificabile", "opened": opened, "opened_source": source,
                            "reason": f"entrata in esercizio {opened}: mancano i mesi osservati prima dell'avvio",
                            "reason_en": f"in service since {opened}: there are no observed months before start-up"}
        elif len(todo) >= top:
            out[p["id"]] = {"result": "non_verificabile", "reason": f"fuori dai {top} siti più grandi osservati",
                            "reason_en": f"outside the {top} largest sites observed"}
        else:
            lon, lat = f["geometry"]["coordinates"]
            start, end = no2_window(opened, date_from, date_to, rules)
            points, chunks = plan_fetch(cache, p["id"], "no2", start, end, today, offline)
            todo.append({"id": p["id"], "lat": lat, "lon": lon, "mw": mw, "opened": opened, "source": source,
                         "start": start, "end": end, "points": points, "chunks": chunks})

    def get(job):
        site, chunk = job
        try:
            return site, chunk, fetch(token, site["lat"], site["lon"], *chunk)["series"], None
        except Exception as e:  # un sito che fallisce non deve fermare gli altri
            return site, chunk, None, e

    failed = {}
    jobs = [(t, c) for t in todo for c in t["chunks"]]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for site, chunk, series, err in pool.map(get, jobs):
            if err is not None:
                failed[site["id"]] = err
            else:
                store_fetched(cache, site["id"], "no2", site["points"], chunk, series, today)
    for t in todo:
        if t["id"] in failed:
            err = failed[t["id"]]
            out[t["id"]] = {"result": "non_verificabile", "reason": "servizio Copernicus non disponibile: " + str(err)[:120],
                            "reason_en": "Copernicus service unavailable: " + str(err)[:120]}
        else:
            series = [t["points"][m] for m in months_between(t["start"], t["end"]) if m in t["points"]]
            out[t["id"]] = {**no2_check(series, t["opened"], t["mw"], rules), "opened": t["opened"], "opened_source": t["source"]}
    return out


def last_observed_month(cache, osm_ids: list[str], date_from: str, date_to: str) -> str | None:
    """Mese più recente con un'osservazione valida fra i siti indicati, dentro il periodo verificato."""
    if cache is None:
        return None
    period = set(months_between(date_from, date_to))
    months = [m for i in osm_ids for sensor in SENSORS for m in cache.get_months(i, sensor)[1] if m in period]
    return max(months) if months else None


# ---------- serie per la scheda del sito (issue #57) ----------

def site_chart(ndvi: list[dict], no2: list[dict], building: dict, no2_result: dict, rules: Rules) -> dict:
    """Serie mensili pronte per i grafici della scheda, con le soglie e le finestre che le regole hanno usato.

    Funzione pura: non decide nulla, riporta i mesi letti e segna quali contano per le regole («ok»). Le serie sono
    osservazioni della superficie e dell'aria attorno al sito, non misure delle emissioni.
    """
    nd = [{"month": m["month"], "ndvi": round(m["ndvi"], 3),
           "ok": m.get("valid_fraction", 1.0) >= rules.s2_min_valid_fraction}
          for m in sorted(ndvi, key=lambda m: m["month"]) if m.get("ndvi") is not None]
    ratio = [{"month": m["month"], "ratio": round(m["no2_mol_m2"] / m["background_mol_m2"], 3),
              "ok": m.get("days", rules.no2_min_days) >= rules.no2_min_days}
             for m in sorted(no2, key=lambda m: m["month"])
             if m.get("background_mol_m2") and m.get("no2_mol_m2") is not None]
    since = building.get("built_since")
    # finestre NO2 dalla stessa apertura usata dal controllo: esercizio documentato se c'è (issue #4), altrimenti lavori
    opened = no2_result.get("opened") or since
    windows = None
    if opened and ratio:
        o = opened + "-01"
        after_start = _add_months(o, rules.no2_after_gap_months)
        windows = {"before": [_add_months(o, -rules.no2_before_months)[:7], _add_months(o, -1)[:7]],
                   "after": [after_start[:7], _add_months(after_start, rules.no2_after_months - 1)[:7]]}
    months = [p["month"] for p in nd] + [p["month"] for p in ratio]
    return {
        "ndvi": nd,
        "ndvi_thresholds": {"vegetated": rules.ndvi_vegetated, "built": rules.ndvi_built},
        "built_since": since,
        "no2_opened": opened,
        "no2_opened_source": no2_result.get("opened_source") or ("sentinel2" if since else None),
        "no2_ratio": ratio,
        "no2_windows": windows,
        "no2_change": no2_result.get("change"),
        "no2_increase": rules.no2_increase,
        "last_month": max(months) if months else None,
    }


def site_charts(cache, features: list[dict], rules: Rules, date_from: str, date_to: str) -> dict[str, dict]:
    """Serie per sito dal registro, solo per i siti con almeno un'osservazione nel periodo verificato: il registro può
    contenere mesi di altre esecuzioni, che le regole non hanno usato."""
    out = {}
    if cache is None:
        return out
    period = set(months_between(date_from, date_to))
    for f in features:
        p = f["properties"]
        v = p.get("verification") or {}
        nd, n2 = ([pt for m, pt in cache.get_months(p["id"], sensor)[1].items() if m in period] for sensor in SENSORS)
        if nd or n2:
            out[p["id"]] = site_chart(nd, n2, v.get("building", {}), v.get("no2", {}), rules)
    return out
