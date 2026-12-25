"""Applica le regole di verifica ai siti dalla storia nota e ai controlli negativi (issue #4). Senza rete.

    python -m scripts.calibrate_rules              # tabella in testo
    python -m scripts.calibrate_rules --json       # risultati completi

Legge data_reference/calibration_sites.csv e le serie registrate in tests/fixtures/ (cdse_s2_taratura_*,
cdse_s2_controlli_negativi_*, cdse_s5p_taratura_*). Per rileggere le serie dal servizio vedi docs/riferimenti/verifica.md.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pipeline import calibration, verify

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"


def latest(pattern: str) -> Path | None:
    files = sorted(FIX.glob(pattern))
    return files[-1] if files else None


def run(rules: verify.Rules | None = None) -> dict:
    rules = rules or verify.Rules()
    refs = calibration.load_reference((ROOT / "data_reference" / "calibration_sites.csv").read_text(encoding="utf-8"))
    s2 = json.loads(latest("cdse_s2_taratura_*.json").read_text(encoding="utf-8"))["sites"]
    sites = {i: v["series"] for i, v in s2.items() if v["series"]}
    neg = json.loads(latest("cdse_s2_controlli_negativi_*.json").read_text(encoding="utf-8"))["controls"]
    building = {i: calibration.evaluate_building(sites[i], refs[i], rules) for i in sorted(sites) if i in refs}
    out = {"building": building, "negatives": calibration.evaluate_negatives(neg, rules),
           "sweep": calibration.sweep(sites, refs, neg, rules), "no2": {}}
    p = latest("cdse_s5p_taratura_*.json")
    if p:
        for i, v in json.loads(p.read_text(encoding="utf-8"))["sites"].items():
            since = building.get(i, {}).get("built_since")
            out["no2"][i] = calibration.evaluate_no2(v["series"], v["in_service"], since, rules)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    res = run()
    if ap.parse_args().json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print("Sentinel-2, siti noti:")
    for i, r in res["building"].items():
        if r["ok"] is None:
            continue
        print(f"  {i:13} atteso {r['expected']:<12} ({r['dating']:<14}) ottenuto {r['got']:<16} da {r['built_since'] or '-':7} "
              f"lavori {r['works_start'] or '-':7}{'≤' if r['works_precision'] == 'entro' else ' '} esercizio {r['in_service'] or '-':7} "
              f"err {r['error_vs_works_months'] if r['error_vs_works_months'] is not None else '-':>3} "
              f"anticipo {r['lead_before_service_months'] if r['lead_before_service_months'] is not None else '-':>3}  "
              f"{'ok' if r['ok'] else 'NO'}")
    print("Controlli negativi:")
    for r in res["negatives"]:
        print(f"  {r['osm_id']:11} {r['class']:9} {r['area_m2']:>7} m²  atteso {r['expected']:<13} ottenuto {r['got']:<16} "
              f"NDVI {r['ndvi_recent']}  {'ok' if r['ok'] else 'NO'}")
    print("Soglie NDVI (vegetato / costruito): siti corretti, negativi corretti, campi dati per costruiti")
    for s in res["sweep"]:
        print(f"  {s['ndvi_vegetated']:.2f} / {s['ndvi_built']:.2f}: {s['sites_ok']}/{s['sites']}, "
              f"{s['negatives_ok']}/{s['negatives']}, {s['farmland_built']}")
    if res["no2"]:
        print("NO2, rapporto sito/sfondo dopo l'entrata in esercizio documentata (e con la data Sentinel-2):")
        for i, r in res["no2"].items():
            print(f"  {i:13} esercizio {r['in_service']} {r['result_by_service']:<17} variazione {r['change_by_service']} "
                  f"mesi {r['months']}  con data S2 {r['ndvi_since']}: {r['change_by_ndvi']}")


if __name__ == "__main__":
    main()
