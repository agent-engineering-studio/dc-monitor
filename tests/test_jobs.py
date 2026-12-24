"""Coda dei lavori (issue #89). Le parti pure si provano sempre; quelle con PostGIS come in test_store."""
import asyncio
import json
import shutil
from datetime import UTC, datetime, timedelta

import pytest

from pipeline import jobs, store
from pipeline.config import WORKER
from tests.test_store import db_url, needs_db, query  # noqa: F401  fixture condivisa

NOW = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)


def test_clean_removes_secrets_and_truncates():
    env = {"ANTHROPIC_API_KEY": "sk-segretissima", "CDSE_CLIENT_SECRET": "segreto-cdse",
           "DC_MONITOR_DATABASE_URL": "postgresql://u:parola%40lunga@db:5432/x"}
    out = jobs.clean("sk-segretissima segreto-cdse parola@lunga parola%40lunga ?securityToken=abc123&x=1 \x00", env)
    assert out == "[redatto] [redatto] [redatto] [redatto] ?securityToken=[redatto]&x=1 "
    assert jobs.clean("x" * 5000, {}) == "x" * 2000
    assert jobs.clean("file \udcff rotto \ud800", {}) == "file  rotto "       # surrogati isolati: non codificabili
    assert jobs.clean("il secondo", {"CDSE_CLIENT_ID": "il"}) == "il secondo"       # valori troppo corti: non sono segreti


def test_validate():
    assert jobs.validate("paese", " it ", "persona") == "IT"
    assert jobs.validate("ember", None, "mcp") is None
    for bad in (("altro", None, "persona"), ("paese", None, "persona"), ("paese", "ITA", "persona"),
                ("ember", "IT", "persona"), ("paese", "IT", "qualcuno")):
        with pytest.raises(ValueError):
            jobs.validate(*bad)


def test_command_line_without_database_stops_with_a_clear_message(monkeypatch):
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    for argv in (["list"], ["add", "--kind", "paese", "--country", "IT"], ["show", "1"], ["cancel", "1"]):
        with pytest.raises(SystemExit, match="DC_MONITOR_DATABASE_URL"):
            jobs.main(argv)
    with pytest.raises(SystemExit, match="codice ISO"):
        jobs.main(["add", "--kind", "paese"])


# ---------- con PostGIS in contenitore ----------

def with_conn(url, body, connections=1):
    """Coda vuota, migrata, e `connections` connessioni passate a `body`."""
    import asyncpg

    async def go():
        conns = [await asyncpg.connect(url) for _ in range(connections)]
        try:
            await store.migrate(conns[0])
            await conns[0].execute("TRUNCATE job RESTART IDENTITY")
            return await body(*conns)
        finally:
            for c in conns:
                await c.close()
    return asyncio.run(go())


@needs_db
def test_equal_active_jobs_are_not_duplicated(db_url):  # noqa: F811
    async def body(conn):
        first = await jobs.enqueue(conn, "paese", "it", now=NOW)
        again = await jobs.enqueue(conn, "paese", "IT", period="2026-12", requested_by="mcp", now=NOW)
        other = await jobs.enqueue(conn, "paese", "FR", now=NOW)
        ember = await jobs.enqueue(conn, "ember", now=NOW)
        ember_again = await jobs.enqueue(conn, "ember", now=NOW)      # paese assente: vale come uguale
        assert first["created"] and first["country"] == "IT" and first["state"] == "in coda"
        assert again == {**first, "created": False}
        assert other["created"] and ember["created"] and not ember_again["created"]
        assert await conn.fetchval("SELECT last_value FROM job_id_seq") == 3          # i doppioni non consumano numeri
        json.dumps(await jobs.list_jobs(conn))
        assert [j["id"] for j in await jobs.list_jobs(conn, limit=2)] == [ember["id"], other["id"]]
        assert (await jobs.get(conn, first["id"]))["run_after"] == NOW.isoformat() and await jobs.get(conn, 999) is None
        # il vincolo vale anche per chi scrive senza passare da enqueue
        import asyncpg
        with pytest.raises(asyncpg.UniqueViolationError):
            await conn.execute("INSERT INTO job (kind, requested_by) VALUES ('ember', 'persona')")
        with pytest.raises(asyncpg.CheckViolationError):
            await conn.execute("INSERT INTO job (kind, requested_by) VALUES ('paese', 'persona')")
    with_conn(db_url, body)


