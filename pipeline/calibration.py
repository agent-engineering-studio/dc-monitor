"""Taratura delle soglie di verifica su siti dalla storia nota (issue #4). Funzioni pure: nessuna chiamata di rete.

Riferimenti: data_reference/calibration_sites.csv (date di inizio lavori e di entrata in esercizio con fonte) e i
controlli negativi in tests/fixtures/cdse_s2_controlli_negativi_*.json (campi, parcheggi, capannoni che non sono data
center). Le serie reali stanno nelle fixture cdse_s2_taratura_* e cdse_s5p_taratura_*; scripts/calibrate_rules.py
stampa il confronto.

Che cosa si può tarare e che cosa no, con questi dati:
- la data che Sentinel-2 ricava è la rimozione della vegetazione: si confronta con l'inizio dei lavori, dove noto, e
  deve precedere l'entrata in esercizio;
- un sito costruito su un'area già senza vegetazione (edificio esistente, area industriale) non si può datare;
- un sito entrato in esercizio prima dell'inizio della serie deve risultare già costruito.
"""
from __future__ import annotations

import csv
import io
from dataclasses import replace

from . import verify

SERIES_START = "2018-07"


def _idx(m: str) -> int:
    return int(m[:4]) * 12 + int(m[5:7])


def months_between(a: str, b: str) -> int:
    """b - a in mesi (AAAA-MM)."""
    return _idx(b) - _idx(a)


def load_reference(text: str) -> dict[str, dict]:
    """Per sito: {campo: riga} dal CSV dei siti noti; per campo vale la prima riga (la fonte più forte va prima)."""
    rows = csv.DictReader(io.StringIO("\n".join(line for line in text.splitlines() if not line.startswith("#"))))
    out: dict[str, dict] = {}
    for r in rows:
        out.setdefault(r["osm_id"], {}).setdefault(r["field"], r)
    return out


def reference_read_at(text: str) -> str | None:
    rows = csv.DictReader(io.StringIO("\n".join(line for line in text.splitlines() if not line.startswith("#"))))
    dates = [r["read_at"] for r in rows if r.get("read_at")]
    return max(dates) if dates else None


def declared_openings(text: str) -> dict[str, str]:
    """Mese di entrata in esercizio per sito, solo dove la fonte indica il mese (precision «esatta»)."""
    return {i: r["in_service"]["value"] for i, r in load_reference(text).items()
            if r.get("in_service") and r["in_service"]["precision"] == "esatta"}


def expected_building(ref: dict) -> dict:
    """Che cosa ci si aspetta dal controllo Sentinel-2, dalla storia documentata del sito."""
    land = (ref.get("land_before") or {}).get("value")
    works = ref.get("works_start")
    service = ref.get("in_service")
    if service and service["value"] < SERIES_START or works and works["value"] < SERIES_START and works["precision"] == "esatta":
        return {"result": "compatibile", "dating": "già costruito", "why": "in esercizio o in costruzione prima della serie"}
    if land in ("edificio_esistente", "industriale"):
        return {"result": "compatibile", "dating": "non databile", "why": f"area già senza vegetazione ({land})"}
    if works or service:
        return {"result": "compatibile", "dating": "databile", "why": "costruito durante la serie"}
    return {"result": None, "dating": None, "why": "storia non documentata"}


