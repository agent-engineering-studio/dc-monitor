"""Worker (issue #89): pianificazione, riprove, lavori e ciclo. Nessuna rete; la parte con PostGIS come in test_store."""
import asyncio
import json
import os
import signal
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from pipeline import ai, carbon, run_all, worker, zonal
from tests.test_jobs import with_conn
from tests.test_store import db_url, needs_db, query  # noqa: F401  fixture condivisa

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)


def kinds(now, personal=False, countries=("IT",)):
    return [(j["kind"], j["country"], j["period"]) for j in worker.due(now, list(countries), personal)]


def test_due_jobs():
    assert kinds(datetime(2027, 3, 1, 2, 59, tzinfo=UTC)) == []
    assert kinds(datetime(2027, 3, 1, 3, 0, tzinfo=UTC), countries=("IT", "FR")) == [
        ("paese", "IT", "2027-03"), ("paese", "FR", "2027-03")]
    assert kinds(datetime(2027, 3, 20, tzinfo=UTC)) == [("paese", "IT", "2027-03")]      # recupero: il Mac era spento
    assert kinds(datetime(2027, 9, 30, tzinfo=UTC), personal=True) == [("paese", "IT", "2027-09")]
    assert kinds(NOW, personal=True) == [("ember", None, "2026"), ("riferimenti", None, "2026"), ("entsoe", None, "2026"),
                                         ("paese", "IT", "2026-12")]
    assert [k for k, _, _ in kinds(NOW)] == ["ember", "riferimenti", "paese"]


def test_retry_only_errors_with_growing_wait():
    assert worker.retry_at("errore", 1, NOW) == NOW + timedelta(hours=1)
    assert worker.retry_at("errore", 2, NOW) == NOW + timedelta(hours=6)
    assert worker.retry_at("errore", 3, NOW) is None
    assert worker.retry_at("parziale", 1, NOW) is None and worker.retry_at("ok", 1, NOW) is None


def test_stale_references():
    assert worker.stale_references(NOW, 2025, 2025) == []
    [ispra] = worker.stale_references(NOW, 2024, 2025)
    assert "regional_ci_IT.csv" in ispra and "2024" in ispra
    out = worker.stale_references(datetime(2027, 10, 1, tzinfo=UTC), 2024, None)
    assert len(out) == 2 and "zonal_IT_2026.json" in out[1] and "assente" in out[1]
    state, message, result = worker.run_references(NOW)
    assert state == "ok" and message.startswith("da aggiornare a mano") and result["stale"]


class Response:
    def __init__(self, body, ok=True):
        self.content, self.ok = body, ok

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError("HTTP 503")


def test_ember_refresh_keeps_the_old_file_on_failure(tmp_path):
    path = tmp_path / "owid-energy-data.csv"
    path.write_text("vecchio")
    for bad in (Response(b"", ok=False), Response(b"<html>errore</html>"), Response(b"iso_code,year,carbon_intensity_elec\n"),
                Response(b"iso_code,year,altro\nITA,2025,1\n")):
        with pytest.raises((RuntimeError, ValueError)):
            carbon.refresh_dataset(tmp_path, get=lambda *a, response=bad, **k: response)
        assert path.read_text() == "vecchio" and list(tmp_path.iterdir()) == [path]
    new = b"iso_code,year,carbon_intensity_elec\nITA,2025,284.78\n"
    carbon.refresh_dataset(tmp_path, get=lambda *a, **k: Response(new))
    assert path.read_bytes() == new and carbon.carbon_intensity("IT", tmp_path) == (284.78, 2025)


ENTSOE_ENV = {"DC_MONITOR_PERSONAL_DATA": "1", "ENTSOE_API_TOKEN": "token-di-prova"}


def test_entsoe_writes_only_aggregates_as_a_proposal(tmp_path):
    seen = []

    def compute(sites, year, token, zones):
        seen.append((year, token))
        return {"year": year, "generated_at": "x", "factors": {}, "errors": {},
                "zones": {"NORD": {"eic": "e", "mean_g_kwh": 300.0, "hours": 8760, "monthly": {}, "hourly": {"h": 1}}}}

    before = sorted(zonal.REFERENCE_DIR.iterdir())
    state, message, result = worker.run_entsoe(tmp_path, NOW, ENTSOE_ENV, compute)
    out = json.loads((tmp_path / "proposals" / "zonal_IT_2025.json").read_text())
    assert state == "ok" and seen == [(2025, "token-di-prova")] and "hourly" not in out["zones"]["NORD"]
    assert sorted(zonal.REFERENCE_DIR.iterdir()) == before and result["file"] == "proposals/zonal_IT_2025.json"
    broken = lambda *a: {"errors": {"NORD": "HTTP 503"}}  # noqa: E731
    assert worker.run_entsoe(tmp_path / "b", NOW, ENTSOE_ENV, broken)[0] == "errore" and not (tmp_path / "b").exists()
    assert worker.run_entsoe(tmp_path / "c", NOW, {}, compute)[0] == "parziale" and len(seen) == 1


