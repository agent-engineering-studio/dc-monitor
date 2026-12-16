"""Copertura di OpenStreetMap: quanti data center noti da fonti pubbliche risultano mappati (issue #21).

    python -m pipeline.coverage --refresh-wikidata IT      # aggiorna le voci di Wikidata nell'elenco di riferimento

L'elenco di riferimento è data_reference/known_sites.csv: una riga per sito noto, con fonte, licenza e
data di lettura. Si usano solo fonti la cui licenza permette di pubblicare il confronto (vedi #8):
oggi Wikidata (CC0). PeeringDB non è usato: i suoi termini vietano di ripubblicare i dati senza permesso.

Il confronto con OSM è deterministico (funzioni pure) e divide i siti noti in tre gruppi:
- «presente»: un sito OSM con tag da data center vicino, e con un nome compatibile se non è vicinissimo;
- «generico»: nessun data center in OSM, ma un edificio o un'area senza quei tag nel punto indicato;
- «assente»: nulla in OSM, oppure solo un data center con un nome diverso (da verificare).
Il modello entra solo dove la regola non basta: dire se due nomi diversi indicano lo stesso sito. La sua
risposta resta una proposta con provenienza e non cambia i gruppi.

I candidati non entrano nella stima. La correzione si fa in OpenStreetMap, a mano, da una persona che
ha verificato il sito: nessuna modifica automatica, nessun dato copiato in OSM da fonti incompatibili.
"""
from __future__ import annotations

import argparse
import csv
import io
import math
import re
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from . import ai
from .config import COVERAGE

ROOT = Path(__file__).resolve().parent.parent
KNOWN_FILE = ROOT / "data_reference" / "known_sites.csv"
KNOWN_COLUMNS = ("ref_id", "country", "name", "operator", "lat", "lon", "address", "source_name", "source_url",
                 "license", "read_at")
STOP = {"data", "center", "centre", "datacenter", "datacentre", "dc", "campus", "hub", "the", "di", "del", "della", "de", "spa", "srl"}


# ---------- elenco di riferimento ----------

def parse_known(text: str, country: str) -> list[dict]:
    """Righe del paese con coordinate leggibili. Le righe che iniziano con # sono commenti."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    out = []
    for r in csv.DictReader(io.StringIO("\n".join(lines))):
        row = {k: (r.get(k) or "").strip() for k in KNOWN_COLUMNS}
        try:
            row["lat"], row["lon"] = float(row["lat"]), float(row["lon"])
        except ValueError:
            continue
        if row["country"].upper() == country.upper() and row["source_url"].startswith("https://"):
            out.append(row)
    return out


def sources_of(known: list[dict]) -> list[dict]:
    """Fonti dell'elenco di riferimento, con licenza e data di lettura più recente."""
    by: dict[tuple, dict] = {}
    for k in known:
        key = (k["source_name"], k["license"])
        d = by.setdefault(key, {"name": k["source_name"], "license": k["license"], "read_at": k["read_at"], "sites": 0})
        d["sites"] += 1
        d["read_at"] = max(d["read_at"], k["read_at"])
    return list(by.values())


# ---------- confronto (funzioni pure) ----------

def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(h))


def tokens(*names: str) -> set[str]:
    s = unicodedata.normalize("NFKD", " ".join(n or "" for n in names)).encode("ascii", "ignore").decode().lower()
    return {t for t in re.findall(r"[a-z0-9]+", s) if t not in STOP and len(t) > 1}


