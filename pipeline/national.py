"""Totali nazionali di potenza IT per la calibrazione (issue #9), da data_reference/national_it_mw.csv.

Un paese senza valore usa la stima non calibrata. Ogni valore porta che cosa rappresenta e la sua fonte.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NATIONAL_FILE = ROOT / "data_reference" / "national_it_mw.csv"
KIND_EN = {"installata": "installed", "contrattualizzata": "contracted", "stimata dal consumo": "estimated from consumption",
           "non indicato": "not stated"}


def parse(text: str) -> dict[str, dict]:
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    out = {}
    for r in csv.DictReader(io.StringIO("\n".join(lines))):
        row = {k: (v or "").strip() for k, v in r.items()}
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