def evaluate_building(series: list[dict], ref: dict, rules: verify.Rules) -> dict:
    """Esito ottenuto contro esito atteso; errore in mesi rispetto all'inizio lavori e anticipo sull'esercizio."""
    got = verify.building_check(series, rules)
    exp = expected_building(ref)
    since = got.get("built_since")
    works, service = ref.get("works_start"), ref.get("in_service")
    row = {"expected": exp["result"], "dating": exp["dating"], "why": exp["why"], "got": got["result"],
           "built_since": since, "ndvi_recent": got.get("ndvi_recent"),
           "works_start": works and works["value"], "works_precision": works and works["precision"],
           "in_service": service and service["value"],
           "error_vs_works_months": None, "lead_before_service_months": None, "ok": None}
    if exp["result"] is None:
        return row
    ok = got["result"] == exp["result"]
    if exp["dating"] == "già costruito":
        ok = ok and since is None
    elif exp["dating"] == "databile" and since:
        if works:
            row["error_vs_works_months"] = months_between(works["value"], since)
        if service:
            row["lead_before_service_months"] = months_between(since, service["value"])
            ok = ok and row["lead_before_service_months"] > 0        # i lavori precedono l'esercizio
        if works and works["precision"] == "entro":
            ok = ok and since <= works["value"]                        # «entro»: il mese vero è uguale o precedente
    elif exp["dating"] == "databile":
        ok = False                                                     # costruito nella serie, ma non datato
    row["ok"] = ok
    return row


NEGATIVE_EXPECTED = {
    # un campo deve risultare vegetato: altrimenti il controllo darebbe per costruito un campo
    "farmland": "non_costruito",
    # parcheggi e capannoni risultano costruiti: il controllo vede la superficie, non che cosa c'è dentro. È il limite
    # dichiarato (l'NDVI non distingue un data center da un capannone): l'identità del sito la dà OSM, non il satellite.
    "parking": "compatibile",
    "warehouse": "compatibile",
}


def evaluate_negatives(controls: list[dict], rules: verify.Rules) -> list[dict]:
    out = []
    for c in controls:
        got = verify.building_check(c["series"], rules)
        exp = NEGATIVE_EXPECTED[c["class"]]
        out.append({"osm_id": c["osm_id"], "class": c["class"], "area_m2": c["area_m2"], "expected": exp,
                    "got": got["result"], "ndvi_recent": got.get("ndvi_recent"), "built_since": got.get("built_since"),
                    "ok": got["result"] == exp})
    return out


def sweep(sites: dict[str, list[dict]], refs: dict[str, dict], controls: list[dict], rules: verify.Rules,
          vegetated=(0.35, 0.40, 0.45, 0.50), built=(0.20, 0.25, 0.30)) -> list[dict]:
    """Esiti corretti al variare delle due soglie NDVI: per vedere se il valore scelto sta in un intervallo stabile."""
    out = []
    for v in vegetated:
        for b in built:
            if b >= v:
                continue
            r = replace(rules, ndvi_vegetated=v, ndvi_built=b)
            rows = [evaluate_building(sites[i], refs[i], r) for i in sites if i in refs]
            rows = [x for x in rows if x["ok"] is not None]
            neg = evaluate_negatives(controls, r)
            out.append({"ndvi_vegetated": v, "ndvi_built": b, "sites_ok": sum(x["ok"] for x in rows), "sites": len(rows),
                        "negatives_ok": sum(x["ok"] for x in neg), "negatives": len(neg),
                        "farmland_built": sum(1 for x in neg if x["class"] == "farmland" and x["got"] != "non_costruito")})
    return out


def evaluate_no2(series: list[dict], in_service: str, ndvi_since: str | None, rules: verify.Rules) -> dict:
    """Variazione del rapporto sito/sfondo con la data di esercizio documentata e con quella ricavata da Sentinel-2.

    La soglia di potenza non si applica: qui si guarda il segnale, non si decide lo stato del sito."""
    r = replace(rules, no2_min_it_mw=0)
    by_service = verify.no2_check(series, in_service, 1.0, r)
    by_ndvi = verify.no2_check(series, ndvi_since, 1.0, r) if ndvi_since else None
    return {"in_service": in_service, "ndvi_since": ndvi_since,
            "change_by_service": by_service.get("change"), "result_by_service": by_service["result"],
            "months": (by_service.get("months_before"), by_service.get("months_after")),
            "change_by_ndvi": by_ndvi.get("change") if by_ndvi else None}