def name_similarity(ref: dict, site: dict) -> float:
    """Quota di parole in comune fra nome e operatore dei due record (0-1), senza le parole generiche."""
    a, b = tokens(ref["name"], ref["operator"]), tokens(site.get("name", ""), site.get("operator", ""))
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def classify(ref: dict, sites: list[dict], generic: list[dict] | None) -> dict:
    """Gruppo di un sito noto. `sites` sono i data center OSM, `generic` gli oggetti OSM senza tag da
    data center vicini ai siti noti (None se non sono stati letti)."""
    near = sorted(((distance_m(ref["lat"], ref["lon"], s["lat"], s["lon"]), s) for s in sites), key=lambda x: x[0])
    for d, s in near:
        if d > COVERAGE["match_far_m"]:
            break
        sim = name_similarity(ref, s)
        if d <= COVERAGE["match_near_m"] or sim >= COVERAGE["name_min_similarity"]:
            return {"group": "presente", "osm_id": s["id"], "distance_m": round(d), "name_similarity": round(sim, 2)}
    out = {"group": "assente", "osm_id": None, "distance_m": None, "name_similarity": None}
    if near and near[0][0] <= COVERAGE["match_far_m"]:
        d, s = near[0]
        out.update(to_check={"osm_id": s["id"], "distance_m": round(d), "name_similarity": round(name_similarity(ref, s), 2)})
    if generic is None:
        out["generic_checked"] = False
        return out
    g = sorted(((distance_m(ref["lat"], ref["lon"], o["lat"], o["lon"]), o) for o in generic), key=lambda x: x[0])
    if g and g[0][0] <= COVERAGE["generic_m"]:
        d, o = g[0]
        return {**out, "group": "generico", "osm_id": o["id"], "distance_m": round(d), "osm_tags": o["tags"]}
    return {**out, "generic_checked": True}


DC_NAME = re.compile(r"data\s*-?\s*cent(er|re)|datacent(er|re)|\bced\b", re.I)


def mislabeled(generic: list[dict] | None) -> list[dict]:
    """Oggetti OSM senza tag da data center ma con un nome che lo dice: candidati mal etichettati."""
    return [o for o in (generic or []) if DC_NAME.search(o["tags"].get("name", ""))]


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    count = {g: sum(1 for r in rows if r["group"] == g) for g in ("presente", "generico", "assente")}
    return {"known": n, **count, "share_mapped": round(count["presente"] / n, 3) if n else None,
            "generic_checked": all(r.get("generic_checked", True) for r in rows)}


# ---------- oggetti OSM generici vicini ai siti noti ----------

def generic_query(known: list[dict], radius_m: float) -> str:
    parts = "".join(f'nwr(around:{radius_m:.0f},{k["lat"]:.6f},{k["lon"]:.6f})[~"^(building|landuse)$"~"."];' for k in known)
    return f"[out:json][timeout:120];({parts});out tags center;"


def parse_generic(overpass_json: dict) -> list[dict]:
    """Oggetti con edificio o uso del suolo ma senza tag da data center: possibili data center mal etichettati."""
    out = []
    for e in overpass_json.get("elements", []):
        t = e.get("tags", {})
        if any(t.get(k) in ("data_center", "data_centre") for k in ("telecom", "building", "industrial")):
            continue
        c = e.get("center") or ({"lat": e["lat"], "lon": e["lon"]} if "lat" in e else None)
        if c:
            keep = {k: t[k] for k in ("building", "landuse", "name", "operator") if k in t}
            out.append({"id": f'{e["type"][0]}{e["id"]}', "lat": c["lat"], "lon": c["lon"], "tags": keep})
    return out


# ---------- proposte del modello per i nomi diversi ----------

MATCH_PROMPT = "stesso-sito-v1"
MATCH_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["same_site", "reason", "quote"],
    "properties": {
        "same_site": {"type": ["boolean", "null"]},
        "reason": {"type": "string", "maxLength": 300},
        "quote": {"type": ["string", "null"], "maxLength": 300},
    },
}
MATCH_INSTRUCTIONS = (
    "Il documento contiene due record: un data center da un elenco pubblico e un oggetto OpenStreetMap vicino. "
    "Di' se indicano lo stesso sito (same_site true/false), oppure null se i record non bastano. `quote` copia "
    "alla lettera la parte dei record su cui ti basi (per esempio il nome dell'operatore). Non usare conoscenze esterne."
)


def match_document(ref: dict, site: dict, distance: int) -> str:
    return (f"Elenco pubblico ({ref['source_name']}): nome «{ref['name']}», operatore «{ref['operator']}», "
            f"indirizzo «{ref['address']}».\nOpenStreetMap ({site['id']}): nome «{site.get('name', '')}», "
            f"operatore «{site.get('operator', '')}». Distanza: {distance} m.")


