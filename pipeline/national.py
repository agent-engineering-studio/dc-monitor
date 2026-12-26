"""Totali nazionali di potenza IT per la calibrazione (issue #9), da data_reference/national_it_mw.csv.

Un paese senza valore usa la stima non calibrata. Ogni valore porta che cosa rappresenta e la sua fonte.
"""
from __future__ import annotations

import csv
import io
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NATIONAL_FILE = ROOT / "data_reference" / "national_it_mw.csv"
CONSUMPTION_FILE = ROOT / "data_reference" / "national_consumption.csv"
CONSUMPTION_FIELDS = ("year", "perimeter", "perimeter_en", "source_title", "source_title_en", "source_url", "license",
                      "license_en", "license_url", "read_at", "quote")
KIND_EN = {"installata": "installed", "contrattualizzata": "contracted", "stimata dal consumo": "estimated from consumption",
           "non indicato": "not stated"}


def _rows(text: str) -> list[dict]:
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    rows = csv.DictReader(io.StringIO("\n".join(lines)))
    # una virgola di troppo sposta i campi: la riga non si usa, ma non ferma il calcolo degli altri paesi
    return [{k: (v or "").strip() for k, v in r.items()} for r in rows if None not in r]


def parse(text: str) -> dict[str, dict]:
    out = {}
    for row in _rows(text):
        try:
            row["it_mw"] = float(row["it_mw"]) if row["it_mw"] else None
        except ValueError:
            row["it_mw"] = None
        if row["it_mw"] is not None and not row["source_url"].startswith("https://"):
            row["it_mw"] = None                       # un totale senza fonte non calibra nulla
        out[row["country"].upper()] = row
    return out


def load(path: Path = NATIONAL_FILE) -> dict[str, dict]:
    return parse(path.read_text(encoding="utf-8")) if path.is_file() else {}


def reference_mw(country: str, table: dict | None = None) -> float | None:
    row = (load() if table is None else table).get(country.upper())
    return row["it_mw"] if row else None


def source(row: dict) -> dict:
    """Voce delle fonti del riepilogo per un totale nazionale."""
    kind = row.get("value_kind") or "non indicato"
    title_en, kind_en = row.get("source_title_en") or row["source_title"], KIND_EN.get(kind, kind)
    return {"name": f"{row['source_title']} ({kind}, {row['year']})", "name_en": f"{title_en} ({kind_en}, {row['year']})",
            "license": "dato citato, fornito a mano", "license_en": "cited figure, entered by hand", "license_url": "",
            "attribution": row["source_title"], "url": row["source_url"], "read_at": row["read_at"] or None}


def parse_consumption(text: str) -> dict[str, list[dict]]:
    """Consumi nazionali stimati da fonti ufficiali (issue #158), da mostrare accanto alla stima. Non entrano mai nel
    calcolo. Un paese può averne più d'uno: se le fonti non concordano si mostrano tutte.
    Una riga incompleta, senza fonte o con la forbice rovesciata non si mostra."""
    out = {}
    for row in _rows(text):
        try:
            low, high = float(row["twh_low"]), float(row["twh_high"])
        except ValueError:
            continue
        if all(row[k] for k in CONSUMPTION_FIELDS) and row["source_url"].startswith("https://") and 0 < low <= high < math.inf:
            out.setdefault(row["country"].upper(), []).append(
                {"twh": {"low": low, "high": high}, **{k: row[k] for k in CONSUMPTION_FIELDS}})
    return out


def consumption(country: str, table: dict | None = None) -> list[dict]:
    if table is None:
        table = parse_consumption(CONSUMPTION_FILE.read_text(encoding="utf-8")) if CONSUMPTION_FILE.is_file() else {}
    return table.get(country.upper(), [])
