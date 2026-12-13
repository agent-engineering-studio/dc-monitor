"""Intensità carbonica della generazione elettrica per paese (gCO2/kWh).

Fonte: Ember (CC BY 4.0), letta dal dataset energia di Our World in Data su GitHub.
È un fattore medio annuo "location-based": non tiene conto di PPA, garanzie
d'origine o autoproduzione del singolo operatore.
"""
from __future__ import annotations

import csv
from pathlib import Path

import pycountry
import requests

OWID_URL = "https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv"
COLUMN = "carbon_intensity_elec"


def iso2_to_iso3(iso2: str) -> str:
    c = pycountry.countries.get(alpha_2=iso2.upper())
    if c is None:
        raise ValueError(f"Codice paese sconosciuto: {iso2}")
    return c.alpha_3


def ensure_dataset(cache_dir: Path) -> Path:
    path = cache_dir / "owid-energy-data.csv"
    if not path.exists():
        cache_dir.mkdir(parents=True, exist_ok=True)
        r = requests.get(OWID_URL, timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path


def dataset_read_at(cache_dir: Path) -> str | None:
    """Data in cui il dataset è stato scaricato, cioè letto, dalla fonte (AAAA-MM-GG)."""
    path = cache_dir / "owid-energy-data.csv"
    if not path.exists():
        return None
    from datetime import UTC, datetime

    return datetime.fromtimestamp(path.stat().st_mtime, UTC).date().isoformat()


def carbon_intensity(iso2: str, cache_dir: Path) -> tuple[float, int]:
    """Ritorna (gCO2/kWh, anno) per l'ultimo anno disponibile."""
    iso3 = iso2_to_iso3(iso2)
    best: tuple[float, int] | None = None
    with ensure_dataset(cache_dir).open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["iso_code"] == iso3 and row.get(COLUMN):
                year = int(row["year"])
                if best is None or year > best[1]:
                    best = (float(row[COLUMN]), year)
    if best is None:
        raise LookupError(f"Nessuna intensità carbonica disponibile per {iso3}")
    return best
