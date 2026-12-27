"""Worker: pianifica ed esegue i lavori della coda in PostGIS (issue #89).

    python -m pipeline.worker --countries IT,FR [--out data/] [--osm-dir estratti/]
    python -m pipeline.worker --countries IT --once     # pianifica il dovuto, svuota la coda eseguibile ed esce

Ogni mese un lavoro 'paese' per paese (OpenStreetMap, Copernicus, NO2, analisi, bozza del report); ogni anno
'ember', 'riferimenti' e, solo nella modalità personale, 'entsoe'. Ne gira uno solo alla volta, garantito da
un blocco consultivo di PostgreSQL. Nessun modello linguistico serve: la bozza del report esce con i testi fissi,
e il worker non approva mai un report. Senza base di dati resta pipeline/scheduler.py.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import signal
import sys
import threading
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

from . import carbon, jobs, osm_bot, paths, report, run_all, scheduler, store, zonal
from .config import REGIONAL_CI, SCHEDULE, WORKER

LOCK_KEY = 890_089          # chiave del blocco consultivo: la stessa per tutti i worker di una base di dati
PROPOSALS_DIR = "proposals"
APPROVED_DIR = "reports_approved"


# ---------- che cosa è dovuto (funzioni pure) ----------

def due(now: datetime, countries: list[str], personal: bool) -> list[dict]:
    """Lavori dovuti a `now`. Chi era spento nel giorno previsto li esegue appena torna acceso, finché dura il
    periodo. Gli annuali vengono prima: i paesi dello stesso giro usano il dataset appena aggiornato."""
    now = now.astimezone(UTC)
    out = []
    if now >= datetime(now.year, WORKER["annual_month"], WORKER["annual_day"], SCHEDULE["hour_utc"], tzinfo=UTC):
        kinds = ("ember", "riferimenti") + (("entsoe",) if personal else ())
        out += [{"kind": k, "country": None, "period": f"{now.year}"} for k in kinds]
    if now >= now.replace(day=SCHEDULE["day"], hour=SCHEDULE["hour_utc"], minute=0, second=0, microsecond=0):
        out += [{"kind": "paese", "country": c, "period": now.strftime("%Y-%m")} for c in countries]
    return out


def retry_at(state: str, attempts: int, now: datetime) -> datetime | None:
    """Quando riprovare, oppure None se l'esito è definitivo. Si riprova solo 'errore'."""
    if state != "errore" or attempts >= WORKER["max_attempts"]:
        return None
    waits = WORKER["retry_wait_h"]
    return now + timedelta(hours=waits[min(max(attempts, 1), len(waits)) - 1])


def country_view(world: dict, countries: list[str]) -> dict:
    """Il riepilogo mondiale visto dai soli paesi richiesti: gli altri non cambiano l'esito del giro."""
    failed = [f for f in world["failed"] if f["country"] in countries]
    skipped = [s for s in world.get("skipped", []) if s["country"] in countries]
    return {**world, "failed": failed, "skipped": skipped, "countries_done": len(countries) - len(failed) - len(skipped)}


def stale_references(today: datetime, regional_year: int, zonal_year: int | None) -> list[str]:
    """File curati a mano più vecchi dell'ultimo anno intero."""
    last = today.year - 1
    out = []
    if regional_year < last:
        out.append(f"data_reference/regional_ci_IT.csv (fattori ISPRA regionali del {regional_year}, ultimo anno intero {last}; "
                   "con il file va aggiornato REGIONAL_CI in pipeline/config.py)")
    if zonal_year is None or zonal_year < last:
        have = f"fermo al {zonal_year}" if zonal_year else "assente"
        out.append(f"data_reference/zonal_IT_{last}.json (medie ENTSO-E per zona: {have})")
    return out


# ---------- esecuzione di un lavoro (sincrona, gira in un thread) ----------

def _keep(target: Path, body: bytes, mark: str) -> Path:
    """Scrive l'archivio senza mai sovrascriverne uno diverso: in quel caso aggiunge l'impronta, poi un numero."""
    n = 0
    while True:
        extra = "" if n == 0 else f"_{mark}" if n == 1 else f"_{mark}_{n}"
        stem, dot, suffixes = target.name.partition(".")
        path = target.with_name(f"{stem}{extra}{dot}{suffixes}")
        if not path.exists():
            new = path.with_name(path.name + ".nuovo")
            new.write_bytes(body)
            os.replace(new, path)
            return path
        if path.read_bytes() == body:
            return path
        n += 1


