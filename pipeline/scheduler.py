"""Esecuzione pianificata, una volta al mese, con registro dell'esito (issue #10).

    python -m pipeline.scheduler --countries IT,FR --osm-dir estratti/        # resta attivo e parte ogni mese
    python -m pipeline.scheduler --countries IT --once                        # un solo giro, per cron o per prova

I dati di base cambiano lentamente: un giro al mese basta. L'esito va nella tabella run_log del database, se
c'è DC_MONITOR_DATABASE_URL, e sempre in data/run_log.jsonl, una riga per giro.

Verifica satellitare (issue #56), scelta a ogni giro:
- con CDSE_CLIENT_ID e CDSE_CLIENT_SECRET si verifica in proprio, chiedendo al servizio solo i mesi mancanti,
  e si scrive il pacchetto verification_XX.json che l'API serve agli altri;
- senza credenziali ma con DC_MONITOR_VERIFICATION_URL si scarica il pacchetto pubblicato e lo si usa;
- senza nessuno dei due la verifica si salta, e il registro dell'esito lo dice.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import run, run_all, store
from .config import SCHEDULE, VERIFY_UPDATE

ROOT = Path(__file__).resolve().parent.parent


def next_run(now: datetime, day: int = SCHEDULE["day"], hour: int = SCHEDULE["hour_utc"]) -> datetime:
    """Prossimo giro: il giorno `day` del mese alle `hour` UTC, strettamente dopo `now`."""
    cand = now.replace(day=day, hour=hour, minute=0, second=0, microsecond=0)
    if cand <= now:
        y, m = (now.year + 1, 1) if now.month == 12 else (now.year, now.month + 1)
        cand = cand.replace(year=y, month=m)
    return cand


def outcome(world: dict) -> str:
    """ok se nessun paese è fallito; parziale se qualcuno sì; errore se nessuno è riuscito. I saltati sono previsti."""
    if world["countries_done"] == 0:
        return "errore"
    return "parziale" if world["failed"] else "ok"


def verification_plan(today: datetime, env: dict) -> tuple[str, dict | None]:
    """Modalità della verifica per un giro: ("cdse" | "bundle" | "nessuna", periodo o None).

    Il periodo finisce al primo giorno del mese in corso, escluso: il mese in corso è incompleto.
    """
    period = {"from": VERIFY_UPDATE["from"], "to": today.strftime("%Y-%m-01")}
    if run.cdse_credentials_present(env):
        return "cdse", period
    if env.get(run.BUNDLE_URL_ENV, "").strip():
        return "bundle", period
    return "nessuna", None


def once(countries: list[str], out_dir: Path, osm_dir: Path | None, runner=run_all.run_all, now=lambda: datetime.now(UTC),
         env=None) -> dict:
    started = now()
    mode, period = verification_plan(started, os.environ if env is None else env)
    dsn = store.dsn_from_env()
    db = store.Store(dsn) if dsn else None
    log_id = db.log_start(countries, started) if db else None
    try:
        # con le credenziali si aggiornano anche le immagini del livello NO2 (issue #7)
        world = runner(countries, out_dir, osm_dir, restart=True, verify=period, no2_layer=mode == "cdse")
        res, msg = outcome(world), "; ".join(f"{f['country']}: {f['message']}" for f in world["failed"])
    except (Exception, SystemExit) as e:
        res, msg = "errore", f"{type(e).__name__}: {str(e)[:500]}"
    entry = {"started_at": started.isoformat(timespec="seconds"), "finished_at": now().isoformat(timespec="seconds"),
             "countries": countries, "outcome": res, "message": msg, "verification": mode}
    if db:
        db.log_end(log_id, now(), res, msg)
        db.close()
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "run_log.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Esecuzione mensile della pipeline con registro dell'esito.")
    ap.add_argument("--countries", required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "data")
    ap.add_argument("--osm-dir", type=Path)
    ap.add_argument("--once", action="store_true", help="un solo giro, subito")
    args = ap.parse_args(argv)
    countries = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
    if any(not run_all.ISO2.match(c) for c in countries):
        raise SystemExit("codici paese non validi")
    if args.once:
        print(once(countries, args.out, args.osm_dir))
        return 0
    while True:
        nxt = next_run(datetime.now(UTC))
        print(f"Prossimo giro: {nxt.isoformat()}")
        time.sleep(max(0.0, (nxt - datetime.now(UTC)).total_seconds()))
        print(once(countries, args.out, args.osm_dir))
        time.sleep(timedelta(minutes=1).total_seconds())


if __name__ == "__main__":
    sys.exit(main())
