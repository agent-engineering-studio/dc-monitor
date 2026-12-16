"""Archivio PostGIS e storico (issue #10).

Le parti pure si provano sempre. Quelle che usano il database partono solo se DC_MONITOR_TEST_DATABASE_URL punta
a un PostGIS avviato in contenitore (vedi README e il flusso CI): a ogni sessione si crea un database con nome
casuale e lo si elimina alla fine, così i test non toccano mai un database esistente.
"""
import asyncio
import json
import os
import secrets
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from pipeline import analysis, scheduler, store, verify

FIXTURES = Path(__file__).parent / "fixtures"
TEST_DSN = os.environ.get("DC_MONITOR_TEST_DATABASE_URL", "").strip()
needs_db = pytest.mark.skipif(not TEST_DSN, reason="serve DC_MONITOR_TEST_DATABASE_URL (PostGIS in contenitore)")


# ---------- parti pure ----------

@pytest.mark.parametrize("now, expected", [
    (datetime(2026, 12, 16, 10, tzinfo=UTC), datetime(2027, 1, 1, 3, tzinfo=UTC)),
    (datetime(2027, 1, 1, 2, 59, tzinfo=UTC), datetime(2027, 1, 1, 3, tzinfo=UTC)),
    (datetime(2027, 1, 1, 3, tzinfo=UTC), datetime(2027, 2, 1, 3, tzinfo=UTC)),
])
def test_next_monthly_run(now, expected):
    assert scheduler.next_run(now) == expected


def test_outcome():
    assert scheduler.outcome({"countries_done": 3, "failed": []}) == "ok"
    assert scheduler.outcome({"countries_done": 3, "failed": [{"country": "DE"}]}) == "parziale"
    assert scheduler.outcome({"countries_done": 0, "failed": []}) == "errore"


def feat(i, status=None, name=""):
    p = {"id": i, "name": name, "operator": ""}
    if status:
        p["verification"] = {"status": status}
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [9, 45]}, "properties": p}


def test_changes_since_previous_run():
    prev = {"features": [feat("w1", "coerente"), feat("w2", "coerente", "Vecchio"), feat("w3")]}
    now = [feat("w1", "smentito"), feat("w3"), feat("w4")]
    c = analysis.changes(prev, now, "2026-11-01T03:00:00+00:00")
    assert c == {"previous_generated_at": "2026-11-01T03:00:00+00:00", "new": 1, "status_changed": 1,
                 "gone": [{"id": "w2", "name": "Vecchio", "operator": ""}]}
    assert now[0]["properties"]["change"] == {"kind": "stato_cambiato", "status_before": "coerente"}
    assert now[2]["properties"]["change"] == {"kind": "nuovo"} and "change" not in now[1]["properties"]
    assert analysis.changes(None, [feat("w9")]) is None and "change" not in feat("w9")["properties"]


def test_connection_string_only_from_environment():
    assert store.dsn_from_env({}) is None and store.dsn_from_env({"DC_MONITOR_DATABASE_URL": " "}) is None
    assert store.dsn_from_env({"DC_MONITOR_DATABASE_URL": "postgresql://h/db"}) == "postgresql://h/db"


class FakeCache:
    def __init__(self):
        self.data = {}

    def get_series(self, osm_id, sensor, a, b):
        return self.data.get((osm_id, sensor, a, b))

    def put_series(self, osm_id, sensor, a, b, series):
        self.data[(osm_id, sensor, a, b)] = series


def test_series_are_not_downloaded_twice_for_the_same_period():
    cache, calls = FakeCache(), []

    def get():
        calls.append(1)
        return [{"month": "2020-01", "ndvi": 0.2}]
    for _ in range(2):
        assert verify.cached_series(cache, "w1", "ndvi", "2018-07-01", "2026-12-01", get) == [{"month": "2020-01", "ndvi": 0.2}]
    assert len(calls) == 1
    verify.cached_series(cache, "w1", "ndvi", "2019-01-01", "2026-12-01", get)       # periodo diverso: si scarica
    assert len(calls) == 2
    verify.cached_series(None, "w1", "ndvi", "2018-07-01", "2026-12-01", get)        # senza archivio: sempre
    assert len(calls) == 3


