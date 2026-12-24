"""Coda dei lavori in PostGIS (issue #89), usata dal worker e dalla riga di comando.

    python -m pipeline.jobs add --kind paese --country IT
    python -m pipeline.jobs list
    python -m pipeline.jobs show 12
    python -m pipeline.jobs cancel 12          # solo se è ancora in coda

Come in store.py: asyncpg, senza ORM, interrogazioni parametrizzate; la connessione arriva solo da
DC_MONITOR_DATABASE_URL. Le funzioni restituiscono dizionari serializzabili in JSON.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import UTC, datetime
from urllib.parse import unquote, urlsplit

from . import publish, store, zonal
from .config import WORKER

KINDS = ("paese", "ember", "riferimenti", "entsoe")
REQUESTERS = ("pianificazione", "persona", "mcp")
FINAL_STATES = ("ok", "parziale", "errore")
ISO2 = re.compile(r"^[A-Z]{2}$")
MESSAGE_MAX = 2000
RELEASED = "interrotto da un arresto: torna in coda"
ORPHAN_QUEUED = "interrotto prima della fine: torna in coda"
ORPHAN_FAILED = "interrotto prima della fine e tentativi esauriti"


# ---------- parti pure ----------

def clean(message: str, env: dict | None = None) -> str:
    """Messaggio senza segreti (token ENTSO-E, valori delle variabili riservate, password nella stringa di
    connessione), senza caratteri nulli né surrogati isolati, che PostgreSQL rifiuta, e tagliato a 2000 caratteri."""
    env = os.environ if env is None else env
    text = str(message or "").encode("utf-8", "ignore").decode("utf-8")
    text = zonal.redact(text.replace("\x00", ""))
    values = {env.get(k, "").strip() for k in publish.SECRET_ENV}
    password = urlsplit(env.get(store.ENV, "").strip()).password
    if password:
        values |= {password, unquote(password)}
    # dal più lungo, perché un valore può contenerne un altro; sotto i 4 caratteri si cancellerebbe testo a caso
    for v in sorted((v for v in values if len(v) >= 4), key=len, reverse=True):
        text = text.replace(v, "[redatto]")
    return text[:MESSAGE_MAX]


def validate(kind: str, country: str | None, requested_by: str) -> str | None:
    """Controlla la richiesta e restituisce il codice del paese in maiuscolo, oppure None."""
    if kind not in KINDS:
        raise ValueError(f"tipo di lavoro sconosciuto: {kind!r} (ammessi: {', '.join(KINDS)})")
    if requested_by not in REQUESTERS:
        raise ValueError(f"richiedente sconosciuto: {requested_by!r}")
    code = (country or "").strip().upper() or None
    if kind == "paese":
        if not code or not ISO2.match(code):
            raise ValueError("per un lavoro 'paese' serve il codice ISO a due lettere, es. IT")
    elif code:
        raise ValueError(f"il lavoro '{kind}' non vuole un paese")
    return code


def _dict(row) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    for k in ("requested_at", "run_after", "started_at", "finished_at"):
        d[k] = d[k].isoformat() if d[k] else None
    d["result"] = json.loads(d["result"])
    return d


# ---------- coda ----------

async def _same(conn, kind, country, period, requested_by):
    """Il lavoro che impedisce di accodarne un altro uguale: attivo, oppure già pianificato per il periodo."""
    row = await conn.fetchrow("SELECT * FROM job WHERE kind = $1 AND country IS NOT DISTINCT FROM $2 "
                              "AND state IN ('in coda', 'in corso')", kind, country)
    if row is None and requested_by == "pianificazione":
        row = await conn.fetchrow("SELECT * FROM job WHERE kind = $1 AND country IS NOT DISTINCT FROM $2 "
                                  "AND period IS NOT DISTINCT FROM $3 AND requested_by = 'pianificazione'", kind, country, period)
    return row


async def enqueue(conn, kind: str, country: str | None = None, period: str | None = None, requested_by: str = "persona",
                  now: datetime | None = None) -> dict:
    """Accoda un lavoro. Se ce n'è già uno uguale restituisce quello, con `created: False`."""
    country = validate(kind, country, requested_by)
    now = now or datetime.now(UTC)
    for _ in range(3):                       # un altro processo può inserire o chiudere il lavoro nel frattempo
        row = await _same(conn, kind, country, period, requested_by)     # prima si legge: non consuma numeri di serie
        if row is not None:
            return {**_dict(row), "created": False}
        row = await conn.fetchrow("INSERT INTO job (kind, country, period, requested_by, requested_at, run_after) "
                                  "VALUES ($1, $2, $3, $4, $5, $5) ON CONFLICT DO NOTHING RETURNING *",
                                  kind, country, period, requested_by, now)
        if row is not None:
            return {**_dict(row), "created": True}
    raise RuntimeError(f"lavoro non accodato: {kind} {country or ''}")


async def claim(conn, now: datetime) -> dict | None:
    """Prende il primo lavoro eseguibile e lo mette 'in corso'. Due richieste insieme non prendono lo stesso."""
    return _dict(await conn.fetchrow(
        "UPDATE job SET state = 'in corso', started_at = $1, finished_at = NULL, attempts = attempts + 1 "
        "WHERE id = (SELECT id FROM job WHERE state = 'in coda' AND run_after <= $1 ORDER BY run_after, id "
        "FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING *", now))