def archive_approved(country: str, out_dir: Path) -> list[Path]:
    """Se il report corrente è approvato ne conserva json e md in reports_approved/, con la data dei dati nel nome.

    Solleva un'eccezione se non riesce a leggerlo o a copiarlo: in quel caso la bozza non va scritta.
    """
    current = {}
    for suffix in ("", ".en"):
        path = out_dir / f"report_{country}{suffix}.json"
        if path.is_file():
            current[suffix] = json.loads(path.read_text(encoding="utf-8"))
    if not any(report.is_public(r) for r in current.values()):
        return []
    archive = out_dir / APPROVED_DIR
    archive.mkdir(parents=True, exist_ok=True)
    saved = []
    for suffix, rep in current.items():
        date = str(rep["data_generated_at"]).replace(":", "")        # i due punti non stanno in tutti i file system
        if not set(date) <= set("0123456789-+.TZ"):
            raise ValueError("data dei dati del report non valida")
        for ext in ("json", "md"):
            source = out_dir / f"report_{country}{suffix}.{ext}"
            if source.is_file():
                saved.append(_keep(archive / f"report_{country}_{date}{suffix}.{ext}", source.read_bytes(),
                                   rep["content_hash"][:8]))
    return saved


def write_draft(country: str, out_dir: Path) -> list[Path]:
    """Bozza del report con i testi fissi. Un report approvato viene prima archiviato."""
    with paths.exclusive(out_dir):          # un solo blocco: nessuna approvazione fra la copia e la riscrittura
        archive_approved(country, out_dir)
        return report.write_unlocked(country, out_dir)


def run_country(country: str, out_dir: Path, osm_dir: Path | None, once=scheduler.once,
                runner=run_all.run_all, write_osm: bool = False) -> tuple[str, str, dict]:
    seen: dict = {}

    def only_this(countries, out, osm, restart, verify=None, no2_layer=False):
        # redo al posto di restart: il riepilogo mondiale conserva gli altri paesi
        world = runner(countries, out, osm, restart=False, redo=True, verify=verify, no2_layer=no2_layer)
        seen.update(country_view(world, countries))
        return seen

    entry = once([country], out_dir, osm_dir, runner=only_this)
    result = {"verification": entry["verification"]}
    if seen.get("skipped"):                # previsto (più zone, estratto mancante, nessuna intensità): riprovare non serve
        return "parziale", f"paese saltato: {seen['skipped'][0]['message']}", result
    if entry["outcome"] == "errore":
        return "errore", entry["message"], result
    try:
        result["report"] = [p.name for p in write_draft(country, out_dir)]
    except Exception as e:                 # i dati ci sono: non si rifà tutto il giro per il report
        return "parziale", f"dati aggiornati, bozza del report non scritta: {type(e).__name__}: {e}", result
    # Solo i giri pianificati, mai quelli chiesti da MCP o a mano; spento senza token e discussione (issue #183).
    if write_osm and osm_bot.settings():
        try:
            done = osm_bot.run(country, out_dir, write=True)
            result["osm_bot"] = {k: done.get(k) for k in ("written", "skipped", "errors", "changesets")}
        except Exception as e:             # i dati ci sono: la scrittura si ritenta al prossimo giro
            result["osm_bot"] = {"errors": [f"{type(e).__name__}: {e}"]}
    note = " Verifica satellitare non eseguita: né credenziali né pacchetto." if entry["verification"] == "nessuna" else ""
    return entry["outcome"], (entry["message"] or f"dati aggiornati, report in bozza.{note}"), result


def run_ember(out_dir: Path, refresh=carbon.refresh_dataset) -> tuple[str, str, dict]:
    cache = out_dir / "cache"
    refresh(cache)
    read_at = carbon.dataset_read_at(cache)
    return "ok", f"dataset dell'intensità carbonica aggiornato (letto il {read_at})", {"read_at": read_at}


def run_references(today: datetime) -> tuple[str, str, dict]:
    """Solo lettura: dice che cosa aggiornare, non modifica nulla."""
    zref = zonal.latest_reference("IT")
    stale = stale_references(today, REGIONAL_CI["year"], zref["year"] if zref else None)
    msg = "da aggiornare a mano: " + "; ".join(stale) if stale else "i file di riferimento coprono l'ultimo anno intero"
    return "ok", msg, {"stale": stale}