def test_country_jobs_keep_the_other_countries_and_draft_the_report_without_models(tmp_path, monkeypatch):
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    for name in ("DC_MONITOR_DATABASE_URL", "ANTHROPIC_API_KEY", "CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET",
                 "DC_MONITOR_VERIFICATION_URL", "DC_MONITOR_PERSONAL_DATA"):
        monkeypatch.delenv(name, raising=False)
    osm_dir = tmp_path / "estratti"
    osm_dir.mkdir()
    for c in ("IT", "FR"):
        (osm_dir / f"dc_{c}.geojson").write_text((FIXTURES / "osmium_sintetico.geojson").read_text())
    out = tmp_path / "out"

    def job(country):
        return worker.run_country(country, out, osm_dir)

    assert job("IT")[0] == "ok"
    state, message, result = job("FR")
    assert state == "ok" and "non eseguita" in message and result["verification"] == "nessuna"
    world = json.loads((out / run_all.STATE_FILE).read_text())["countries"]
    assert set(world) == {"IT", "FR"}
    assert json.loads((out / "summary_WORLD.json").read_text())["countries_done"] == 2

    # con la chiave presente la bozza esce comunque senza chiamare alcun modello
    def forbidden(*a, **k):
        raise AssertionError("nessun modello")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "chiave-di-prova")
    monkeypatch.setattr(ai, "call", forbidden)
    for p in worker.write_draft("IT", out):
        if p.suffix == ".json":
            rep = json.loads(p.read_text())
            assert rep["status"] == "bozza" and rep["approval"] is None
            assert all(s["comment"]["by"] is None for s in rep["sections"] if s["comment"])
    monkeypatch.delenv("ANTHROPIC_API_KEY")

    # un paese che fallisce è 'errore' anche se gli altri nel riepilogo stanno bene; uno saltato non si riprova
    monkeypatch.setattr(carbon, "carbon_intensity", forbidden)
    state, message, _ = job("FR")
    assert state == "errore" and message.startswith("FR:")
    assert json.loads((out / "summary_WORLD.json").read_text())["countries_done"] == 1
    state, message, _ = job("US")
    assert state == "parziale" and "zone di rete" in message


def test_execute_turns_exceptions_into_errors(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise SystemExit("cartella sparita")

    monkeypatch.setattr(worker, "run_ember", boom)
    assert worker.execute({"kind": "ember", "country": None}, tmp_path, None) == ("errore", "SystemExit: cartella sparita", {})


def test_command_line_needs_the_database(monkeypatch):
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="pipeline.scheduler"):
        worker.main(["--countries", "IT"])
    with pytest.raises(SystemExit, match="codici paese"):
        worker.main(["--countries", "Italia"])


# ---------- con PostGIS in contenitore ----------

def serve(url, run_job, countries=("IT",), now=NOW, **kwargs):
    kwargs.setdefault("once", True)
    log = []
    code = asyncio.run(worker.serve(url, run_job, list(countries), clock=lambda: now, personal=False, poll_s=0.05,
                                    log=log.append, **kwargs))
    return code, log


def reset(url):
    with_conn(url, lambda conn: asyncio.sleep(0))


def states(url):
    return {(r["kind"], r["country"]): (r["state"], r["attempts"]) for r in query(url, "SELECT * FROM job")}


@needs_db
def test_once_plans_runs_and_does_not_repeat_the_period(db_url):  # noqa: F811
    reset(db_url)
    done = []

    def run_job(job):
        done.append((job["kind"], job["country"]))
        return "ok", "fatto", {"k": job["kind"]}

    assert serve(db_url, run_job, ("IT", "FR"))[0] == 0
    assert done == [("ember", None), ("riferimenti", None), ("paese", "IT"), ("paese", "FR")]
    assert serve(db_url, run_job, ("IT", "FR"), now=NOW + timedelta(days=1))[0] == 0 and len(done) == 4
    assert serve(db_url, run_job, ("IT", "FR"), now=datetime(2027, 1, 1, 3, tzinfo=UTC))[0] == 0 and len(done) == 6


@needs_db
def test_retries_until_attempts_run_out(db_url, monkeypatch):  # noqa: F811
    reset(db_url)
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "segreto-del-servizio")

    def run_job(job):
        if job["kind"] == "paese":
            raise RuntimeError("rifiutato: segreto-del-servizio")
        return ("parziale", "a metà", {}) if job["kind"] == "ember" else ("ok", "", {"non": {1}})

    _, log = serve(db_url, run_job)
    assert states(db_url) == {("ember", None): ("parziale", 1), ("riferimenti", None): ("errore", 1), ("paese", "IT"): ("in coda", 1)}
    _, log2 = serve(db_url, run_job)                                       # prima dell'attesa non si riprova
    assert states(db_url)[("paese", "IT")] == ("in coda", 1)
    for hours in (1, 7):
        _, more = serve(db_url, run_job, now=NOW + timedelta(hours=hours))
        log += more
    assert states(db_url)[("paese", "IT")] == ("errore", 3)
    message = query(db_url, "SELECT message FROM job WHERE kind = 'paese'")[0]["message"]
    assert message == "RuntimeError: rifiutato: [redatto]" and "segreto-del-servizio" not in "\n".join(log + log2)


