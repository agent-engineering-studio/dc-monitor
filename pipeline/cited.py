"""Gestore, data di apertura e potenze da fonti citate (issue #126), accanto ai dati di OpenStreetMap e mai al loro posto.

I dati stanno in data_reference/calibration_sites.csv (campi `operator` e `in_service`) e in declared_power.csv, una
fonte per riga con la frase copiata alla lettera. Qui non si stima nulla. Su dati già calcolati:

    python -m pipeline.cited --country IT

aggiunge ai file i dati citati senza rifare la stima, e si ferma se una potenza, un consumo o una superficie la cambierebbe.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
from pathlib import Path
from types import SimpleNamespace

from . import declared, paths
from .config import DECLARED, SOURCES

ROOT = Path(__file__).resolve().parent.parent
FACTS_FILE = ROOT / "data_reference" / "calibration_sites.csv"
DECLARED_FILE = ROOT / "data_reference" / "declared_power.csv"
ENERGY_FILE = ROOT / "data_reference" / "declared_energy.csv"
SERVICE_FILE = ROOT / "data_reference" / "service_status.csv"
AREAS_FILE = ROOT / "data_reference" / "site_areas.csv"
FIELDS = ("operator", "in_service")
# «certo»: la fonte e il sito coincidono senza dubbio; «probabile»: il legame è un'inferenza, e la scheda lo dice.
LINKS = ("certo", "probabile")
# Ciò che di una potenza dichiarata entra nel calcolo: se cambia, la stima va rifatta.
ESTIMATE_KEYS = ("status", "cap")


def facts(text: str) -> dict[str, dict]:
    """{sito: {campo: dato con la sua fonte}}. Una riga senza valore, fonte https, frase o legame noto non si mostra."""
    out: dict[str, dict] = {}
    for r in csv.DictReader(io.StringIO("\n".join(x for x in text.splitlines() if not x.startswith("#")))):
        if r["field"] not in FIELDS or not (r["value"] and r["quote"] and declared.URL_RE.match(r["source_url"])):
            continue
        if r.get("site_link") not in LINKS:
            continue
        info = {"value": r["value"], "precision": r["precision"] or None, "site_link": r["site_link"],
                "source_url": r["source_url"], "source_title": r["source_title"],
                "published_date": r["published_date"] or None, "quote": r["quote"], "read_at": r["read_at"]}
        site = out.setdefault(r["osm_id"], {})
        if r["field"] not in site:
            site[r["field"]] = {**info, "others": []}
        elif r["field"] == "operator":           # più gestori nello stesso edificio; per l'apertura vale la prima fonte
            site["operator"]["others"].append(info)
    return out


def attach(features: list[dict], text: str) -> dict:
    """Scrive `cited` nei siti: None dove non c'è nulla. `name` e `operator` restano quelli di OpenStreetMap."""
    known = facts(text)
    for f in features:
        f["properties"]["cited"] = known.get(f["properties"]["id"])
    return count(features)


def count(features: list[dict]) -> dict:
    """Quanti siti hanno dati citati: per il paese intero o per i soli siti di una zona."""
    found = [c for f in features if (c := f["properties"].get("cited"))]
    dates = [x["read_at"] for c in found for d in c.values() for x in (d, *d.get("others", []))]
    return {"sites": len(found), **{k: sum(k in c for c in found) for k in FIELDS}, "read_at": max(dates, default=None)}


def with_source(sources: list[dict], key: str, read_at: str | None) -> list[dict]:
    """Elenco delle fonti con la voce `key` alla data indicata: aggiornata se c'è già, in coda se manca, tolta se
    nessun dato la usa più."""
    entry = {**SOURCES[key], "read_at": read_at}
    if not read_at:
        return [s for s in sources if s.get("url") != entry["url"]]
    if any(s.get("url") == entry["url"] for s in sources):
        return [entry if s.get("url") == entry["url"] else s for s in sources]
    return [*sources, entry]


def declared_summary(per_site: dict, unmatched: list[dict], rows: int) -> dict:
    """Parte del riepilogo che racconta le righe dichiarate: la stessa per un calcolo intero e per un aggiornamento."""
    return {"reference_date": DECLARED["reference_date"], "schema": declared.SCHEMA, "rows": rows, "unmatched": unmatched,
            "excluded": [{"osm_id": i, "reason": d["reason"], "cap": d["cap"], "cap_reason": d["cap_reason"],
                          "bound_kind": d["bound_kind"], "source_url": d["source_url"]}
                         for i, d in sorted(per_site.items()) if d["status"] == "excluded"]}


def _in_estimate(d: dict | None) -> tuple:
    """Che cosa di un dato dichiarato pesa sulla stima: nulla, oppure uso e valore."""
    if not d or not any((d.get("status") == "used", d.get("cap"))):
        return ()
    return (*(d.get(k) for k in ESTIMATE_KEYS), d.get("it_mw"), d.get("pue"))


def _energy_used(d: dict | None) -> tuple:
    """Il consumo dichiarato che la stima usa davvero, oppure nulla."""
    return (d.get("energy_mwh"), d.get("pue")) if d and d.get("status") == "used" else ()


