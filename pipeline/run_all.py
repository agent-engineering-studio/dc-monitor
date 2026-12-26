"""Esecuzione in serie su più paesi e riepilogo mondiale (issue #9).

    python -m pipeline.run_all --countries IT,FR,DE,ES,NL
    python -m pipeline.run_all --countries IT,FR,DE --osm-dir estratti/    # legge estratti/dc_XX.geojson (osmium)
    python -m pipeline.run_all --countries IT,FR --restart                  # ricomincia da capo

Su scala mondiale Overpass pubblico non è utilizzabile (issue #2): la strada è un estratto per paese filtrato
con osmium. Con Overpass dal vivo fra un paese e l'altro c'è una pausa (RUN_ALL in config.py).

- Riprende da dove si era fermato: lo stato sta in data/run_all_state.json e i paesi già fatti si saltano.
- Un paese che fallisce è riportato nel riepilogo e non ferma gli altri.
- Paesi con più zone di rete o senza intensità carbonica si saltano con un messaggio: nessun valore inventato.
- Alla fine scrive data/summary_WORLD.json e data/sites_WORLD.geojson (siti di tutti i paesi, campi ridotti).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from . import national, paths, run
from .config import RUN_ALL, WORLD_REFERENCE

ISO2 = re.compile(r"^[A-Z]{2}$")
STATE_FILE = "run_all_state.json"


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ---------- riepilogo mondiale (funzioni pure) ----------

def world_summary(summaries: dict[str, dict], state: dict, reference: dict = WORLD_REFERENCE) -> dict:
    """Somma dei paesi elaborati, con la quota del consumo mondiale di riferimento che coprono.

    La forbice del totale è la somma delle forbici dei paesi: le ipotesi di carico e PUE sono le stesse
    ovunque, quindi i valori bassi (e alti) dei paesi vanno insieme.
    """
    def tot(key):
        return {k: round(sum(s[key][k] for s in summaries.values()), 2) for k in ("low", "central", "high")}
    twh = tot("total_twh_y")
    countries = sorted(summaries.values(), key=lambda s: -s["total_mtco2_y"]["central"])
    by_status = {st: sorted(c for c, v in state.get("countries", {}).items() if v["status"] == st)
                 for st in ("done", "failed", "skipped")}
    return {
        "generated_at": now(),
        "countries_done": len(summaries),
        "countries_calibrated": sum(1 for s in summaries.values() if s.get("national_it_mw_reference")),
        "countries_uncalibrated": sum(1 for s in summaries.values() if not s.get("national_it_mw_reference")),
        "sites": sum(s["sites"] for s in summaries.values()),
        "total_mtco2_y": tot("total_mtco2_y"),
        "total_twh_y": twh,
        "total_it_mw": tot("total_it_mw"),
        "reference": dict(reference),
        # quota del consumo mondiale di riferimento coperta dai paesi elaborati, con la forbice dei paesi
        "reference_share": {k: round(twh[k] / reference["twh"], 4) for k in ("low", "central", "high")},
        "reference_note": (f"Il riferimento è una stima IEA del {reference['year']}; i dati dei paesi si riferiscono "
                           "all'anno della loro intensità carbonica e del loro totale nazionale."),
        "ranking": [{"country": s["country"], "sites": s["sites"], "total_mtco2_y": s["total_mtco2_y"],
                     "total_twh_y": s["total_twh_y"], "calibrated": bool(s.get("national_it_mw_reference"))}
                    for s in countries],
        "failed": [{"country": c, "message": state["countries"][c].get("message", "")} for c in by_status["failed"]],
        "skipped": [{"country": c, "message": state["countries"][c].get("message", "")} for c in by_status["skipped"]],
        "missing_note": "I paesi non elencati non sono stati elaborati: il totale non è mondiale.",
    }


SLIM = ("id", "name", "operator", "kind", "confidence", "it_mw", "tco2_y")


def world_sites(collections: dict[str, dict]) -> dict:
    """Tutti i siti dei paesi elaborati, con i soli campi che servono alla vista mondiale."""
    feats = []
    for country, fc in sorted(collections.items()):
        for f in fc["features"]:
            p = f["properties"]
            props = {k: p.get(k) for k in SLIM}
            props["country"] = country
            if p.get("service"):        # la mappa mondiale non gli dà un colore di affidabilità (issue #140)
                props["service"] = True
            props["status"] = (p.get("verification") or {}).get("status", "non verificabile")
            feats.append({"type": "Feature", "geometry": f["geometry"], "properties": props})
    return {"type": "FeatureCollection", "features": feats}


# ---------- esecuzione ----------

def skip_reason(country: str) -> str:
    if country in RUN_ALL["multi_zone"]:
        return ("più zone di rete con intensità diverse: una media nazionale sarebbe un valore inventato "
                "(vedi issue #14)")
    return ""


def load_state(path: Path, restart: bool, tolerant: bool = False, log=print) -> dict:
    """Stato salvato. Con `tolerant` un file illeggibile non blocca: si riparte da uno stato vuoto, con un avviso."""
    if path.is_file() and not restart:
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(state, dict) or not isinstance(state.get("countries"), dict):
                raise ValueError("formato inatteso")
            return state
        except (OSError, ValueError) as e:
            if not tolerant:
                raise
            log(f"ATTENZIONE: {path.name} illeggibile ({type(e).__name__}): riparto da uno stato vuoto, "
                "il riepilogo mondiale avrà solo i paesi rielaborati da ora.")
    return {"started_at": now(), "countries": {}}


def save_state(path: Path, state: dict) -> None:
    """Scrittura atomica: un'interruzione lascia il file di prima, non uno a metà."""
    new = path.with_name(path.name + ".nuovo")
    new.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(new, path)