@needs_db
def test_the_same_period_is_planned_only_once(db_url):  # noqa: F811
    async def body(conn):
        for kind, country, period in (("paese", "IT", "2026-12"), ("ember", None, "2026")):
            first = await jobs.enqueue(conn, kind, country, period, "pianificazione", NOW)
            await jobs.claim(conn, NOW)
            await jobs.finish(conn, first["id"], "ok", "", {}, NOW)
            again = await jobs.enqueue(conn, kind, country, period, "pianificazione", NOW)
            assert again["id"] == first["id"] and not again["created"] and again["state"] == "ok"
            manual = await jobs.enqueue(conn, kind, country, period, now=NOW)         # una persona può rifarlo
            assert manual["created"]
            assert await jobs.cancel(conn, manual["id"])
        assert (await jobs.enqueue(conn, "paese", "IT", "2027-01", "pianificazione", NOW))["created"]
    with_conn(db_url, body)


@needs_db
def test_two_concurrent_claims_take_different_jobs(db_url):  # noqa: F811
    async def body(a, b):
        for c in ("IT", "FR"):
            await jobs.enqueue(a, "paese", c, now=NOW)
        tx = a.transaction()
        await tx.start()
        one = await jobs.claim(a, NOW)                 # la riga resta bloccata finché la transazione è aperta
        two = await asyncio.wait_for(jobs.claim(b, NOW), 5)
        await tx.commit()
        assert one["country"] == "IT" and two["country"] == "FR" and one["state"] == "in corso" and one["attempts"] == 1
        assert await jobs.claim(a, NOW) is None
        await jobs.enqueue(a, "paese", "ES", now=NOW)
        got = await asyncio.gather(jobs.claim(a, NOW), jobs.claim(b, NOW))
        assert sorted(j is None for j in got) == [False, True]
    with_conn(db_url, body, connections=2)


@needs_db
def test_finish_retry_cancel_and_orphans(db_url):  # noqa: F811
    async def body(conn):
        job = await jobs.enqueue(conn, "paese", "IT", now=NOW)
        assert await jobs.finish(conn, job["id"], "ok", "", {}, NOW) is None          # non è in corso
        await jobs.claim(conn, NOW)
        assert await jobs.cancel(conn, job["id"]) is None                             # si annulla solo se in coda
        later = NOW + timedelta(hours=1)
        assert (await jobs.retry(conn, job["id"], later, "giù"))["state"] == "in coda"
        assert await jobs.claim(conn, NOW) is None                                    # non ancora
        assert (await jobs.claim(conn, later))["attempts"] == 2
        [orphan] = await jobs.requeue_orphans(conn, later)
        assert orphan["state"] == "in coda" and orphan["run_after"] == later.isoformat() and orphan["finished_at"] is None
        freed = await jobs.claim(conn, later)
        assert freed["attempts"] == 3
        released = await jobs.release(conn, job["id"])                                # arresto ordinato: non conta
        assert released["state"] == "in coda" and released["attempts"] == 2 and released["started_at"] is None
        assert await jobs.release(conn, job["id"]) is None
        for n in range(3, WORKER["max_attempts"]):
            assert (await jobs.claim(conn, later))["attempts"] == n
            assert (await jobs.requeue_orphans(conn, later))[0]["state"] == "in coda"
        assert (await jobs.claim(conn, later))["attempts"] == WORKER["max_attempts"]
        [orphan] = await jobs.requeue_orphans(conn, later)
        assert orphan["state"] == "errore" and "esauriti" in orphan["message"] and orphan["finished_at"]
        assert await jobs.requeue_orphans(conn, later) == []
        second = await jobs.enqueue(conn, "paese", "IT", now=NOW)
        assert second["created"]
        assert (await jobs.cancel(conn, second["id"]))["state"] == "annullato"
        third = await jobs.enqueue(conn, "paese", "IT", now=NOW)
        await jobs.claim(conn, later)
        done = await jobs.finish(conn, third["id"], "parziale", "a" * 3000, {"n": 1}, later)
        assert done["result"] == {"n": 1} and len(done["message"]) == 2000
        with pytest.raises(ValueError):
            await jobs.finish(conn, third["id"], "annullato", "", {}, later)
    with_conn(db_url, body)


