"""Prova delle chiamate reali al Copernicus Data Space (issue #3).

Invia una richiesta Sentinel-2 sull'impronta di un sito e una Sentinel-5P sul suo riquadro, stampa
tempo, unità di elaborazione spese e serie lette, e salva le risposte grezze per i test.

    set -a; . ./.env; set +a          # CDSE_CLIENT_ID e CDSE_CLIENT_SECRET, mai in file tracciati
    python -m scripts.probe_cdse --site w945724439 --from 2022-01-01 --to 2026-12-01 --save tests/fixtures/

Il sito si cerca nella risposta Overpass registrata (--overpass-json). Le risposte salvate non contengono
il token: la richiesta lo porta nell'intestazione, la risposta no.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date
from pathlib import Path

from pipeline import osm, s5p, sentinel2


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--site", required=True, help="identificativo OSM, es. w945724439")
    p.add_argument("--overpass-json", type=Path, default=Path("tests/fixtures/overpass_IT_2026-12-13.json"))
    p.add_argument("--from", dest="date_from", default="2022-01-01")
    p.add_argument("--to", dest="date_to", default="2026-12-01")
    p.add_argument("--no2-from", help="inizio del periodo Sentinel-5P (predefinito: un anno prima di --to)")
    p.add_argument("--save", type=Path, help="cartella dove salvare le risposte grezze")
    a = p.parse_args()

    sites, _ = osm.parse(json.loads(a.overpass_json.read_text(encoding="utf-8")))
    site = next((s for s in sites if s.osm_id == a.site), None)
    if site is None:
        raise SystemExit(f"{a.site} non è nella risposta {a.overpass_json}")
    print(f"{site.osm_id} {site.name or '(senza nome)'}: {site.kind}, {site.footprint_m2:.0f} m², {site.lat:.5f} {site.lon:.5f}")

    token = s5p.TokenSource()
    today = date.today().isoformat()
    no2_from = a.no2_from or f"{int(a.date_to[:4]) - 1}{a.date_to[4:]}"
    requests_ = []
    if site.rings:
        requests_.append(("s2", sentinel2.build_request(max(site.rings, key=osm.ring_area_m2), a.date_from, a.date_to),
                          sentinel2.parse_response))
    requests_.append(("s5p", s5p.build_request(site.lat, site.lon, 0.05, no2_from, a.date_to), s5p.parse_response))

    for name, body, parse in requests_:
        before, t0 = token.processing_units, time.monotonic()
        payload = s5p.post_statistics(token, body)
        series = parse(payload)
        print(f"\n{name}: {time.monotonic() - t0:.1f} s, {token.processing_units - before:.3f} unità di elaborazione, "
              f"{len(payload.get('data', []))} intervalli, {len(series)} mesi validi")
        for m in series:
            print("  ", json.dumps(m))
        if a.save:
            out = a.save / f"cdse_{name}_{site.osm_id}_{today}.json"
            out.write_text(json.dumps(payload), encoding="utf-8")
            print("   salvata in", out)
    print("\nconsumo totale:", token.usage())


if __name__ == "__main__":
    main()
