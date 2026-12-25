"""Regione, provincia e comune di ogni sito, in qualunque paese (issue #113, #115).

I confini amministrativi si chiedono a OpenStreetMap nello stesso modo dei siti: per ogni punto, le aree che lo
contengono. Nessun file di confini da scaricare per paese. I livelli cambiano da uno Stato all'altro: quelli usati
stanno in PLACES (pipeline/config.py). Serve a dire a chi chiedere i dati, e non entra nella stima.

La pipeline lo fa a ogni esecuzione. Per dati già calcolati, senza rifare la stima né la verifica:

    python -m pipeline.places --country IT --data CARTELLA
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from . import osm, paths
from .config import PLACES


def query(points: list[tuple[str, float, float]], timeout_s: int = 90) -> str:
    """Query Overpass: per ogni (id, lon, lat) un segnaposto con l'id e poi le aree amministrative che lo contengono."""
    return f"[out:json][timeout:{timeout_s}];" + "".join(
        f'is_in({lat:.6f},{lon:.6f})->.a;make sito id="{i}";out;area.a[boundary=administrative][admin_level];out tags;'
        for i, lon, lat in points)


def _code(tags: dict) -> str | None:
    return next((tags[k] for k in PLACES["code_tags"] if tags.get(k)), None)


def _place(areas: dict[int, dict], country: str) -> dict | None:
    lv = {**PLACES["levels"]["default"], **PLACES["levels"].get(country, {})}
    known = sorted(n for n in areas if 2 < n <= lv["municipality"])
    if not known:
        return None
    # Una città che è anche provincia o regione (Berlino, Vienna) non ha un livello comunale suo: vale il più vicino.
    pick = {"region": lv["region"], "province": lv["province"], "municipality": known[-1]}
    return {k: {"name": areas[n]["name"], "code": _code(areas[n])} if n in areas else None for k, n in pick.items()}


def parse(payload: dict, country: str) -> dict[str, dict]:
    """Luogo di ogni sito dalla risposta. Un punto che cade in un altro paese non ha luogo:
    lo dicono i codici ISO delle aree, che nel paese giusto cominciano con il suo."""
    out, site, areas = {}, None, {}

    def close():
        iso = [t["ISO3166-2"] for t in areas.values() if t.get("ISO3166-2")]
        abroad = iso and not any(c.startswith(country + "-") for c in iso)
        if site is not None and not abroad and (p := _place(areas, country)):
            out[site] = p
    for e in payload["elements"]:
        t = e.get("tags") or {}
        if e["type"] == "sito":
            close()
            site, areas = t["id"], {}
        elif str(t.get("admin_level", "")).isdigit() and t.get("name"):
            areas.setdefault(int(t["admin_level"]), t)
    close()
    return out


def attach(features: list[dict], country: str, previous: dict | None = None, fetch=osm.fetch_query, log=print) -> dict:
    """Scrive `place` nei siti. Se OpenStreetMap non risponde restano i luoghi dell'esecuzione precedente, per i siti
    che non si sono spostati: è un'informazione in più, e non deve fermare il calcolo."""
    before = {f["properties"]["id"]: f for f in (previous or {}).get("features", [])}
    found, failed = {}, 0
    for i in range(0, len(features), PLACES["batch"]):
        part = features[i:i + PLACES["batch"]]
        try:
            found.update(parse(fetch(query([(f["properties"]["id"], *f["geometry"]["coordinates"]) for f in part])), country))
        except osm.OverpassError as e:
            failed += len(part)
            log(f"Luoghi: confini amministrativi non letti per {len(part)} siti ({str(e)[:120]})")
    kept = 0
    for f in features:
        i, old = f["properties"]["id"], before.get(f["properties"]["id"])
        place = found.get(i)
        if place is None and old and old["geometry"]["coordinates"] == f["geometry"]["coordinates"]:
            place = old["properties"].get("place")
            kept += place is not None
        f["properties"]["place"] = place
    return {"performed": True, "read": len(found), "kept": kept, "failed": failed,
            "missing": sum(f["properties"]["place"] is None for f in features)}


def update_files(country: str, folder: Path, fetch=osm.fetch_query, log=print) -> dict:
    """Aggiunge i luoghi ai file già calcolati e cambia solo quelli: numeri e data dei dati restano gli stessi.
    Se una parte della lettura fallisce non scrive nulla, così i file non restano a metà."""
    sites_file, summary_file = folder / f"sites_{country}.geojson", folder / f"summary_{country}.json"
    with paths.exclusive(folder):
        if not (sites_file.is_file() and summary_file.is_file()):
            raise SystemExit(f"mancano {sites_file.name} e {summary_file.name} in {folder}")
        sites, summary = (json.loads(f.read_text(encoding="utf-8")) for f in (sites_file, summary_file))
        result = attach(sites["features"], country, fetch=fetch, log=log)
        if result["failed"] or (sites["features"] and not result["read"]):
            raise SystemExit("Luoghi non letti: i file restano com'erano. Riprova più tardi.")
        summary["places"] = result
        paths.replace_text(sites_file, json.dumps(sites, ensure_ascii=False))
        paths.replace_text(summary_file, json.dumps(summary, ensure_ascii=False, indent=2))
    return result


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Aggiunge regione, provincia e comune ai siti già calcolati.")
    ap.add_argument("--country", required=True, help="ISO 3166-1 alpha-2, es. IT")
    ap.add_argument("--data", type=Path, help="cartella dei dati (predefinita: vedi pipeline/paths.py)")
    a = ap.parse_args(argv)
    country = a.country.upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise SystemExit("--country richiede un codice ISO a due lettere, es. IT")
    r = update_files(country, a.data or paths.data_dir())
    print(f"Luoghi letti: {r['read']}, siti senza luogo: {r['missing']}")


if __name__ == "__main__":
    main()
