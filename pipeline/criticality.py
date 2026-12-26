"""Criticità dei siti sulla mappa (issue #82): dove la stima o l'ambiente chiedono attenzione.

Cinque segnali, calcolati da funzioni pure su ciò che la pipeline sa già, più la media dell'NO2 dell'aria attorno al
sito letta da Sentinel-5P (unica funzione con la rete, `air_levels`):

- sottostimato: l'NO2 sopra il sito è aumentato dopo l'apertura (esito della verifica): possibile combustione sul posto;
- smentito: l'impronta è ancora terreno vegetato (esito della verifica): la stima contava un sito che lì non c'è;
- combustione: generatori a combustione mappati in OSM, o potenza sopra la soglia NO2, senza un controllo NO2 riuscito;
- aria: l'aria attorno al sito è già carica di NO2. È contesto ambientale, non l'NO2 prodotto dal data center;
- cieco: un sito che Sentinel-2 non può controllare: un punto, di cui non si conosce la dimensione, o un'impronta
  piccola con molta potenza stimata.

Nessun segnale dice quanto emette un sito: il satellite non lo misura. I segnali dicono dove guardare, e la pagina
docs/algoritmi/criticita.md spiega per ognuno quale dato manca e chi lo ha.
"""
from __future__ import annotations

from .config import CRITICALITY

CODES = ("sottostimato", "smentito", "combustione", "aria", "cieco")


def air_mean(series: list[dict], min_days: int, min_months: int) -> dict | None:
    """Media dei mesi con almeno `min_days` giorni osservati; None se i mesi validi sono meno di `min_months`."""
    ok = [m["no2_mol_m2"] for m in series if m.get("no2_mol_m2") is not None and m.get("days", 0) >= min_days]
    if len(ok) < min_months:
        return None
    return {"no2_mol_m2": sum(ok) / len(ok), "months": len(ok)}


def signals(p: dict, air: dict | None, no2_min_mw: float, min_footprint_m2: float,
            cfg: dict = CRITICALITY) -> list[dict]:
    """Segnali di un sito, nell'ordine di priorità. p: proprietà del sito con la verifica; air: esito di air_mean."""
    v = p.get("verification") or {}
    st = v.get("status")
    building = (v.get("building") or {}).get("result")
    no2 = (v.get("no2") or {}).get("result")
    mw = p["it_mw"]["central"]
    og = p.get("onsite_generation") or {}
    out = []
    if st == "sottostimato":
        out.append({"code": "sottostimato"})
    if st == "smentito":
        out.append({"code": "smentito"})
    if st != "sottostimato" and no2 in (None, "non_verificabile") and (og.get("combustion") or mw >= no2_min_mw):
        out.append({"code": "combustione", "mapped": bool(og.get("combustion")), "it_mw": round(mw, 1)})
    if air and air["no2_mol_m2"] >= cfg["air_loaded_mol_m2"]:
        out.append({"code": "aria", "umol_m2": round(air["no2_mol_m2"] * 1e6, 1), "months": air["months"]})
    # Cieco è un limite fisico: un punto o un'impronta piccola. Un servizio non disponibile, pochi mesi validi o una
    # superficie mista non lo sono, e la scheda ne dice già il motivo nella verifica.
    point = p.get("kind") == "point"
    small = p.get("footprint_m2", 0) < min_footprint_m2 and mw >= cfg["blind_min_mw"]
    if building == "non_verificabile" and (point or small):
        out.append({"code": "cieco", "it_mw": round(mw, 1), "point": point})
    order = {c: i for i, c in enumerate(cfg["order"])}
    return sorted(out, key=lambda s: order[s["code"]])


