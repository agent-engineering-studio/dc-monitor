"""Criticità dei siti sulla mappa (issue #82): dove la stima o l'ambiente chiedono attenzione.

Cinque segnali, calcolati da funzioni pure su ciò che la pipeline sa già, più la media dell'NO2 dell'aria attorno al
sito letta da Sentinel-5P (unica funzione con la rete, `air_levels`):

- sottostimato: l'NO2 sopra il sito è aumentato dopo l'apertura (esito della verifica): possibile combustione sul posto;
- smentito: l'impronta è ancora terreno vegetato (esito della verifica): la stima contava un sito che lì non c'è;
- combustione: generatori a combustione mappati in OSM, o potenza sopra la soglia NO2, senza un controllo NO2 riuscito;
- aria: l'aria attorno al sito è già carica di NO2. È contesto ambientale, non l'NO2 prodotto dal data center;
- cieco: un sito grande che Sentinel-2 non può controllare (punto o impronta piccola).

Nessun segnale dice quanto emette un sito: il satellite non lo misura. I segnali dicono dove guardare, e la pagina
«Dati aperti» spiega per ognuno quale dato manca e chi lo ha.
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


def signals(p: dict, air: dict | None, no2_min_mw: float, cfg: dict = CRITICALITY) -> list[dict]:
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
    if building == "non_verificabile" and mw >= cfg["blind_min_mw"]:
        out.append({"code": "cieco", "it_mw": round(mw, 1)})
    order = {c: i for i, c in enumerate(cfg["order"])}
    return sorted(out, key=lambda s: order[s["code"]])


def assess(features: list[dict], airs: dict[str, dict | None], no2_min_mw: float, cfg: dict = CRITICALITY) -> dict:
    """Scrive in ogni sito `criticality` e restituisce il riepilogo: siti per segnale e senza segnali."""
    counts = dict.fromkeys(CODES, 0)
    none = 0
    for f in features:
        p = f["properties"]
        air = airs.get(p["id"])
        sig = signals(p, air, no2_min_mw, cfg)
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


# --- rete -------------------------------------------------------------------------------------------------------

def air_levels(token, features: list[dict], date_to: str, cache, min_days: int, offline: bool = False,
               fetch=None, cfg: dict = CRITICALITY) -> dict[str, dict | None]:
    """NO2 dell'aria attorno a ogni sito, dal registro dove c'è, da Sentinel-5P per i mesi che mancano.

    I siti nello stesso pixel di 0,05° condividono la stessa lettura: si chiede una volta sola.
    """
    from . import s5p, verify

    start, end = air_window(date_to, cfg["air_months"])
    half = cfg["air_half_deg"]
    memo: dict[tuple, list[dict]] = {}

    def get_for(lat: float, lon: float):
        cell = (round(lat / 0.05) * 0.05, round(lon / 0.05) * 0.05)

        def get(a: str, b: str) -> list[dict]:
            key = (cell, a, b)
            if key not in memo:
                if fetch is not None:
                    memo[key] = fetch(lat, lon, a, b)
                else:
                    days = []
                    for x, y in s5p.year_chunks(a, b):
                        days += s5p.post_statistics(token, s5p.build_request(lat, lon, half, x, y)).get("data", [])
                    memo[key] = s5p.parse_response({"data": days})
            return memo[key]
        return get

    out = {}
    for f in features:
        lon, lat = f["geometry"]["coordinates"]
        try:
            series = verify.cached_series(cache, f["properties"]["id"], "no2_area", start, end, get_for(lat, lon),
                                          offline=offline or token is None and fetch is None)
        except Exception as e:  # servizio non disponibile: il segnale manca, il resto continua
            print(f"NO2 dell'aria non letto per {f['properties']['id']}: {str(e)[:120]}")
            series = []
        out[f["properties"]["id"]] = air_mean(series, min_days, cfg["air_min_months"])
    return out