def run_all(countries: list[str], out_dir: Path, osm_dir: Path | None = None, restart: bool = False,
            runner=run.run, sleep=time.sleep, pause_s: float | None = None, log=print, verify: dict | None = None,
            no2_layer: bool = False, redo: bool = False) -> dict:
    """Esegue i paesi in serie. `verify`, se presente, attiva la verifica satellitare: {"from": ..., "to": ...}.
    `no2_layer` scrive anche le immagini mensili del livello NO2 (issue #7).
    `redo` rifà i paesi richiesti e conserva nel riepilogo mondiale gli altri già nello stato (issue #89)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / STATE_FILE
    state = load_state(state_path, restart, tolerant=redo, log=log)
    if redo:
        for c in countries:
            state["countries"].pop(c, None)
    pause = RUN_ALL["pause_s"] if pause_s is None else pause_s
    table = national.load()
    live_calls = 0
    for c in countries:
        done = state["countries"].get(c, {}).get("status") == "done" and (out_dir / f"summary_{c}.json").is_file()
        if done:
            log(f"{c}: già fatto, saltato")
            continue
        reason = skip_reason(c)
        kwargs = {}
        if not reason and osm_dir:
            f = osm_dir / f"dc_{c}.geojson"
            if f.is_file():
                kwargs = {"osm_geojson": f, "osm_date": (osm_dir / f"dc_{c}.date").read_text().strip()
                          if (osm_dir / f"dc_{c}.date").is_file() else None}
            else:
                reason = f"manca l'estratto {f.name} in {osm_dir}"
        if reason:
            state["countries"][c] = {"status": "skipped", "message": reason, "finished_at": now()}
            log(f"{c}: saltato, {reason}")
        else:
            if not kwargs and live_calls and pause:
                sleep(pause)                                     # Overpass pubblico: uso leggero
            live_calls += 0 if kwargs else 1
            try:
                # anche con il database servono i file per paese: il riepilogo mondiale li legge
                if verify:
                    kwargs = {**kwargs, "with_verify": True, "verify_from": verify.get("from"), "verify_to": verify.get("to")}
                if no2_layer:
                    kwargs = {**kwargs, "no2_layer": True}
                s = runner(c, national.reference_mw(c, table), out_dir, export_files=True, **kwargs)
                state["countries"][c] = {"status": "done", "message": "", "finished_at": now(),
                                         "calibrated": bool(s.get("national_it_mw_reference"))}
                log(f"{c}: {s['sites']} siti, {s['total_mtco2_y']['central']} Mt CO2")
            except LookupError as e:                             # nessuna intensità carbonica: non si inventa
                state["countries"][c] = {"status": "skipped", "message": str(e)[:300], "finished_at": now()}
                log(f"{c}: saltato, {e}")
            except (Exception, SystemExit) as e:                 # un paese che fallisce non ferma gli altri
                state["countries"][c] = {"status": "failed", "message": f"{type(e).__name__}: {str(e)[:300]}",
                                         "finished_at": now()}
                log(f"{c}: errore, {type(e).__name__}: {str(e)[:200]}")
        save_state(state_path, state)
    done = [c for c, v in state["countries"].items() if v["status"] == "done" and (out_dir / f"summary_{c}.json").is_file()]
    summaries = {c: json.loads((out_dir / f"summary_{c}.json").read_text(encoding="utf-8")) for c in done}
    world = world_summary(summaries, state)
    (out_dir / "summary_WORLD.json").write_text(json.dumps(world, ensure_ascii=False, indent=2), encoding="utf-8")
    sites = world_sites({c: json.loads((out_dir / f"sites_{c}.geojson").read_text(encoding="utf-8")) for c in done})
    (out_dir / "sites_WORLD.geojson").write_text(json.dumps(sites, ensure_ascii=False), encoding="utf-8")
    return world


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pipeline in serie su più paesi e riepilogo mondiale.")
    ap.add_argument("--countries", required=True, help="codici ISO separati da virgola, es. IT,FR,DE")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--osm-dir", type=Path, help="cartella con gli estratti osmium dc_XX.geojson (e dc_XX.date)")
    ap.add_argument("--restart", action="store_true", help="ignora lo stato salvato e ricomincia")
    args = ap.parse_args(argv)
    countries = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
    bad = [c for c in countries if not ISO2.match(c)]
    if bad:
        raise SystemExit(f"codici paese non validi: {', '.join(bad)}")
    w = run_all(countries, args.out or paths.data_dir(), args.osm_dir, args.restart)
    print(f"Mondo: {w['countries_done']} paesi, {w['total_mtco2_y']['central']} Mt CO2, "
          f"{100 * w['reference_share']['central']:.1f}% del riferimento IEA {w['reference']['year']}; "
          f"{len(w['failed'])} falliti, {len(w['skipped'])} saltati")
    return 0


if __name__ == "__main__":
    sys.exit(main())