def assess(features: list[dict], airs: dict[str, dict | None], no2_min_mw: float, min_footprint_m2: float,
           cfg: dict = CRITICALITY) -> dict:
    """Scrive in ogni sito `criticality` e restituisce il riepilogo: siti per segnale e senza segnali."""
    counts = dict.fromkeys(CODES, 0)
    none = 0
    for f in features:
        p = f["properties"]
        air = airs.get(p["id"])
        sig = signals(p, air, no2_min_mw, min_footprint_m2, cfg)
        p["criticality"] = {
            "signals": sig,
            "main": sig[0]["code"] if sig else None,
            "air_umol_m2": round(air["no2_mol_m2"] * 1e6, 1) if air else None,
        }
        for s in sig:
            counts[s["code"]] += 1
        none += not sig
    return {"performed": True, "by_signal": counts, "none": none,
            "thresholds": {"air_loaded_umol_m2": round(cfg["air_loaded_mol_m2"] * 1e6, 1), "air_months": cfg["air_months"],
                           "blind_min_mw": cfg["blind_min_mw"], "no2_min_it_mw": no2_min_mw}}


def air_window(date_to: str, months: int) -> tuple[str, str]:
    """Gli ultimi `months` mesi interi prima di date_to (AAAA-MM-01, escluso)."""
    y, m = int(date_to[:4]), int(date_to[5:7])
    i = y * 12 + m - 1 - months
    return f"{i // 12:04d}-{i % 12 + 1:02d}-01", date_to[:7] + "-01"


def cell_of(lat: float, lon: float, step: float) -> tuple[float, float]:
    """Centro della cella di griglia che contiene il punto: i siti nella stessa cella condividono una lettura."""
    return round(round(lat / step) * step, 4), round(round(lon / step) * step, 4)


# --- rete -------------------------------------------------------------------------------------------------------

def air_levels(token, features: list[dict], date_to: str, cache, min_days: int, offline: bool = False,
               fetch=None, workers: int = 4, today: str | None = None, cfg: dict = CRITICALITY) -> dict[str, dict | None]:
    """NO2 dell'aria attorno a ogni sito: dal registro i mesi già letti, da Sentinel-5P quelli che mancano.

    Una richiesta per cella di griglia (non per sito), più celle in parallelo. Un errore lascia senza valore i siti
    della cella, non ferma gli altri.
    """
    from concurrent.futures import ThreadPoolExecutor

    from . import s5p, verify

    start, end = air_window(date_to, cfg["air_months"])
    today = today or verify._today()
    step = cfg["air_cell_deg"]
    if fetch is None:
        offline = offline or token is None

        def fetch(lat: float, lon: float, a: str, b: str) -> list[dict]:
            days = []
            for x, y in s5p.year_chunks(a, b):
                days += s5p.post_statistics(token, s5p.build_request(lat, lon, step / 2, x, y)).get("data", [])
            return s5p.parse_response({"data": days})

    plans = {}
    for f in features:
        lon, lat = f["geometry"]["coordinates"]
        points, chunks = verify.plan_fetch(cache, f["properties"]["id"], "no2_area", start, end, today, offline)
        plans[f["properties"]["id"]] = (cell_of(lat, lon, step), points, chunks)

    def get(job):
        cell, chunk = job
        try:
            return job, fetch(cell[0], cell[1], *chunk), None
        except Exception as e:  # servizio non disponibile: il segnale manca per la cella, il resto continua
            return job, None, e

    jobs = sorted({(cell, c) for cell, _, chunks in plans.values() for c in chunks})
    read = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        for job, series, err in pool.map(get, jobs):
            if err is not None:
                print(f"NO2 dell'aria non letto per la cella {job[0]}: {str(err)[:120]}")
            else:
                read[job] = series
    out = {}
    for sid, (cell, points, chunks) in plans.items():
        for c in chunks:
            if (cell, c) in read:
                verify.store_fetched(cache, sid, "no2_area", points, c, read[(cell, c)], today)
        series = [points[m] for m in verify.months_between(start, end) if m in points]
        out[sid] = air_mean(series, min_days, cfg["air_min_months"])
    return out
