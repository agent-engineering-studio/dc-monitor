"""Scarico dei dati per paese: CSV dei siti e pacchetto ZIP con licenza e fonti (issue #8).

Funzioni pure: ricevono i dati già letti e restituiscono testo o byte.
"""
from __future__ import annotations

import csv
import io
import json
import zipfile

COLUMNS = [
    "id", "nome", "operatore", "tipo", "lat", "lon", "impronta_m2", "piani",
    "potenza_it_mw_bassa", "potenza_it_mw_centrale", "potenza_it_mw_alta",
    "consumo_mwh_anno_basso", "consumo_mwh_anno_centrale", "consumo_mwh_anno_alto",
    "emissioni_tco2_anno_basse", "emissioni_tco2_anno_centrali", "emissioni_tco2_anno_alte",
    "affidabilita_stima", "stato_verifica", "generazione_in_loco", "osm_url",
    # in coda, per chi legge già le colonne precedenti (issue #103)
    "potenza_dichiarata_mw", "potenza_dichiarata_tipo", "potenza_dichiarata_limite", "potenza_dichiarata_uso",
    "consumo_dichiarato_mwh", "consumo_dichiarato_uso",      # issue #126
    "in_funzione_alla_data",      # issue #140: «no» vuol dire fuori dalla stima, non zero emissioni
]
# Un valore che inizia con uno di questi caratteri un foglio di calcolo lo esegue come formula.
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: object) -> object:
    """Neutralizza l'iniezione di formule: i nomi arrivano da OpenStreetMap e li scrive chiunque."""
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return "'" + value
    return value


def _onsite(p: dict) -> str:
    g = p.get("onsite_generation")
    if not g:
        return ""
    parts = [f"{n} {c}" for c, n in g["by_class"].items()]
    if g.get("nearby_grid_plants"):
        parts.append(f'{len(g["nearby_grid_plants"])} centrale di rete accanto')
    return ", ".join(parts)


def _declared(p: dict) -> tuple:
    """Valore dichiarato, tipo, minimo o massimo, e uso nella stima: sostituisce, limita o nessuno."""
    d = p.get("declared")
    if not d:
        return "", "", "", ""
    c = p.get("calibration") or {}
    limits = c.get("capped_at_mw") is not None or c.get("range_limit_mw") is not None
    return (d["it_mw"], d["value_type"], d.get("bound_kind") or "non_noto",
            "sostituisce" if d["status"] == "used" else "limita" if limits else "nessuno")


def _declared_energy(p: dict) -> tuple:
    """Consumo annuo dichiarato e uso nella stima: sostituisce l'energia calcolata, oppure nessuno."""
    d = p.get("declared_energy")
    return (d["energy_mwh"], "sostituisce" if d["status"] == "used" else "nessuno") if d else ("", "")


def sites_csv(collection: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(COLUMNS)
    for f in collection["features"]:
        p, (lon, lat) = f["properties"], f["geometry"]["coordinates"]
        v = p.get("verification") or {}
        row = [
            p["id"], p["name"], p["operator"], p["kind"], lat, lon, p["footprint_m2"], p.get("levels") or "",
            p["it_mw"]["low"], p["it_mw"]["central"], p["it_mw"]["high"],
            p["mwh_y"]["low"], p["mwh_y"]["central"], p["mwh_y"]["high"],
            p["tco2_y"]["low"], p["tco2_y"]["central"], p["tco2_y"]["high"],
            p["confidence"], v.get("status", "non eseguita"), _onsite(p), p["osm_url"], *_declared(p), *_declared_energy(p),
            "no" if p.get("service") else "",
        ]
        w.writerow([safe_cell(x) for x in row])
    return out.getvalue()


def license_text(summary: dict) -> str:
    lic = summary["license"]
    lines = [
        f'dc-monitor, dati per il paese {summary["country"]}, elaborati il {summary["generated_at"][:10]}.',
        *([f'Solo i siti nel riquadro {",".join(map(str, z["bbox"]))} (ovest,sud,est,nord)'
           + (f', chiamato «{z["name"]}»' if z["name"] else "") + "."] if (z := summary.get("zone")) else []),
        "",
        f'Licenza dei dati: {lic["license"]} ({lic["license_url"]}).',
        lic["notice"],
        "Ogni valore è una stima con una forbice (colonne bassa, centrale, alta) e un'etichetta di affidabilità.",
        "Il satellite può smentire una stima o segnalarla come incompleta, non confermarne il valore.",
        "",
        "Fonti:",
    ]
    for s in summary["sources"]:
        lines.append(f'- {s["name"]}. {s["attribution"]}. Licenza: {s["license"]}'
                     + (f' ({s["license_url"]})' if s.get("license_url") else "")
                     + (f'. Letta il {s["read_at"]}' if s.get("read_at") else "") + ".")
    lines += ["", "Metodologia: pagina metodologia.html del sito."]
    return "\n".join(lines) + "\n"


def _without_zones(collection: dict, summary: dict) -> tuple[dict, dict]:
    """Toglie dai file ODbL le medie per zona (issue #81): derivano da dati ENTSO-E/Terna non riutilizzabili in ODbL."""
    feats = [{**f, "properties": {k: v for k, v in f["properties"].items() if k != "ci_zone"}} for f in collection["features"]]
    summ = {k: v for k, v in summary.items() if k != "carbon_intensity_zones"}
    if "sources" in summ:
        summ["sources"] = [s for s in summ["sources"] if "ENTSO-E" not in s.get("name", "")]
    coll = {**collection, "features": feats}
    if "sources" in coll:
        coll["sources"] = [s for s in coll["sources"] if "ENTSO-E" not in s.get("name", "")]
    return coll, summ


def package(country: str, collection: dict, summary: dict) -> bytes:
    collection, summary = _without_zones(collection, summary)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LICENZA.txt", license_text(summary))
        z.writestr(f"siti_{country}.csv", sites_csv(collection))
        z.writestr(f"siti_{country}.geojson", json.dumps(collection, ensure_ascii=False))
        z.writestr(f"riepilogo_{country}.json", json.dumps(summary, ensure_ascii=False, indent=2))
    return buf.getvalue()