@needs_db
def test_only_one_worker(db_url):  # noqa: F811
    reset(db_url)

    async def body(holder):
        assert await holder.fetchval("SELECT pg_try_advisory_lock($1)", worker.LOCK_KEY)
        log = []
        code = await worker.serve(db_url, lambda job: pytest.fail("non deve eseguire"), ["IT"], log=log.append)
        assert code == 1 and "già attivo" in log[0]
        assert await holder.fetchval("SELECT count(*) FROM job") == 0
    with_conn(db_url, body)


@needs_db
def test_outcome_is_recorded_after_the_connection_drops(db_url):  # noqa: F811
    reset(db_url)

    def run_job(job):
        if job["kind"] == "paese":
            query(db_url, "SELECT pg_terminate_backend(pid) FROM pg_locks WHERE locktype = 'advisory' AND database = "
                          "(SELECT oid FROM pg_database WHERE datname = current_database())")
        return "ok", "fatto", {}

    code, log = serve(db_url, run_job)
    assert code == 0 and states(db_url)[("paese", "IT")] == ("ok", 1)
    assert any("errore del worker" in line for line in log)


@needs_db
def test_stop_leaves_the_running_job_to_be_resumed(db_url):  # noqa: F811
    reset(db_url)
    release = threading.Event()

    async def go():
        stop, loop = asyncio.Event(), asyncio.get_running_loop()

        def run_job(job):
            loop.call_soon_threadsafe(stop.set)
            release.wait(30)
            return "ok", "", {}

        return await asyncio.wait_for(worker.serve(db_url, run_job, ["IT"], stop=stop, clock=lambda: NOW, personal=False,
                                                   log=lambda m: None), 10)

    try:
        assert asyncio.run(go()) == 0
    finally:
        release.set()
    assert states(db_url)[("ember", None)] == ("in corso", 1)
    seen = []
    serve(db_url, lambda job: (seen.append((job["kind"], job["attempts"])), ("ok", "", {}))[1])
    assert ("ember", 2) in seen and states(db_url)[("ember", None)] == ("ok", 2)


@needs_db
def test_sigterm_ends_the_process_during_a_job(db_url):  # noqa: F811
    reset(db_url)
    code = ("import asyncio, sys, time\n"
            "from pipeline import worker\n"
            "def run_job(job):\n"
            "    print('dentro', flush=True)\n"
            "    time.sleep(60)\n"
            "sys.exit(asyncio.run(worker._main(sys.argv[1], run_job, ['IT'], False)))\n")
    env = {**os.environ, "DC_MONITOR_PERSONAL_DATA": ""}
    p = subprocess.Popen([sys.executable, "-c", code, db_url], stdout=subprocess.PIPE, text=True, env=env,  # noqa: S603
                         cwd=Path(__file__).resolve().parent.parent)
    try:
        for line in p.stdout:
            if line.startswith("dentro"):
                break
        p.send_signal(signal.SIGTERM)
        assert p.wait(15) == 0
    finally:
        p.kill()
    assert [r["state"] for r in query(db_url, "SELECT state FROM job WHERE started_at IS NOT NULL")] == ["in corso"]


@needs_db
def test_country_job_end_to_end_with_the_database(db_url, tmp_path, monkeypatch):  # noqa: F811
    """La pipeline sincrona, con il suo ciclo di eventi (store.Store), gira nel thread del worker."""
    reset(db_url)
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    for name in ("ANTHROPIC_API_KEY", "CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET", "DC_MONITOR_VERIFICATION_URL",
                 "DC_MONITOR_PERSONAL_DATA"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DC_MONITOR_DATABASE_URL", db_url)
    (tmp_path / "dc_IT.geojson").write_text((FIXTURES / "osmium_sintetico.geojson").read_text())
    out = tmp_path / "out"

    def run_job(job):
        return worker.execute(job, out, tmp_path) if job["kind"] == "paese" else ("ok", "", {})

    assert serve(db_url, run_job)[0] == 0
    [row] = query(db_url, "SELECT state, message, result FROM job WHERE kind = 'paese'")
    assert row["state"] == "ok", row["message"]
    assert "report_IT.json" in json.loads(row["result"])["report"]
    assert query(db_url, "SELECT outcome FROM run_log ORDER BY id DESC LIMIT 1")[0]["outcome"] == "ok"
    assert query(db_url, "SELECT count(*) AS n FROM run WHERE country = 'IT'")[0]["n"] >= 1
