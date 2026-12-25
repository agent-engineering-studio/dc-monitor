"""Aria al suolo attorno ai siti: la centralina NO2 più vicina, da ARPA Lombardia (issue #126).

Una centralina misura l'aria che si respira in quel punto: traffico, industria e riscaldamento compresi. Non dice
quanto emette un data center, e non entra nella stima. Oggi l'unica rete letta è quella lombarda, con licenza CC0;
altrove il campo manca. Solo `fetch` usa la rete.
"""
from __future__ import annotations

import calendar
import math

import requests

from .config import AIR_STATIONS


def fetch(year: int, get=requests.get) -> tuple[list[dict], dict[str, list[dict]]]:
    """Stazioni NO2 attive e, per sensore, numero e media delle ore dell'anno divise per stato (VA = valida)."""
    def ask(dataset: str, **query) -> list[dict]:
        r = get(f"{AIR_STATIONS['service']}/resource/{dataset}.json",
                params={"$" + k: v for k, v in {**query, "limit": 5000}.items()}, timeout=60)
        r.raise_for_status()
        rows = r.json()
        # una risposta vuota o di altra forma non vuol dire «nessuna centralina»: è una lettura fallita
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"ARPA Lombardia: risposta senza dati da {dataset}")
        return rows

    stations = ask(AIR_STATIONS["stations"], select="idsensore,nomestazione,comune,lat,lng",
                   where="nometiposensore='Biossido di Azoto' and datastop is null")
    stations = [{**s, "idsensore": str(s["idsensore"])} for s in stations if str(s["idsensore"]).isdigit()]
    if not stations:
        raise ValueError("ARPA Lombardia: nessuna stazione con un identificativo valido")
    ids = ",".join(f"'{s['idsensore']}'" for s in stations)
    means: dict[str, list[dict]] = {}
    for r in ask(AIR_STATIONS["values"], select="idsensore,stato,count(valore) as n,avg(valore) as media",
                 where=f"data >= '{year}-01-01T00:00:00' and data < '{year + 1}-01-01T00:00:00' and idsensore in({ids})",
                 group="idsensore,stato"):
        means.setdefault(str(r["idsensore"]), []).append(r)
    return stations, means


def _km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    a, b = math.radians(lat1), math.radians(lat2)
    h = math.sin((b - a) / 2) ** 2 + math.cos(a) * math.cos(b) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def nearest(lon: float, lat: float, stations: list[dict], max_km: float) -> tuple[dict, float] | None:
    """Stazione più vicina con la distanza in km, se sta entro il limite."""
    found = [(_km(lon, lat, float(s["lng"]), float(s["lat"])), s) for s in stations if s.get("lat") and s.get("lng")]
    if not found:
        return None
    km, s = min(found, key=lambda x: x[0])
    return (s, km) if km <= max_km else None


def annual_mean(rows: list[dict], year: int, min_valid: float) -> dict | None:
    """Media delle sole ore valide; None se sono meno della quota richiesta dell'anno."""
    hours = (366 if calendar.isleap(year) else 365) * 24
    ok = next((r for r in rows if r.get("stato") == "VA"), None)
    if ok is None or int(ok["n"]) < min_valid * hours:
        return None
    return {"no2_ug_m3": round(float(ok["media"]), 1), "hours": int(ok["n"])}


def attach(features: list[dict], stations: list[dict], means: dict[str, list[dict]], year: int) -> int:
    """Scrive `air_station` nei siti che hanno una centralina vicina; restituisce quanti sono."""
    n = 0
    for f in features:
        hit = nearest(*f["geometry"]["coordinates"], stations, AIR_STATIONS["max_km"])
        if hit is None:
            continue
        s, km = hit
        mean = annual_mean(means.get(s["idsensore"], []), year, AIR_STATIONS["min_valid"])
        f["properties"]["air_station"] = {
            "name": s["nomestazione"], "municipality": s.get("comune"), "distance_km": round(km, 1), "year": year,
            **(mean or {"no2_ug_m3": None, "hours": None}),
            "url": f"{AIR_STATIONS['service']}/d/{AIR_STATIONS['stations']}"}
        n += 1
    return n
