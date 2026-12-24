"""Intensità carbonica della generazione elettrica per paese (gCO2/kWh).

Fonte: Ember (CC BY 4.0), letta dal dataset energia di Our World in Data su GitHub.
È un fattore medio annuo "location-based": non tiene conto di PPA, garanzie
d'origine o autoproduzione del singolo operatore.
"""
from __future__ import annotations

import csv
import os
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


def refresh_dataset(cache_dir: Path, get=requests.get) -> Path:
    """Riscarica il dataset (issue #89). Il file nuovo si scrive accanto e sostituisce il vecchio solo se ha le
    colonne attese e almeno un valore: se qualcosa fallisce resta quello di prima."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / "owid-energy-data.csv"
    new = path.with_name(path.name + ".nuovo")
    try:
        r = get(OWID_URL, timeout=120)
        r.raise_for_status()
        new.write_bytes(r.content)
        with new.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            missing = {"iso_code", "year", COLUMN} - set(reader.fieldnames or [])
            if missing or not any(row.get(COLUMN) for row in reader):
                raise ValueError(f"dataset scaricato senza i dati attesi ({', '.join(sorted(missing)) or COLUMN}): resta il precedente")
        os.replace(new, path)
    finally:
        new.unlink(missing_ok=True)
    return path


def dataset_read_at(cache_dir: Path) -> str | None:
    """Data in cui il dataset è stato scaricato, cioè letto, dalla fonte (AAAA-MM-GG)."""
    path = cache_dir / "owid-energy-data.csv"
    if not path.exists():
        return None
    from datetime import UTC, datetime

    return datetime.fromtimestamp(path.stat().st_mtime, UTC).date().isoformat()


# Intensità per regione (issue #14): fattori ISPRA per i consumi elettrici, usati come rapporto sulla media nazionale.
REGIONAL_DIR = Path(__file__).resolve().parent.parent / "data_reference"


def regional_ratios(text: str) -> dict[str, float]:
    """Rapporto fra il fattore di ogni regione e quello nazionale, per codice ISO 3166-2 (es. IT-25 → 0,966).

    Metodo A: la pipeline moltiplica l'intensità nazionale Ember dell'anno più recente per questo rapporto, così il
    livello resta quello dell'ultimo anno e dalle regioni si prende solo la differenza relativa.
    """
    rows = list(csv.DictReader(line for line in text.splitlines() if line and not line.startswith("#")))
    national = next(float(r["g_co2_kwh"]) for r in rows if "-" not in r["region_code"])
    return {r["region_code"]: round(float(r["g_co2_kwh"]) / national, 4) for r in rows if "-" in r["region_code"]}


def regional_file(iso2: str) -> Path | None:
    p = REGIONAL_DIR / f"regional_ci_{iso2.upper()}.csv"
    return p if p.is_file() else None


def site_intensities(national_ci: float, ratios: dict[str, float], site_regions: dict[str, str]) -> dict[str, float]:
    """Intensità per sito: nazionale × rapporto della regione. Un sito fuori da ogni regione nota resta nazionale."""
    return {i: national_ci * ratios[code] for i, code in site_regions.items() if code in ratios}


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