async def finish(conn, id: int, state: str, message: str, result: dict, now: datetime) -> dict | None:
    """Chiude un lavoro in corso. None se non è più in corso."""
    if state not in FINAL_STATES:
        raise ValueError(f"esito non ammesso: {state!r}")
    return _dict(await conn.fetchrow(
        "UPDATE job SET state = $2, message = $3, result = $4::jsonb, finished_at = $5 "
        "WHERE id = $1 AND state = 'in corso' RETURNING *", id, state, clean(message), json.dumps(result or {}), now))


async def retry(conn, id: int, run_after: datetime, message: str) -> dict | None:
    """Rimette in coda un lavoro in corso, da non riprendere prima di `run_after`."""
    return _dict(await conn.fetchrow(
        "UPDATE job SET state = 'in coda', run_after = $2, message = $3 WHERE id = $1 AND state = 'in corso' RETURNING *",
        id, run_after, clean(message)))


async def release(conn, id: int) -> dict | None:
    """Arresto ordinato: il lavoro in corso torna in coda e il tentativo non conta."""
    return _dict(await conn.fetchrow(
        "UPDATE job SET state = 'in coda', attempts = greatest(attempts - 1, 0), started_at = NULL, message = $2 "
        "WHERE id = $1 AND state = 'in corso' RETURNING *", id, RELEASED))


async def cancel(conn, id: int) -> dict | None:
    """Annulla un lavoro ancora in coda. None se non esiste o è già partito o finito."""
    return _dict(await conn.fetchrow(
        "UPDATE job SET state = 'annullato', finished_at = now() WHERE id = $1 AND state = 'in coda' RETURNING *", id))


async def get(conn, id: int) -> dict | None:
    return _dict(await conn.fetchrow("SELECT * FROM job WHERE id = $1", id))


async def list_jobs(conn, limit: int = 20) -> list[dict]:
    """Gli ultimi lavori, dal più recente."""
    return [_dict(r) for r in await conn.fetch("SELECT * FROM job ORDER BY id DESC LIMIT $1", limit)]


async def requeue_orphans(conn, now: datetime) -> list[dict]:
    """Lavori rimasti 'in corso' senza nessuno che li esegua: tornano in coda, o in errore se hanno finito i tentativi.

    Va chiamata solo da chi ha il blocco del worker (vedi pipeline/worker.py).
    """
    rows = await conn.fetch(
        "UPDATE job SET state = CASE WHEN attempts >= $2 THEN 'errore' ELSE 'in coda' END, "
        "message = CASE WHEN attempts >= $2 THEN $3 ELSE $4 END, "
        "finished_at = CASE WHEN attempts >= $2 THEN $1::timestamptz END, run_after = $1 "
        "WHERE state = 'in corso' RETURNING *", now, WORKER["max_attempts"], ORPHAN_FAILED, ORPHAN_QUEUED)
    return [_dict(r) for r in rows]


# ---------- riga di comando ----------

def line(job: dict) -> str:
    what = " ".join(x for x in (job["kind"], job["country"], job["period"]) if x)
    text = f"{job['id']:>5}  {job['state']:<9}  {what}  (tentativi {job['attempts']}, chiesto {job['requested_at'][:16]})"
    return f"{text}  {job['message'][:120]}" if job["message"] else text


async def _command(args, dsn: str) -> int:
    import asyncpg
    conn = await asyncpg.connect(dsn)
    try:
        await store.migrate(conn)
        if args.command == "add":
            job = await enqueue(conn, args.kind, args.country, args.period)
            print(("Accodato: " if job["created"] else "Già presente: ") + line(job))
        elif args.command == "list":
            for job in await list_jobs(conn, args.limit):
                print(line(job))
        elif args.command == "show":
            job = await get(conn, args.id)
            if job is None:
                print(f"Lavoro {args.id} non trovato.")
                return 1
            print(json.dumps(job, ensure_ascii=False, indent=2))
        elif await cancel(conn, args.id) is None:
            print(f"Lavoro {args.id} non annullato: non esiste o non è più in coda.")
            return 1
        else:
            print(f"Lavoro {args.id} annullato.")
        return 0
    finally:
        await conn.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Coda dei lavori del worker.")
    sub = ap.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="accoda un lavoro")
    add.add_argument("--kind", required=True, choices=KINDS)
    add.add_argument("--country", help="codice ISO, solo per 'paese'")
    add.add_argument("--period", help="es. 2026-12 o 2026 (facoltativo)")
    sub.add_parser("list", help="ultimi lavori").add_argument("--limit", type=int, default=20)
    for name, text in (("show", "dettaglio di un lavoro"), ("cancel", "annulla un lavoro in coda")):
        sub.add_parser(name, help=text).add_argument("id", type=int)
    args = ap.parse_args(argv)
    if args.command == "add":
        try:
            validate(args.kind, args.country, "persona")
        except ValueError as e:
            raise SystemExit(str(e)) from None
    dsn = store.dsn_from_env()
    if not dsn:
        raise SystemExit(f"La coda dei lavori sta nella base di dati: imposta {store.ENV}.")
    return asyncio.run(_command(args, dsn))


if __name__ == "__main__":
    sys.exit(main())