def run_entsoe(out_dir: Path, today: datetime, env: dict | None = None, compute=zonal.compute) -> tuple[str, str, dict]:
    """Medie per zona dell'ultimo anno intero, scritte come proposta: in data_reference le porta una persona."""
    env = os.environ if env is None else env
    if not zonal.enabled(env):
        return "parziale", "modalità personale spenta: nessuna richiesta a ENTSO-E", {}
    year = zonal.last_full_year(today.date().isoformat())
    data = compute({}, year, env[zonal.TOKEN_ENV].strip(), zonal.load_zones(zonal.ZONES_FILE.read_text(encoding="utf-8")))
    if data["errors"]:                     # medie con zone mancanti non si propongono
        return "errore", f"zone non lette: {data['errors']}", {"year": year}
    path = out_dir / PROPOSALS_DIR / f"zonal_IT_{year}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(zonal.aggregates(data), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return ("ok", f"medie {year} scritte in {PROPOSALS_DIR}/{path.name}: una persona le controlla e le porta in data_reference",
            {"year": year, "file": f"{PROPOSALS_DIR}/{path.name}"})


def execute(job: dict, out_dir: Path, osm_dir: Path | None) -> tuple[str, str, dict]:
    """Esegue un lavoro e restituisce (esito, messaggio, risultato). Non solleva eccezioni."""
    try:
        if job["kind"] == "paese":
            return run_country(job["country"], out_dir, osm_dir, write_osm=job.get("requested_by") == "pianificazione")
        if job["kind"] == "ember":
            return run_ember(out_dir)
        if job["kind"] == "riferimenti":
            return run_references(datetime.now(UTC))
        return run_entsoe(out_dir, datetime.now(UTC))
    except (Exception, SystemExit) as e:
        return "errore", f"{type(e).__name__}: {e}", {}


# ---------- ciclo ----------

def in_daemon_thread(fn, *args) -> asyncio.Future:
    """Esegue `fn` in un thread demone: il ciclo di eventi resta libero per i segnali e, se il processo si ferma,
    il lavoro si interrompe con lui invece di trattenerlo."""
    loop = asyncio.get_running_loop()
    future = loop.create_future()

    def settle(value, error):
        if not future.done():
            future.set_exception(error) if error else future.set_result(value)

    def work():
        try:
            value, error = fn(*args), None
        except BaseException as e:  # noqa: B036  l'errore va consegnato a chi aspetta
            value, error = None, e
        with contextlib.suppress(RuntimeError):      # ciclo già chiuso: il worker si sta fermando
            loop.call_soon_threadsafe(settle, value, error)

    threading.Thread(target=work, daemon=True).start()
    return future


async def _pause(stop: asyncio.Event, seconds: float) -> None:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(stop.wait(), seconds)


async def record(conn, job: dict, outcome: tuple[str, str, dict], now: datetime) -> str:
    """Scrive l'esito, oppure rimette il lavoro in coda per un nuovo tentativo."""
    state, message, result = outcome
    when = retry_at(state, job["attempts"], now)
    if when:
        await jobs.retry(conn, job["id"], when, message)
        return f"lavoro {job['id']}: errore, nuovo tentativo dal {when.isoformat(timespec='minutes')}: {jobs.clean(message)[:200]}"
    import asyncpg
    try:
        await jobs.finish(conn, job["id"], state, message, result, now)
    except (TypeError, ValueError, asyncpg.DataError) as e:   # un risultato non scrivibile non deve bloccare la coda
        state, message = "errore", f"esito non registrabile: {type(e).__name__}"
        await jobs.finish(conn, job["id"], state, message, {}, now)
    return f"lavoro {job['id']}: {state}. {jobs.clean(message)[:200]}"


async def _release(dsn: str, conn, job_id: int, log) -> None:
    """Rimette in coda il lavoro interrotto. Se la connessione è caduta durante il lavoro ne apre un'altra; se non
    riesce, il lavoro resta 'in corso' e al riavvio viene recuperato contando il tentativo."""
    import asyncpg
    try:
        await asyncio.wait_for(jobs.release(conn, job_id), 5)
        return
    except Exception:           # connessione persa
        conn.terminate()
    try:
        other = await asyncpg.connect(dsn, timeout=5, command_timeout=5)
        try:
            await jobs.release(other, job_id)
        finally:
            await other.close(timeout=5)
    except Exception as e:
        log(f"lavoro {job_id} non rimesso in coda: {jobs.clean(f'{type(e).__name__}: {e}')}")


