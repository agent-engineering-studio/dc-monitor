"""Istantanea pubblica: l'unico passaggio fra chi calcola i dati e GitHub Pages (issue #85).

    python -m pipeline.publish --country IT --from data --to pages/data
    python -m pipeline.publish --country IT --from data --to pages/data --accept-changes   # dopo averli letti
    python -m pipeline.publish --country IT --check pages/data                              # solo controllo

Escono solo i file di un elenco chiuso: ciò che non è previsto resta fuori, compresi i dati personali ENTSO-E e il
pacchetto della verifica Copernicus. Il report esce con i dati a cui si riferisce: lo approva la persona che unisce la
pull request (issue #203). Prima di scrivere si controllano forbici, etichette, coerenza fra i file e differenze
rispetto all'istantanea già pubblicata. Se un controllo non passa non si scrive nulla. Un manifesto riporta data dei
dati, versione del codice e impronta di ogni file.

Lo storico pubblico (history_XX.json) ha una voce per ogni istantanea pubblicata, non per ogni esecuzione locale:
le prove fatte sul proprio computer non finiscono sul sito.

Nessuna chiamata di rete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import opendata, paths
from . import report as report_mod
from .config import PUBLISH, VIEWS

ROOT = Path(__file__).resolve().parent.parent
COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
PNG = b"\x89PNG\r\n\x1a\n"
RANGES = ("it_mw", "mwh_y", "tco2_y")
# Se uno di questi segreti è nell'ambiente, il suo valore non deve comparire in nessun file.
SECRET_ENV = ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET", "ENTSOE_API_TOKEN", "DC_MONITOR_DB_PASSWORD",
              "DC_MONITOR_DATABASE_URL")


# ---------- che cosa può uscire ----------

def required_files(country: str) -> list[str]:
    return [f"sites_{country}.geojson", f"summary_{country}.json", f"analysis_{country}.json"]


def optional_files(country: str) -> list[str]:
    return [f"observations_{country}.json", f"candidates_{country}.json", f"osm_tasks_{country}.geojson"]


def report_files(country: str) -> list[str]:
    return [f"report_{country}.json", f"report_{country}.en.json"]


def view_files(country: str, features: list[dict]) -> list[str]:
    """Immagini prima e dopo citate dai siti (issue #185): solo le coppie complete, le altre la pagina non le mostra.
    Sta qui e non in views.py perché la preparazione gira anche con il Python di sistema, senza `requests`."""
    pairs = [(f["properties"]["id"], f["properties"].get("views") or {}) for f in features]
    return [f"views/{country}_{i}_{v[side]['day']}.png" for i, v in pairs if v.get("before") and v.get("after")
            for side in ("before", "after")]


def history_file(country: str) -> str:
    return f"history_{country}.json"


def manifest_file(country: str) -> str:
    return f"manifest_{country}.json"


def owned(name: str, country: str) -> bool:
    """Il file (percorso relativo) appartiene all'istantanea del paese: solo questi si scrivono o si tolgono."""
    fixed = {*required_files(country), *optional_files(country), *report_files(country), history_file(country),
             manifest_file(country), f"no2_{country}.json"}
    image = rf"(no2/{country}_\d{{4}}-\d{{2}}|views/{country}_[nwrx]\d{{1,15}}_\d{{4}}-\d{{2}}-\d{{2}})\.png"
    if name in fixed or re.fullmatch(image, name):
        return True
    m = re.fullmatch(rf"opendata/{country}/([A-Z]{{2}}-[A-Z0-9]{{1,3}})/([^/]+)", name)       # registro open data (issue #113)
    return m is not None and m[2] in opendata.FILES


# ---------- controlli (funzioni pure) ----------

def _range_error(r, where: str) -> str | None:
    if not isinstance(r, dict) or any(not isinstance(r.get(k), (int, float)) for k in ("low", "central", "high")):
        return f"{where}: manca la forbice"
    if not 0 <= r["low"] <= r["central"] <= r["high"]:
        return f"{where}: forbice non ordinata"
    return None


def content_errors(country: str, sites: dict, summary: dict, analysis: dict) -> list[str]:
    """Ogni numero pubblicato porta la forbice e l'etichetta di affidabilità, e i file parlano della stessa esecuzione."""
    errs = [f"{name}: paese {d.get('country')!r}, atteso {country}" for name, d in (("riepilogo", summary), ("analisi", analysis))
            if d.get("country") != country]
    if analysis.get("generated_at") != summary.get("generated_at"):
        errs.append("riepilogo e analisi vengono da esecuzioni diverse")
    if sites.get("generated_at") != summary.get("generated_at"):     # stesso numero di siti non basta a dire «stessi dati»
        errs.append("siti e riepilogo vengono da esecuzioni diverse, o i siti non hanno la data: rieseguire la pipeline")
    if summary.get("sites") != len(sites["features"]):
        errs.append(f"il riepilogo conta {summary.get('sites')} siti, il file ne contiene {len(sites['features'])}")
    if not summary.get("sources"):
        errs.append("riepilogo senza fonti")
    errs += [e for k in ("total_it_mw", "total_twh_y", "total_mtco2_y") if (e := _range_error(summary.get(k), k))]
    for f in sites["features"]:
        p = f["properties"]
        errs += [e for k in RANGES if (e := _range_error(p.get(k), f"sito {p['id']}, {k}"))]
        without = p.get("estimate_without_declared")
        if without is not None:
            where = f"sito {p['id']}, stima senza il dato dichiarato"
            errs += [e for k in without.keys() - {"confidence"} if (e := _range_error(without[k], f"{where}, {k}"))]
            if not without.get("confidence"):
                errs.append(f"{where}: manca l'affidabilità")
        if not p.get("confidence"):
            errs.append(f"sito {p['id']}: manca l'affidabilità")
    return errs


def change_errors(old: dict | None, new: dict, cfg: dict = PUBLISH) -> list[str]:
    """Differenze rispetto all'istantanea pubblicata che una persona deve leggere prima di farle uscire."""
    if old is None:
        return []
    out = []
    for label, a, b, limit in (("siti", old["sites"], new["sites"], cfg["max_sites_change"]),
                               ("totale MtCO2/anno", old["total_mtco2_y"]["central"], new["total_mtco2_y"]["central"],
                                cfg["max_total_change"])):
        change = abs(b - a) / a if a else (1.0 if b else 0.0)
        if change > limit:
            out.append(f"{label}: da {a} a {b} ({change:.0%}, soglia {limit:.0%})")
    was, now = ((s.get("verification") or {}).get("performed") for s in (old, new))
    if was and not now:
        out.append("l'istantanea pubblicata ha la verifica satellitare, quella nuova no")
    if (old.get("no2_layer") or {}).get("performed") and not (new.get("no2_layer") or {}).get("performed"):
        out.append("l'istantanea pubblicata ha il livello NO2, quella nuova no")
    return out


def osm_age_error(old: dict, new: dict) -> str | None:
    """Un'esecuzione recente può aver letto una copia di OSM più vecchia di quella già pubblicata: non è un aggiornamento."""
    a, b = old.get("osm_timestamp"), new.get("osm_timestamp")
    if not (a and b):
        return None
    if len(a) == 10 or len(b) == 10:             # un estratto porta solo il giorno: si confrontano i giorni
        older = b[:10] < a[:10]
    else:
        old_at, new_at = (d if d.tzinfo else d.replace(tzinfo=UTC) for d in map(datetime.fromisoformat, (a, b)))
        older = new_at < old_at
    return f"i dati OpenStreetMap sono del {b}, più vecchi di quelli pubblicati ({a})" if older else None


def secret_errors(files: dict[str, bytes], env: dict) -> list[str]:
    """Nome del segreto e del file, mai il valore."""
    values = {k: env[k].strip().encode() for k in SECRET_ENV if len(env.get(k, "").strip()) >= 8}
    return [f"{name}: contiene il valore di {k}" for name, body in files.items() for k, v in values.items() if v in body]


# ---------- storico e manifesto (funzioni pure) ----------

def add_to_history(history: dict | None, summary: dict, sites: dict) -> dict:
    """Aggiunge l'istantanea allo storico. Stessa data dei dati: la voce si sostituisce, non si ripete.

    Le voci hanno la forma delle risposte dell'archivio (store.country_history e store.site_history), senza il
    numero di esecuzione, che vale solo nella base di dati locale.
    """
    at = summary["generated_at"]
    history = history or {"runs": [], "sites": {}}

    def put(rows: list[dict], row: dict) -> list[dict]:
        kept = [r for r in rows if datetime.fromisoformat(r["generated_at"]) != datetime.fromisoformat(at)]
        return sorted([*kept, row], key=lambda r: datetime.fromisoformat(r["generated_at"]))

    runs = put(history["runs"], {
        "generated_at": at, "sites": summary["sites"], "total_mtco2_y": summary["total_mtco2_y"],
        "total_it_mw": summary["total_it_mw"], "by_status": (summary.get("verification") or {}).get("by_status")})
    per_site = dict(history["sites"])
    for f in sites["features"]:
        p = f["properties"]
        per_site[p["id"]] = put(per_site.get(p["id"], []), {
            "generated_at": at, "it_mw": p["it_mw"]["central"], "tco2_y": p["tco2_y"], "confidence": p["confidence"],
            "status": (p.get("verification") or {}).get("status")})
    return {"country": summary["country"], "runs": runs, "sites": dict(sorted(per_site.items()))}


def build_manifest(country: str, generated_at: str, code_version: str | None, files: dict[str, bytes]) -> dict:
    return {"country": country, "generated_at": generated_at, "code_version": code_version,
            "files": {n: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in sorted(files.items())}}


# ---------- lettura e scrittura ----------

def _json(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _dump(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def code_version(env: dict | None = None) -> str | None:
    """Versione del codice: DC_MONITOR_VERSION (nei contenitori non c'è git) oppure il commit corrente."""
    v = (os.environ if env is None else env).get("DC_MONITOR_VERSION", "").strip()
    if v:
        return v
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],  # noqa: S603, S607 (comando fisso)
                           capture_output=True, text=True, timeout=10, check=True)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def collect(country: str, src: Path, with_report: bool = True) -> tuple[dict[str, bytes], list[str]]:
    """File ammessi presenti nella cartella dei dati, e note su ciò che resta fuori."""
    missing = [n for n in required_files(country) if not (src / n).is_file()]
    if missing:
        raise SystemExit(f"mancano in {src}: {', '.join(missing)}")
    files = {n: (src / n).read_bytes() for n in [*required_files(country), *optional_files(country)] if (src / n).is_file()}
    notes = []
    for name in view_files(country, _json(src / f"sites_{country}.geojson")["features"]):
        if not owned(name, country):
            raise SystemExit(f"nome non valido per un'immagine: {name!r}")
        if not (src / name).is_file():
            raise SystemExit(f"un sito cita {name}, che manca")
        files[name] = (src / name).read_bytes()
    index = _json(src / f"no2_{country}.json")
    if index:
        for m in index["months"]:
            if not MONTH_RE.match(m["month"]):
                raise SystemExit(f"mese non valido nell'indice NO2: {m['month']!r}")
            name = f"no2/{country}_{m['month']}.png"
            if not (src / name).is_file():
                raise SystemExit(f"l'indice NO2 cita {name}, che manca")
            files[name] = (src / name).read_bytes()
        files[f"no2_{country}.json"] = (src / f"no2_{country}.json").read_bytes()
    reports = {n: _json(src / n) for n in report_files(country) if (src / n).is_file()}
    generated_at = _json(src / f"summary_{country}.json")["generated_at"]
    # lo approva la persona che unisce la pull request di questi dati (issue #203)
    if not with_report:
        notes.append("report escluso su richiesta")
    elif all(r and report_mod.ready(r, country, lang, generated_at) for lang in report_mod.LANGS
             for r in [reports.get(report_mod.file_name(country, lang))]):
        files |= {n: json.dumps(report_mod.published(r), ensure_ascii=False, indent=2).encode("utf-8") for n, r in reports.items()}
    else:
        notes.append("report escluso: manca in una lingua, è stato modificato a mano o si riferisce ad altri dati")
    # il registro si compone qui, dagli stessi dati: nella cartella di origine non c'è e non si legge da lì
    files |= opendata.register(country, _json(src / f"sites_{country}.geojson"), _json(src / f"summary_{country}.json"))
    return files, notes


def check_files(country: str, files: dict[str, bytes], env: dict) -> list[str]:
    def load(name):
        return json.loads(files[name])
    errs = [f"{n}: non è fra i file ammessi" for n in files if not owned(n, country)]
    errs += [f"{n}: non è un'immagine PNG" for n, b in files.items() if n.endswith(".png") and not b.startswith(PNG)]
    errs += [f"{n}: {len(b)} byte, oltre il massimo di {VIEWS['max_bytes']}" for n, b in files.items()
             if n.startswith("views/") and len(b) > VIEWS["max_bytes"]]
    errs += content_errors(country, load(f"sites_{country}.geojson"), load(f"summary_{country}.json"),
                           load(f"analysis_{country}.json"))
    return errs + secret_errors(files, env)


def publish(country: str, src: Path, dest: Path, accept_changes: bool = False, env: dict | None = None,
            with_report: bool = True) -> dict:
    """Prepara l'istantanea. Solleva SystemExit, senza scrivere nulla, se un controllo non passa."""
    with paths.exclusive(dest):
        return _publish(country, src, dest, accept_changes, env, with_report)


def _publish(country, src, dest, accept_changes, env, with_report) -> dict:
    env = dict(os.environ) if env is None else env
    if not COUNTRY_RE.match(country):
        raise SystemExit("--country richiede un codice ISO a due lettere, es. IT")
    if src.resolve() == dest.resolve():
        raise SystemExit("la cartella dei dati e quella dell'istantanea devono essere diverse")
    files, notes = collect(country, src, with_report)
    errs = check_files(country, files, env)
    summary = json.loads(files[f"summary_{country}.json"])
    old = _json(dest / f"summary_{country}.json")
    if old and datetime.fromisoformat(old["generated_at"]) > datetime.fromisoformat(summary["generated_at"]):
        errs.append(f"i dati ({summary['generated_at']}) sono più vecchi di quelli pubblicati ({old['generated_at']})")
    if old and (e := osm_age_error(old, summary)):
        errs.append(e)
    if errs:
        raise SystemExit("Istantanea non scritta:\n- " + "\n- ".join(errs[:20]))
    changes = change_errors(old, summary)
    if changes and not accept_changes:
        raise SystemExit("Istantanea non scritta, differenze da leggere (poi --accept-changes):\n- " + "\n- ".join(changes))

    history = add_to_history(_json(dest / history_file(country)), summary, json.loads(files[f"sites_{country}.geojson"]))
    files[history_file(country)] = _dump(history)
    # stessi file, stesso manifesto: una seconda preparazione non produce differenze nel repository
    old_manifest = _json(dest / manifest_file(country))
    version = code_version(env)
    manifest = build_manifest(country, summary["generated_at"], version, files)
    if old_manifest and old_manifest["files"] == manifest["files"]:
        manifest = old_manifest
    files[manifest_file(country)] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    write(country, files, dest)
    return {"files": sorted(files), "notes": notes, "changes": changes, "manifest": manifest}


def write(country: str, files: dict[str, bytes], dest: Path) -> None:
    """Scrive accanto e poi rinomina, il manifesto per ultimo; toglie i file del paese che non servono più."""
    dest.mkdir(parents=True, exist_ok=True)
    tmp = dest / f".publish_{country}"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        for name, body in files.items():
            (tmp / name).parent.mkdir(parents=True, exist_ok=True)
            (tmp / name).write_bytes(body)
        for name in sorted(files, key=lambda n: n == manifest_file(country)):
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            os.replace(tmp / name, dest / name)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for p in [*dest.glob("*"), *dest.glob("no2/*"), *dest.glob("views/*"), *dest.glob("opendata/*/*/*")]:
        name = p.relative_to(dest).as_posix()
        if p.is_file() and owned(name, country) and name not in files:
            p.unlink()


def check_snapshot(country: str, dest: Path, env: dict | None = None) -> list[str]:
    """Controlla un'istantanea già scritta: manifesto, impronte, file estranei e contenuto."""
    manifest = _json(dest / manifest_file(country))
    if manifest is None:
        return [f"manca {manifest_file(country)}"]
    errs, files = [], {}
    for name, meta in manifest["files"].items():
        if not owned(name, country):
            errs.append(f"{name}: non è fra i file ammessi")
        elif not (dest / name).is_file():
            errs.append(f"{name}: manca")
        else:
            files[name] = (dest / name).read_bytes()
            if hashlib.sha256(files[name]).hexdigest() != meta["sha256"]:
                errs.append(f"{name}: impronta diversa dal manifesto")
    known = {*manifest["files"], manifest_file(country)}
    for p in sorted(dest.rglob("*")):
        name = p.relative_to(dest).as_posix()
        # i file di un altro paese hanno il loro manifesto
        other = re.search(r"[_/]([A-Z]{2})[_./]", name)
        if p.is_file() and name not in known and not (other and other[1] != country and owned(name, other[1])):
            errs.append(f"{name}: fuori dal manifesto")
    absent = [n for n in required_files(country) if n not in files]
    return errs + ([f"manca {n}" for n in absent] if absent else check_files(country, files, dict(os.environ) if env is None else env))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Prepara o controlla l'istantanea pubblica di un paese.")
    ap.add_argument("--country", required=True)
    ap.add_argument("--from", dest="src", type=Path, help="cartella dei dati calcolati")
    ap.add_argument("--to", dest="dest", type=Path, default=ROOT / "pages" / "data", help="cartella dell'istantanea")
    ap.add_argument("--accept-changes", action="store_true", help="fa uscire differenze oltre soglia, già lette da una persona")
    ap.add_argument("--no-report", action="store_true", help="prepara i dati senza il report")
    ap.add_argument("--check", type=Path, metavar="CARTELLA", help="controlla un'istantanea senza scrivere")
    a = ap.parse_args(argv)
    country = a.country.upper()
    if not COUNTRY_RE.match(country):
        raise SystemExit("--country richiede un codice ISO a due lettere, es. IT")
    if a.check:
        errs = check_snapshot(country, a.check)
        print("Istantanea in ordine." if not errs else "Istantanea da correggere:\n- " + "\n- ".join(errs[:20]))
        return 1 if errs else 0
    res = publish(country, a.src or paths.data_dir(), a.dest, a.accept_changes, with_report=not a.no_report)
    for line in [*res["notes"], *(f"differenza accettata: {c}" for c in res["changes"])]:
        print(line)
    print(f"{len(res['files'])} file in {a.dest}, dati del {res['manifest']['generated_at']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