@needs_db
def test_command_line(db_url, monkeypatch, capsys):  # noqa: F811
    with_conn(db_url, lambda conn: asyncio.sleep(0))
    monkeypatch.setenv("DC_MONITOR_DATABASE_URL", db_url)
    assert jobs.main(["add", "--kind", "paese", "--country", "it"]) == 0
    assert jobs.main(["add", "--kind", "paese", "--country", "IT"]) == 0
    assert jobs.main(["list"]) == 0 and jobs.main(["show", "1"]) == 0
    out = capsys.readouterr().out
    assert "Accodato" in out and "Già presente" in out and '"country": "IT"' in out
    assert jobs.main(["cancel", "1"]) == 0 and jobs.main(["cancel", "1"]) == 1 and jobs.main(["show", "99"]) == 1


@needs_db
def test_migration_on_a_database_with_the_first_three(db_url, tmp_path, monkeypatch):  # noqa: F811
    import secrets

    import asyncpg
    name = "dcm_mig_" + secrets.token_hex(4)
    for f in sorted(store.MIGRATIONS.glob("00[123]_*.sql")):
        shutil.copy(f, tmp_path / f.name)

    async def go():
        admin = await asyncpg.connect(db_url)
        await admin.execute(f'CREATE DATABASE "{name}"')
        try:
            conn = await asyncpg.connect(f"{db_url.rpartition('/')[0]}/{name}")
            try:
                with monkeypatch.context() as m:
                    m.setattr(store, "MIGRATIONS", tmp_path)
                    assert len(await store.migrate(conn)) == 3
                await store.log_start(conn, ["IT"], NOW)              # dati già presenti
                assert await store.migrate(conn) == ["004_job"]
                assert await conn.fetchval("SELECT count(*) FROM run_log") == 1
            finally:
                await conn.close()
        finally:
            await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
            await admin.close()
    asyncio.run(go())


@needs_db
def test_unencodable_message_does_not_block_the_queue(db_url):  # noqa: F811
    async def body(conn):
        job = await jobs.enqueue(conn, "paese", "IT", now=NOW)
        await jobs.claim(conn, NOW)
        assert (await jobs.retry(conn, job["id"], NOW, "nome \udcff"))["message"] == "nome "
        await jobs.claim(conn, NOW)
        assert (await jobs.finish(conn, job["id"], "errore", "\ud800 fine", {}, NOW))["message"] == " fine"
    with_conn(db_url, body)


def on_new_database(url, body, connections=1):
    """Un database vuoto apposta, eliminato alla fine."""
    import secrets

    import asyncpg
    name = "dcm_mig_" + secrets.token_hex(4)

    async def go():
        admin = await asyncpg.connect(url)
        await admin.execute(f'CREATE DATABASE "{name}"')
        try:
            conns = [await asyncpg.connect(f"{url.rpartition('/')[0]}/{name}") for _ in range(connections)]
            try:
                return await body(*conns)
            finally:
                for c in conns:
                    await c.close()
        finally:
            await admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
            await admin.close()
    return asyncio.run(go())


@needs_db
def test_migration_can_be_repeated_after_restoring_an_older_copy(db_url):  # noqa: F811
    async def body(conn):
        await store.migrate(conn)
        await jobs.enqueue(conn, "paese", "IT", now=NOW)
        await conn.execute("DELETE FROM schema_migrations WHERE version = '004_job'")
        assert await store.migrate(conn) == ["004_job"]
        assert len(await jobs.list_jobs(conn)) == 1
    on_new_database(db_url, body)


@needs_db
def test_two_migrations_at_once_on_an_empty_database(db_url):  # noqa: F811
    async def body(a, b):
        done = await asyncio.gather(store.migrate(a), store.migrate(b))
        assert sorted(len(x) for x in done) == [0, len(list(store.MIGRATIONS.glob("*.sql")))]
        assert await a.fetchval("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND database = "
                                "(SELECT oid FROM pg_database WHERE datname = current_database())") == 0
    on_new_database(db_url, body, connections=2)
