"""Superficie del data center secondo una fonte, quando il contorno su OpenStreetMap è più grande (issue #199).

Un contorno che copre un intero complesso gonfia la potenza ricavata dalla superficie. Se una fonte dice quanto è grande
il data center, la stima usa quel valore. I dati stanno in data_reference/site_areas.csv, una riga per sito con la frase
della fonte copiata alla lettera; una riga conta solo se una persona l'ha approvata (`checked_at`). La superficie del
contorno resta pubblicata com'è. Funzioni pure.
"""
from __future__ import annotations

from .config import SOURCES
from .declared import DATE_RE, URL_RE, _num, _rows
from .osm import Site

COLUMNS = ("osm_id", "area_m2", "source_url", "source_title", "published_date", "quote", "read_at", "checked_at", "note", "note_en")


def parse(text: str) -> list[dict]:
    rows = _rows(text, COLUMNS)
    for r in rows:
        r["area_m2"] = _num(r["area_m2"])
    return rows


def why_unused(row: dict, site: Site) -> str:
    """Motivo per cui la stima non usa questa superficie, oppure stringa vuota se la usa."""
    if not row["area_m2"] or row["area_m2"] <= 0:
        return "valore_non_valido"
    if not (URL_RE.match(row["source_url"]) and row["quote"] and DATE_RE.match(row["read_at"])):
        return "fonte_non_valida"
    if site.kind == "point":
        return "senza_contorno"
    if row["area_m2"] >= site.footprint_m2:        # serve solo a togliere ciò che il contorno ha in più
        return "non_piu_piccola"
    return "" if DATE_RE.match(row["checked_at"]) else "non_verificata"


def attach(sites: list[Site], rows: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """({sito: superficie con la sua fonte e l'uso che se ne fa}, identificativi che non trovano un sito).

    Due righe approvate per lo stesso sito con valori diversi si annullano: decide una persona. Una riga che da sola non
    avrebbe effetto non ne toglie a un'altra.
    """
    by_id, per_site, unmatched = {s.osm_id: s for s in sites}, {}, []
    values: dict[str, set] = {}
    for r in rows:
        if r["osm_id"] in by_id and not why_unused(r, by_id[r["osm_id"]]):
            values.setdefault(r["osm_id"], set()).add(r["area_m2"])
    for r in rows:
        i = r["osm_id"]
        if i not in by_id:
            unmatched.append(i)
            continue
        why = why_unused(r, by_id[i]) or ("fonti_in_conflitto" if len(values[i]) > 1 else "")
        if i not in per_site or (not why and per_site[i]["status"] != "used"):
            per_site[i] = {"status": "excluded" if why else "used", "reason": why or None,
                           "area_m2": r["area_m2"], **{k: r[k] or None for k in COLUMNS[2:]}}
    return per_site, unmatched


def apply(sites: list[Site], per_site: dict[str, dict]) -> None:
    """Dà ai siti la superficie da usare nella stima. `footprint_m2` non cambia."""
    for s in sites:
        d = per_site.get(s.osm_id)
        s.area_m2 = d["area_m2"] if d and d["status"] == "used" else None


def write(features: list[dict], per_site: dict[str, dict]) -> None:
    for f in features:
        f["properties"]["documented_area"] = per_site.get(f["properties"]["id"])


def sources(per_site: dict[str, dict]) -> list[dict]:
    read = [d["read_at"] for d in per_site.values() if d["read_at"]]
    return [{**SOURCES["site_areas"], "read_at": max(read)}] if read else []
