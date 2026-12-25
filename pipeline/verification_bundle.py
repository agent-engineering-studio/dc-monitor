"""Pacchetto dei risultati della verifica Copernicus (issue #56).

Chi ha le credenziali Copernicus esegue la verifica e pubblica, per ogni paese, un pacchetto con le serie
mensili lette dal servizio. Chi installa l'applicazione senza credenziali lo scarica e lo carica nel proprio
registro: la classificazione (coerente, smentito, ...) si rifà in locale con le regole di verify.Rules, quindi
il pacchetto porta osservazioni, non verdetti.

    python -m pipeline.verification_bundle export --country IT --out data/      # da chi verifica
    python -m pipeline.verification_bundle import data/verification_IT.json     # da chi non ha credenziali
    python -m pipeline.verification_bundle compare a.json b.json                # due letture dello stesso mese

Integrità: il pacchetto contiene l'impronta SHA-256 del proprio contenuto e viene rifiutato se non coincide.
L'impronta rileva un file danneggiato o troncato, non una falsificazione: chi altera il file può ricalcolarla.
Per l'autenticità serve una firma, non ancora prevista (vedi docs/riferimenti/verifica.md).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from datetime import UTC, datetime
from pathlib import Path

import requests

from . import paths, store, verify
from .config import SOURCES, VERIFY_UPDATE

FORMAT, VERSION = "dc-monitor-verification", 1
ISO2 = re.compile(r"^[A-Z]{2}$")
OSM_ID = re.compile(r"^[nwrx]\d{1,15}$")       # x: oggetto di un estratto senza identificativi OSM
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA = re.compile(r"^[0-9a-f]{64}$")
MAX_SITES = 200_000

# Campi ammessi per ciascun sensore, con l'intervallo plausibile. Un valore fuori intervallo rifiuta il pacchetto:
# non si corregge e non si scarta in silenzio.
FIELDS = {
    "ndvi": {"ndvi": (-1.0, 1.0), "valid_fraction": (0.0, 1.0)},
    "no2": {"no2_mol_m2": (-0.01, 0.01), "background_mol_m2": (-0.01, 0.01), "days": (0, 31)},
}


REQUIRED_NUMBERS = ("ndvi", "days", "valid_fraction")


class BundleError(ValueError):
    """Pacchetto non valido: formato, impronta o contenuto."""


def _digest(body: dict) -> str:
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build(country: str, osm_ids: list[str], cache, period: dict, created_at: str | None = None) -> dict:
    """Pacchetto dalle serie del registro per i siti indicati. Funzione pura rispetto al registro."""
    series = []
    for osm_id in sorted(osm_ids):
        for sensor in verify.SENSORS:
            asked, points = cache.get_months(osm_id, sensor)
            if asked:
                series.append({"osm_id": osm_id, "sensor": sensor, "asked": dict(sorted(asked.items())),
                               "points": [points[m] for m in sorted(points)]})
    body = {
        "format": FORMAT, "version": VERSION, "country": country,
        "created_at": created_at or datetime.now(UTC).isoformat(timespec="seconds"),
        "period": period,
        "source": SOURCES["copernicus"]["name_en"], "license_url": SOURCES["copernicus"]["license_url"],
        "attribution": SOURCES["copernicus"]["attribution_en"],
        "note": "Observations only. Classification is redone locally with the rules of the code that reads the package. "
                "Satellite data can refute an estimate or flag it as incomplete; they do not measure emissions.",
        "series": series,
    }
    return {**body, "sha256": _digest(body)}


def _number(v, lo: float, hi: float, where: str) -> None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise BundleError(f"{where}: valore non ammesso")


def validate(bundle: object, country: str | None = None) -> dict:
    """Controlla formato, impronta e ogni valore. Restituisce il pacchetto o solleva BundleError."""
    if not isinstance(bundle, dict):
        raise BundleError("il pacchetto non è un oggetto JSON")
    if bundle.get("format") != FORMAT or bundle.get("version") != VERSION:
        raise BundleError("formato o versione non riconosciuti")
    sha = bundle.get("sha256")
    if not isinstance(sha, str) or not SHA.match(sha):
        raise BundleError("impronta assente o malformata")
    body = {k: v for k, v in bundle.items() if k != "sha256"}
    if _digest(body) != sha:
        raise BundleError("l'impronta non coincide con il contenuto: file danneggiato o alterato")
    c = bundle.get("country")
    if not isinstance(c, str) or not ISO2.match(c) or (country and c != country):
        raise BundleError(f"paese del pacchetto non valido o diverso da {country}")
    p = bundle.get("period")
    if not isinstance(p, dict) or not all(isinstance(p.get(k), str) and DAY.match(p[k]) for k in ("from", "to")):
        raise BundleError("periodo non valido")
    series = bundle.get("series")
    if not isinstance(series, list) or len(series) > MAX_SITES * 2:
        raise BundleError("elenco delle serie non valido")
    seen = set()
    for i, s in enumerate(series):
        where = f"serie {i}"
        if not isinstance(s, dict) or not isinstance(s.get("osm_id"), str) or not OSM_ID.match(s["osm_id"]):
            raise BundleError(f"{where}: identificativo OSM non valido")
        if s.get("sensor") not in FIELDS or (s["osm_id"], s["sensor"]) in seen:
            raise BundleError(f"{where}: sensore non valido o ripetuto")
        seen.add((s["osm_id"], s["sensor"]))
        asked, points = s.get("asked"), s.get("points")
        if not isinstance(asked, dict) or not all(isinstance(m, str) and MONTH.match(m) and isinstance(d, str) and DAY.match(d)
                                                  for m, d in asked.items()):
            raise BundleError(f"{where}: mesi chiesti non validi")
        if not isinstance(points, list):
            raise BundleError(f"{where}: punti non validi")
        allowed = FIELDS[s["sensor"]]
        for pt in points:
            if not isinstance(pt, dict) or not isinstance(pt.get("month"), str) or pt["month"] not in asked:
                raise BundleError(f"{where}: punto con mese assente fra i mesi chiesti")
            extra = set(pt) - set(allowed) - {"month", "read_at"}
            if extra:
                raise BundleError(f"{where}: campi non ammessi {sorted(extra)}")
            for k, (lo, hi) in allowed.items():
                # solo l'NO2 può mancare (il sito o lo sfondo senza dati); gli altri servono alle regole come numeri
                if k in pt and (pt[k] is not None or k in REQUIRED_NUMBERS):
                    _number(pt[k], lo, hi, f"{where} {pt['month']} {k}")
            if "read_at" in pt and not (isinstance(pt["read_at"], str) and DAY.match(pt["read_at"])):
                raise BundleError(f"{where}: data di lettura non valida")
    return bundle


def load_into(bundle: dict, cache) -> int:
    """Carica nel registro le serie di un pacchetto già validato. Restituisce quante serie."""
    for s in bundle["series"]:
        # i mesi si registrano con la data di lettura originale, raggruppati per data
        by_day = {}
        for m, d in s["asked"].items():
            by_day.setdefault(d, []).append(m)
        for d, months in sorted(by_day.items()):
            cache.put_months(s["osm_id"], s["sensor"], months, [p for p in s["points"] if p["month"] in set(months)], d)
    return len(bundle["series"])


def info(bundle: dict, url: str | None = None) -> dict:
    """Provenienza del pacchetto per il riepilogo e per la pagina."""
    months = [p["month"] for s in bundle["series"] for p in s["points"]]
    return {"created_at": bundle["created_at"], "sha256": bundle["sha256"], "url": url, "period": bundle["period"],
            "series": len(bundle["series"]), "last_month": max(months) if months else None}


def fetch(url: str, max_bytes: int = VERIFY_UPDATE["bundle_max_bytes"], get=requests.get) -> dict:
    """Scarica un pacchetto. Solo HTTPS; oltre `max_bytes` si interrompe senza leggerlo per intero."""
    if not url.startswith("https://"):
        raise BundleError("il pacchetto si scarica solo da un indirizzo https://")
    with get(url, timeout=60, stream=True) as r:
        r.raise_for_status()
        chunks, size = [], 0
        for chunk in r.iter_content(65536):
            size += len(chunk)
            if size > max_bytes:
                raise BundleError(f"pacchetto oltre {max_bytes} byte")
            chunks.append(chunk)
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise BundleError("il pacchetto non è JSON valido") from e


def url_for(template: str, country: str) -> str:
    """Indirizzo del pacchetto di un paese da un modello con {country}, es. https://host/api/verification/{country}."""
    return template.replace("{country}", country)