async def serve(dsn: str, run_job, countries: list[str], *, once: bool = False, stop: asyncio.Event | None = None,
                clock=lambda: datetime.now(UTC), personal: bool | None = None, poll_s: float | None = None, log=print) -> int:
    """Ciclo del worker. `run_job(lavoro)` restituisce (esito, messaggio, risultato). Nessun errore lo ferma:
    si registra, si riapre la connessione e si continua. Esce con 1 se un altro worker è già attivo."""
    import asyncpg
    stop = stop or asyncio.Event()
    stopping = asyncio.ensure_future(stop.wait())
    personal = zonal.enabled() if personal is None else personal
    poll = WORKER["poll_s"] if poll_s is None else poll_s
    conn, pending, started, migrated, planned = None, None, False, False, False
    try:
        while not stop.is_set():
            try:
                if conn is None or conn.is_closed():
                    conn = await asyncpg.connect(dsn, command_timeout=120)
                    if not await conn.fetchval("SELECT pg_try_advisory_lock($1)", LOCK_KEY):
                        await conn.close()
                        conn = None
                        if not started:
                            log("Un altro worker è già attivo su questa base di dati: esco.")
                            return 1
                        # dopo una caduta la vecchia sessione può tenere il blocco ancora per un po'
                        log("Blocco del worker occupato: riprovo.")
                        await _pause(stop, poll)
                        continue
                    started = True
                    await store.migrate(conn)
                    migrated = True
                    if pending:            # l'esito di un lavoro finito mentre la connessione era caduta
                        log(await record(conn, *pending, clock()))
                        pending = None
                    for job in await jobs.requeue_orphans(conn, clock()):
                        log(f"lavoro {job['id']} rimasto in corso: ora {job['state']}")
                job = await jobs.claim(conn, clock()) if once and planned else None
                if job is None:
                    # con --once si ripianifica a coda vuota: un lavoro rimasto dal periodo prima, finché è aperto,
                    # impedisce di accodare quello del periodo corrente
                    created = 0
                    for item in due(clock(), countries, personal):
                        new = await jobs.enqueue(conn, **item, requested_by="pianificazione", now=clock())
                        if new["created"]:
                            created += 1
                            log(f"pianificato: {jobs.line(new)}")
                    if once and planned and not created:
                        return 0
                    planned = True
                    job = await jobs.claim(conn, clock())
                if job is None:
                    if once:
                        return 0
                    await _pause(stop, poll)
                    continue
                log(f"avvio: {jobs.line(job)}")
                running = in_daemon_thread(run_job, job)
                await asyncio.wait({running, stopping}, return_when=asyncio.FIRST_COMPLETED)
                if not running.done():
                    log(f"arresto richiesto: il lavoro {job['id']} si interrompe e torna in coda")
                    await _release(dsn, conn, job["id"], log)
                    return 0
                try:
                    outcome = running.result()
                except BaseException as e:  # noqa: B036  anche un SystemExit del lavoro è un esito
                    outcome = ("errore", f"{type(e).__name__}: {e}", {})
                pending = (job, outcome)
                log(await record(conn, job, outcome, clock()))
                pending = None
            except Exception as e:
                log(f"errore del worker: {jobs.clean(f'{type(e).__name__}: {e}')}")
                if once and not migrated:        # migrazione impossibile: inutile insistere
                    return 1
                if conn is not None:
                    conn.terminate()       # connessione dubbia: se ne apre un'altra
                    conn = None
                await _pause(stop, poll)
        return 0
    finally:
        stopping.cancel()
        if conn is not None and not conn.is_closed():
            with contextlib.suppress(Exception):
                await conn.close(timeout=5)


async def _main(dsn: str, run_job, countries: list[str], once: bool) -> int:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    return await serve(dsn, run_job, countries, once=once, stop=stop, log=partial(print, flush=True))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Worker con coda dei lavori in PostGIS.")
    ap.add_argument("--countries", required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--osm-dir", type=Path)
    ap.add_argument("--once", action="store_true", help="svuota la coda dei lavori eseguibili ed esce")
    args = ap.parse_args(argv)
    countries = [c.strip().upper() for c in args.countries.split(",") if c.strip()]
    if any(not jobs.ISO2.match(c) for c in countries):
        raise SystemExit("codici paese non validi")
    dsn = store.dsn_from_env()
    if not dsn:
        raise SystemExit(f"Il worker richiede {store.ENV}. Senza base di dati usa python -m pipeline.scheduler.")
    run_job = partial(execute, out_dir=args.out or paths.data_dir(), osm_dir=args.osm_dir)
    return asyncio.run(_main(dsn, run_job, countries, args.once))


if __name__ == "__main__":
    sys.exit(main())