@pytest.fixture
def files_api(tmp_path, monkeypatch):
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    run_mod.run("IT", 609, tmp_path, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json", known_file=None)
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    with TestClient(api_main.app) as c:
        yield c


def test_bbox_and_history_without_database(files_api):
    r = files_api.get("/api/sites?bbox=8.9,45.3,9.4,45.6")               # Milano
    feats = r.json()["features"]
    assert r.status_code == 200 and feats and all(8.9 <= f["geometry"]["coordinates"][0] <= 9.4 for f in feats)
    assert files_api.get("/api/sites?bbox=9,45,8,46").status_code == 422   # ovest > est
    assert files_api.get("/api/sites?bbox=a,b,c,d").status_code == 422
    assert files_api.get("/api/sites?bbox=0,0,200,10").status_code == 422
    assert files_api.get("/api/sites/w1/history").status_code == 404
    assert files_api.get("/api/countries/IT/history").status_code == 404
    assert files_api.get("/api/sites/1%3BDROP/history").status_code == 422


# ---------- con PostGIS in contenitore ----------

@pytest.fixture(scope="module")
def db_url():
    if not TEST_DSN:
        pytest.skip("serve DC_MONITOR_TEST_DATABASE_URL")
    import asyncpg
    name = "dcm_test_" + secrets.token_hex(4)

    async def admin(sql):
        conn = await asyncpg.connect(TEST_DSN)
        try:
            await conn.execute(sql)
        finally:
            await conn.close()
    asyncio.run(admin(f'CREATE DATABASE "{name}"'))
    base, _, _ = TEST_DSN.rpartition("/")
    yield f"{base}/{name}"
    asyncio.run(admin(f'DROP DATABASE "{name}" WITH (FORCE)'))


def query(url, sql, *args):
    import asyncpg

    async def go():
        conn = await asyncpg.connect(url)
        try:
            return await conn.fetch(sql, *args)
        finally:
            await conn.close()
    return asyncio.run(go())


@pytest.fixture
def pipeline_env(monkeypatch):
    from pipeline import carbon
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@needs_db
def test_two_runs_give_history_changes_and_api(db_url, tmp_path, monkeypatch, pipeline_env):
    from pipeline import run as run_mod
    monkeypatch.setenv("DC_MONITOR_DATABASE_URL", db_url)
    s1 = run_mod.run("IT", 609, tmp_path, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json", known_file=None)
    assert not (tmp_path / "sites_IT.geojson").exists()                           # con il database, file solo a richiesta
    s2 = run_mod.run("IT", 609, tmp_path, osm_geojson=FIXTURES / "osmium_sintetico.geojson", osm_date="2026-12-15",
                     known_file=None, export_files=True)
    assert (tmp_path / "sites_IT.geojson").exists() and s2["run_id"] > s1["run_id"]
    runs = query(db_url, "SELECT id, country, assumptions, sources FROM run ORDER BY id")
    assert len(runs) == 2 and {r["country"] for r in runs} == {"IT"}
    # riproducibile: ipotesi e fonti con le loro date sono conservate
    assert json.loads(runs[0]["assumptions"])["pue"]["central"] == 1.5
    assert all(src.get("read_at") for src in json.loads(runs[0]["sources"]) if src["name"].startswith(("OpenStreetMap", "Ember")))
    # cambi: i siti del secondo giro sono tutti nuovi, quelli del primo spariti
    assert s1["changes"] is None and s2["changes"]["new"] == 5 and len(s2["changes"]["gone"]) == 71
    assert query(db_url, "SELECT count(*) AS n FROM site")[0]["n"] == 76
    footprints = query(db_url, "SELECT count(*) AS n FROM site WHERE footprint IS NOT NULL")[0]["n"]
    assert footprints > 0

    monkeypatch.setattr(api_main, "DATA", tmp_path / "vuota")
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    with TestClient(api_main.app) as c:
        assert c.get("/api/countries").json() == ["IT"]
        assert c.get("/api/countries/IT/summary").json()["run_id"] == s2["run_id"]
        assert len(c.get("/api/countries/IT/sites").json()["features"]) == 5
        hist = c.get("/api/countries/IT/history").json()
        assert [h["run"] for h in hist] == [s1["run_id"], s2["run_id"]] and hist[0]["sites"] == 71
        assert len(c.get("/api/sites/w945724439/history").json()) == 1               # Noviglio: solo nel primo giro
        assert c.get("/api/sites/w999/history").status_code == 404
        box = c.get("/api/sites?bbox=-180,-90,180,90").json()["features"]
        assert len(box) == 5                                                          # solo l'ultima esecuzione del paese
        assert c.get("/api/countries/FR/summary").status_code == 404


@needs_db
def test_migrations_are_applied_once(db_url):
    import asyncpg

    async def go():
        conn = await asyncpg.connect(db_url)
        try:
            await store.migrate(conn)
            return await store.migrate(conn)
        finally:
            await conn.close()
    assert asyncio.run(go()) == []
    assert [r["version"] for r in query(db_url, "SELECT version FROM schema_migrations")] == ["001_schema"]


@needs_db
def test_series_cache_in_database(db_url):
    with store.Store(db_url) as st:
        assert st.get_series("w1", "no2", "2018-07-01", "2026-12-01") is None
        series = [{"month": "2020-01", "no2_mol_m2": 4e-5, "background_mol_m2": 3e-5}, {"month": "2020-02", "no2_mol_m2": None,
                                                                                       "background_mol_m2": None}]
        st.put_series("w1", "no2", "2018-07-01", "2026-12-01", series)
        assert st.get_series("w1", "no2", "2018-07-01", "2026-12-01") == series
        assert st.get_series("w1", "no2", "2019-01-01", "2026-12-01") is None


@needs_db
def test_scheduled_run_is_logged(db_url, tmp_path, monkeypatch):
    monkeypatch.setenv("DC_MONITOR_DATABASE_URL", db_url)
    fake = lambda countries, out, osm, restart: {"countries_done": 1, "failed": [{"country": "DE", "message": "x"}]}  # noqa: E731
    entry = scheduler.once(["IT", "DE"], tmp_path, None, runner=fake)
    assert entry["outcome"] == "parziale" and "DE" in entry["message"]
    rows = query(db_url, "SELECT outcome, countries, finished_at FROM run_log ORDER BY id DESC LIMIT 1")
    assert rows[0]["outcome"] == "parziale" and list(rows[0]["countries"]) == ["IT", "DE"] and rows[0]["finished_at"]
    assert json.loads((tmp_path / "run_log.jsonl").read_text().splitlines()[-1])["outcome"] == "parziale"