def compare(a: dict, b: dict, rel_tol: float = 0.05) -> dict:
    """Confronto di due letture: mesi in comune, valori che differiscono oltre `rel_tol`, mesi presenti in una sola.

    Due letture indipendenti dello stesso mese dovrebbero coincidere; una differenza indica un servizio che ha
    rielaborato i dati (per esempio da NRTI a OFFL) o un pacchetto da non usare.
    """
    def index(bundle):
        out = {}
        for s in bundle["series"]:
            key = "ndvi" if s["sensor"] == "ndvi" else "no2_mol_m2"
            for p in s["points"]:
                out[(s["osm_id"], s["sensor"], p["month"])] = p.get(key)
        return out

    ia, ib = index(a), index(b)
    common = sorted(set(ia) & set(ib))
    differing = []
    for k in common:
        x, y = ia[k], ib[k]
        if x is None or y is None:
            continue
        scale = max(abs(x), abs(y), 1e-12)
        if abs(x - y) / scale > rel_tol:
            differing.append({"osm_id": k[0], "sensor": k[1], "month": k[2], "a": x, "b": y})
    return {"common_months": len(common), "differing": differing, "only_a": len(set(ia) - set(ib)),
            "only_b": len(set(ib) - set(ia)), "rel_tol": rel_tol}


