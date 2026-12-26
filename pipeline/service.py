"""Siti non ancora in funzione alla data dello scenario (issue #140): valgono zero, e la loro potenza resta non attribuita.

I dati stanno in data_reference/service_status.csv, una riga per sito con la frase della fonte copiata alla lettera.
Una riga conta solo se una persona l'ha approvata (`checked_at`). Funzioni pure.
"""
from __future__ import annotations

import csv
import io
import re

from .cited import LINKS
from .config import SOURCES
from .declared import DATE_RE, URL_RE

COLUMNS = ("osm_id", "state", "opened", "state_date", "partial", "site_link", "source_url", "source_title", "published_date",
           "quote", "read_at", "checked_at", "note", "note_en")
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
PARTIAL = ("si", "no", "non_noto")
# motivo scritto accanto a un dato dichiarato che il sito non può usare, perché alla data dello scenario non era attivo
REASON = "sito_non_in_funzione"


def parse(text: str) -> list[dict]:
    lines = "\n".join(x for x in text.splitlines() if not x.startswith("#"))
    return [{k: (r.get(k) or "").strip() for k in COLUMNS} for r in csv.DictReader(io.StringIO(lines))]


def why_counted(row: dict, known: bool, scenario_date: str) -> str:
    """Motivo per cui il sito resta nella stima, oppure stringa vuota se alla data dello scenario non era in funzione."""
    if not known:
        return "sito_non_trovato"
    if not (URL_RE.match(row["source_url"]) and row["quote"] and DATE_RE.match(row["read_at"])):
        return "fonte_non_valida"
    if row["site_link"] not in LINKS or row["partial"] not in PARTIAL:
        return "riga_incompleta"
    if row["state"] == "aperto_dopo":
        if not MONTH_RE.match(row["opened"]):
            return "data_non_indicata"
        if row["opened"] <= scenario_date[:7]:
            return "aperto_prima"
    elif row["state"] == "in_costruzione":
        if not DATE_RE.match(row["state_date"]):
            return "data_non_indicata"
        if row["state_date"] < scenario_date:      # un cantiere visto prima può essere finito in tempo
            return "stato_troppo_vecchio"
    else:
        return "stato_non_valido"
    if row["partial"] == "si":
        return "attivo_in_parte"
    return "" if DATE_RE.match(row["checked_at"]) else "non_verificato"


def attach(site_ids, rows: list[dict], scenario_date: str) -> tuple[dict[str, dict], list[dict]]:
    """({sito: dato con la sua fonte} per i siti non in funzione, righe che non hanno effetto con il motivo).

    Due righe per lo stesso sito che non dicono la stessa cosa si annullano: decide una persona.
    """
    ids, idle, unused = set(site_ids), {}, []
    reasons: dict[str, list[str]] = {}
    for r in rows:
        reasons.setdefault(r["osm_id"], []).append(why_counted(r, r["osm_id"] in ids, scenario_date))
    for r in rows:
        mine = reasons[r["osm_id"]]
        why = why_counted(r, r["osm_id"] in ids, scenario_date) or ("fonti_in_conflitto" if any(mine) else "")
        if why:
            unused.append({"osm_id": r["osm_id"], "reason": why})
        elif r["osm_id"] not in idle:
            idle[r["osm_id"]] = {"scenario_date": scenario_date,
                                 **{k: r[k] or None for k in COLUMNS if k != "osm_id"}}
    return idle, unused


def write(features: list[dict], idle: dict[str, dict], removed: dict[str, float]) -> None:
    """Scrive `service` nei siti: None per quelli nella stima. `removed_mw` è la potenza passata alla quota non attribuita."""
    for f in features:
        i = f["properties"]["id"]
        f["properties"]["service"] = {**idle[i], "removed_mw": round(removed[i], 1) if i in removed else None} if i in idle else None


def with_power(features: list[dict], removed: dict[str, float]) -> list[dict]:
    """Copia dei siti dove quelli non in funzione hanno la potenza tolta alla stima, per il solo confronto NO2."""
    out = []
    for f in features:
        p = f["properties"]
        mw = removed.get(p["id"])
        out.append(f if mw is None else {**f, "properties": {**p, "it_mw": {"low": mw, "central": mw, "high": mw}}})
    return out


def sources(idle: dict[str, dict]) -> list[dict]:
    return [{**SOURCES["service_status"], "read_at": max(d["read_at"] for d in idle.values())}] if idle else []


def summary(idle: dict[str, dict], unused: list[dict], scenario_date: str) -> dict:
    return {"reference_date": scenario_date, "not_in_service": sorted(idle), "unused": unused,
            "read_at": max((d["read_at"] for d in idle.values()), default=None)}