def _area_used(d: dict | None) -> float | None:
    """La superficie documentata che la stima usa davvero (issue #199)."""
    return d["area_m2"] if d and d["status"] == "used" else None


def update_files(country: str, folder: Path, facts_text: str, declared_text: str, energy_text: str = "", service_text: str = "",
                 area_text: str = "") -> dict:
    """Aggiorna i dati citati nei file già calcolati. Stima e data dei dati non cambiano; se cambierebbero, si ferma."""
    names = (f"sites_{country}.geojson", f"summary_{country}.json", f"analysis_{country}.json")
    from . import areas, service  # service usa le costanti di questo modulo

    with paths.exclusive(folder):
        if not all((folder / n).is_file() for n in names):
            raise SystemExit(f"mancano {', '.join(names)} in {folder}")
        sites, summary, analysis = (json.loads((folder / n).read_text(encoding="utf-8")) for n in names)
        props = [f["properties"] for f in sites["features"]]
        rows = declared.parse(declared_text)
        per_site, unmatched = declared.attach({p["id"]: p["kind"] for p in props}, rows, DECLARED["reference_date"],
                                              DECLARED["max_age_days"])
        refuted = {p["id"] for p in props if (p.get("verification") or {}).get("status") == "smentito"}
        per_site = declared.refute(per_site, refuted)
        energy, _ = declared.attach_energy({p["id"]: p["kind"] for p in props}, declared.parse_energy(energy_text),
                                           DECLARED["reference_date"])
        energy = declared.refute_energy(energy, refuted)
        idle, unused = service.attach([p["id"] for p in props], service.parse(service_text), DECLARED["reference_date"])
        idle = {i: d for i, d in idle.items() if i not in refuted}
        per_site = declared.refute(per_site, idle.keys(), declared.IDLE)
        energy = declared.refute_energy(energy, idle.keys(), declared.IDLE)
        changed = [p["id"] for p in props if _in_estimate(p.get("declared")) != _in_estimate(per_site.get(p["id"]))
                   or _energy_used(p.get("declared_energy")) != _energy_used(energy.get(p["id"]))]
        changed += [p["id"] for p in props if bool(p.get("service")) != (p["id"] in idle)]
        known, _ = areas.attach([SimpleNamespace(osm_id=p["id"], kind=p["kind"], footprint_m2=p.get("footprint_m2") or 0) for p in props],
                                areas.parse(area_text))
        changed += [p["id"] for p in props if _area_used(p.get("documented_area")) != _area_used(known.get(p["id"]))]
        if changed:
            raise SystemExit(f"I dati di {', '.join(changed)} cambiano la stima: serve un calcolo intero. "
                             "I file restano com'erano.")
        for p in props:
            p["declared"] = per_site.get(p["id"])
        if "service" in summary:            # fonte e note di una riga già attiva possono cambiare, la potenza tolta no
            service.write(sites["features"], idle, {p["id"]: p["service"]["removed_mw"] for p in props
                                                    if p.get("service") and p["service"]["removed_mw"] is not None})
            summary["service"] = service.summary(idle, unused, DECLARED["reference_date"])
        result = attach(sites["features"], facts_text)
        summary["cited"] = result
        summary["declared_power"] = {**summary["declared_power"], **declared_summary(per_site, unmatched, len(rows))}
        read = max((r["read_at"] for r in rows if r["read_at"]), default=None) if per_site else None
        v = summary.get("verification") or {}
        openings = v.get("openings_read_at") if v.get("openings_used") else None      # usate anche dal confronto NO2
        facts_read = max(filter(None, (openings, result["read_at"])), default=None)
        for d in (sites, summary, analysis):
            d["sources"] = with_source(with_source(d["sources"], "calibration_sites", facts_read), "declared_power", read)
            d["sources"] = with_source(d["sources"], "service_status", max((x["read_at"] for x in idle.values()), default=None))
        for n, d, indent in zip(names, (sites, summary, analysis), (None, 2, 2), strict=True):
            paths.replace_text(folder / n, json.dumps(d, ensure_ascii=False, indent=indent))
    return result


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Aggiunge gestore, apertura e potenze citate ai siti già calcolati.")
    ap.add_argument("--country", required=True, help="ISO 3166-1 alpha-2, es. IT")
    ap.add_argument("--data", type=Path, help="cartella dei dati (predefinita: vedi pipeline/paths.py)")
    a = ap.parse_args(argv)
    country = a.country.upper()
    if not re.fullmatch(r"[A-Z]{2}", country):
        raise SystemExit("--country richiede un codice ISO a due lettere, es. IT")
    r = update_files(country, a.data or paths.data_dir(), FACTS_FILE.read_text(encoding="utf-8"),
                     DECLARED_FILE.read_text(encoding="utf-8"), ENERGY_FILE.read_text(encoding="utf-8"),
                     SERVICE_FILE.read_text(encoding="utf-8"), AREAS_FILE.read_text(encoding="utf-8"))
    print(f"Siti con dati citati: {r['sites']} (gestore {r['operator']}, apertura {r['in_service']})")


if __name__ == "__main__":
    main()