def _open_cache(out_dir: Path | None):
    """Registro delle osservazioni: la base di dati se c'è, altrimenti i file nella cartella dei dati."""
    dsn = store.dsn_from_env()
    return store.Store(dsn) if dsn else verify.FileCache((out_dir or paths.data_dir()) / "cache" / "cdse")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pacchetto dei risultati della verifica Copernicus (issue #56).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="scrive verification_XX.json dalle serie del registro")
    e.add_argument("--country", required=True)
    e.add_argument("--out", type=Path)
    i = sub.add_parser("import", help="valida un pacchetto e lo carica nel registro")
    i.add_argument("source", help="file locale oppure indirizzo https://")
    i.add_argument("--country")
    i.add_argument("--out", type=Path)
    c = sub.add_parser("compare", help="confronta due pacchetti dello stesso paese")
    c.add_argument("a", type=Path)
    c.add_argument("b", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "export":
        if not ISO2.match(a.country):
            raise SystemExit("codice paese non valido")
        out = a.out or paths.data_dir()
        summary = json.loads((out / f"summary_{a.country}.json").read_text(encoding="utf-8"))
        v = summary.get("verification") or {}
        if not v.get("performed"):
            raise SystemExit("per questo paese la verifica non è stata eseguita: niente da esportare")
        sites = json.loads((out / f"sites_{a.country}.geojson").read_text(encoding="utf-8"))
        ids = [f["properties"]["id"] for f in sites["features"]]
        cache = _open_cache(out)
        bundle = build(a.country, ids, cache, {"from": v["from"], "to": v["to"]})
        path = out / f"verification_{a.country}.json"
        path.write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
        print(f"{path}: {len(bundle['series'])} serie, sha256 {bundle['sha256']}")
    elif a.cmd == "import":
        raw = fetch(a.source) if a.source.startswith("https://") else json.loads(Path(a.source).read_text(encoding="utf-8"))
        bundle = validate(raw, a.country)
        n = load_into(bundle, _open_cache(a.out))
        print(f"caricate {n} serie del {bundle['country']}, creato il {bundle['created_at']}")
    else:
        res = compare(validate(json.loads(a.a.read_text(encoding="utf-8"))), validate(json.loads(a.b.read_text(encoding="utf-8"))))
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
