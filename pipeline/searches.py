"""Registro delle ricerche di dati pubblici (issue #126): che cosa si è cercato, dove, quando e con quale esito.

Serve a non chiamare lacuna una ricerca mai fatta. Un dato usato o citato si riconosce dai dati stessi; qui stanno solo
gli altri due esiti. Una coppia (sito, dato) che non compare vale «non ancora cercato». Funzioni pure; il file è
data_reference/source_searches.csv, compilato a mano.
"""
from __future__ import annotations

import csv
import io

from .declared import DATE_RE, URL_RE

COLUMNS = ("scope", "datum", "status", "url", "checked_at", "note", "note_en")      # scope: id OSM, codice di regione, o * per il paese
DATA = ("power", "energy", "operator", "generators", "size", "opening", "ground_air", "list")
STATUSES = ("pubblico_non_riusabile", "non_trovato")


def load(text: str, country: str) -> list[dict]:
    """Righe del paese, tutte controllate: una riga non valida ferma la lettura."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    out = []
    for n, raw in enumerate(csv.DictReader(io.StringIO("\n".join(lines))), 1):
        r = {k: (raw.get(k) or "").strip() for k in COLUMNS}
        if not (all(r.values()) and r["datum"] in DATA and r["status"] in STATUSES and URL_RE.match(r["url"])
                and DATE_RE.match(r["checked_at"])):
            raise ValueError(f"source_searches.csv, riga {n}: valore mancante o non valido")
        if raw["country"].strip() == country:
            out.append(r)
    return out
