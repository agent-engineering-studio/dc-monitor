"""Estrae i confini delle regioni di un paese da Natural Earth admin-1 (issue #22).

    python -m pipeline.boundaries.genera ne_10m_admin_1_states_provinces.geojson IT

Il file di ingresso si scarica a mano, per esempio da
https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_admin_1_states_provinces.geojson
Natural Earth è di pubblico dominio. Per l'Italia le unità admin-1 sono le province, ciascuna con il
codice ISO della regione (region_cod): il nome della regione si prende da pycountry, perché in Natural
Earth è a volte in inglese. Le coordinate si arrotondano a 4 decimali (circa 10 m), molto meno
dell'approssimazione della scala 1:10 milioni.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pycountry

HERE = Path(__file__).resolve().parent
# Natural Earth usa per alcune regioni francesi codici che non sono in ISO 3166-2, quelli dei siti (vedi pipeline/places.py).
ISO_CODES = {"FR-COR": "FR-20R", "FR-GUA": "FR-971", "FR-MTQ": "FR-972", "FR-GUF": "FR-973", "FR-LRE": "FR-974", "FR-MAY": "FR-976"}


def _round(coords):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], 4), round(coords[1], 4)]
    return [_round(c) for c in coords]


def extract(fc: dict, country: str) -> dict:
    out = []
    for f in fc["features"]:
        p = f["properties"]
        if p.get("iso_a2") != country:
            continue
        code = (p.get("region_cod") or p.get("iso_3166_2")).strip()      # «FR-IDF» nel file finisce con una tabulazione
        code = ISO_CODES.get(code, code)
        sub = pycountry.subdivisions.get(code=code)
        out.append({"type": "Feature", "geometry": {"type": f["geometry"]["type"], "coordinates": _round(f["geometry"]["coordinates"])},
                    "properties": {"region_code": code, "region": sub.name if sub else p.get("region") or code,
                                   "unit": p.get("name")}})
    out.sort(key=lambda f: (f["properties"]["region_code"], f["properties"]["unit"] or ""))
    return {"type": "FeatureCollection", "features": out}


if __name__ == "__main__":
    src, country = Path(sys.argv[1]), sys.argv[2].upper()
    fc = extract(json.loads(src.read_text(encoding="utf-8")), country)
    dst = HERE / f"regions_{country}.geojson"
    dst.write_text(json.dumps(fc, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{dst.name}: {len(fc['features'])} unità, {len({f['properties']['region'] for f in fc['features']})} regioni")