def propose_matches(known: list[dict], rows: list[dict], sites: list[dict], budget: ai.Budget, call_fn=ai.call) -> list[dict]:
    """Per i siti noti con un data center OSM vicino ma un nome diverso, chiede al modello una proposta."""
    by_id = {s["id"]: s for s in sites}
    out = []
    for ref, row in zip(known, rows, strict=True):
        tc = row.get("to_check")
        if not tc:
            continue
        doc = match_document(ref, by_id[tc["osm_id"]], tc["distance_m"])
        res = ai.ask("stesso sito", MATCH_PROMPT, MATCH_INSTRUCTIONS, doc, MATCH_SCHEMA, ref["source_url"],
                     ref["read_at"], budget, call_fn=call_fn)
        out.append({"ref_id": ref["ref_id"], "osm_id": tc["osm_id"], "status": res["status"],
                    "same_site": res["data"]["same_site"] if res["status"] == "ok" else None,
                    "reason": res["data"]["reason"] if res["status"] == "ok" else "; ".join(res.get("errors") or []),
                    "provenance": res.get("provenance")})
    return out


def assess(known: list[dict], features: list[dict], generic: list[dict] | None) -> list[dict]:
    sites = [{"id": f["properties"]["id"], "name": f["properties"].get("name", ""),
              "operator": f["properties"].get("operator", ""),
              "lon": f["geometry"]["coordinates"][0], "lat": f["geometry"]["coordinates"][1]} for f in features]
    rows = [{"ref_id": k["ref_id"], "name": k["name"], "operator": k["operator"], "lat": k["lat"], "lon": k["lon"],
             "source_name": k["source_name"], "source_url": k["source_url"], **classify(k, sites, generic)} for k in known]
    return rows


# ---------- Wikidata ----------

WIKIDATA_QUERY = """SELECT ?item ?itemLabel ?coord ?operatorLabel WHERE {
  ?item wdt:P31/wdt:P279* wd:Q671224 ; wdt:P17 wd:%s ; wdt:P625 ?coord .
  OPTIONAL { ?item wdt:P137 ?operator }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "%s,en". }
}"""
COUNTRY_QID = {"IT": "Q38"}
POINT_RE = re.compile(r"^Point\(([-0-9.]+) ([-0-9.]+)\)$")


def wikidata_rows(sparql_json: dict, country: str, read_at: str) -> list[dict]:
    rows = {}
    for b in sparql_json["results"]["bindings"]:
        m = POINT_RE.match(b.get("coord", {}).get("value", ""))      # voci senza coordinate: escluse
        if not m:
            continue
        qid = b["item"]["value"].rsplit("/", 1)[1]
        rows[qid] = {"ref_id": f"wikidata:{qid}", "country": country, "name": b["itemLabel"]["value"],
                     "operator": b.get("operatorLabel", {}).get("value", ""), "lat": round(float(m.group(2)), 6),
                     "lon": round(float(m.group(1)), 6), "address": "", "source_name": "Wikidata",
                     "source_url": f"https://www.wikidata.org/wiki/{qid}", "license": "CC0 1.0", "read_at": read_at}
    return sorted(rows.values(), key=lambda r: r["ref_id"])


def fetch_wikidata(country: str) -> dict:
    import requests
    q = WIKIDATA_QUERY % (COUNTRY_QID[country], country.lower())
    r = requests.get("https://query.wikidata.org/sparql", params={"query": q}, timeout=60,
                     headers={"Accept": "application/sparql-results+json", "User-Agent": "dc-monitor (open source research project)"})
    r.raise_for_status()
    return r.json()


def refresh_wikidata(country: str, path: Path = KNOWN_FILE) -> int:
    """Sostituisce le righe Wikidata del paese nell'elenco, lasciando le altre fonti come sono."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    comments = [ln for ln in text.splitlines() if ln.lstrip().startswith("#")]
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    keep = [r for r in csv.DictReader(io.StringIO("\n".join(lines)))
            if not (r["source_name"] == "Wikidata" and r["country"].upper() == country)] if lines else []
    new = wikidata_rows(fetch_wikidata(country), country, datetime.now(UTC).date().isoformat())
    with path.open("w", encoding="utf-8", newline="") as f:
        f.write("\n".join(comments) + ("\n" if comments else ""))
        w = csv.DictWriter(f, fieldnames=KNOWN_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(keep + new)
    return len(new)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Elenco di riferimento dei data center noti.")
    ap.add_argument("--refresh-wikidata", metavar="PAESE", required=True)
    args = ap.parse_args()
    print(f"{refresh_wikidata(args.refresh_wikidata.upper())} voci Wikidata scritte in {KNOWN_FILE}")
    sys.exit(0)
