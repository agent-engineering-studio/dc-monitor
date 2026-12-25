"""Archivio PostGIS e storico (issue #10).

Le parti pure si provano sempre. Quelle che usano il database partono solo se DC_MONITOR_TEST_DATABASE_URL punta
a un PostGIS avviato in contenitore (vedi docs/riferimenti/servizi.md e il flusso CI): a ogni sessione si crea un database con nome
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
from pipeline.config import VERIFY_UPDATE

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


def test_verification_plan_chooses_mode_and_closed_period():
    today = datetime(2026, 12, 23, 3, 0, tzinfo=UTC)
    creds = {"CDSE_CLIENT_ID": "a", "CDSE_CLIENT_SECRET": "b"}
    url = {"DC_MONITOR_VERIFICATION_URL": "https://esempio.org/api/countries/{country}/verification"}
    assert scheduler.verification_plan(today, creds) == ("cdse", {"from": "2018-07-01", "to": "2026-12-01"})
    assert scheduler.verification_plan(today, {**creds, **url})[0] == "cdse"          # in proprio, se si può
    assert scheduler.verification_plan(today, url)[0] == "bundle"
    assert scheduler.verification_plan(today, {"CDSE_CLIENT_ID": "a"}) == ("nessuna", None)


def test_scheduled_run_passes_verification_period(tmp_path, monkeypatch):
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    seen = {}

    def fake(countries, out, osm, restart, verify=None, no2_layer=False):
        seen["verify"], seen["no2"] = verify, no2_layer
        return {"countries_done": 1, "failed": []}

    entry = scheduler.once(["IT"], tmp_path, None, runner=fake, env={"DC_MONITOR_VERIFICATION_URL": "https://x/{country}"},
                           now=lambda: datetime(2026, 12, 1, 3, 0, tzinfo=UTC))
    assert seen["verify"] == {"from": "2018-07-01", "to": "2026-12-01"} and entry["verification"] == "bundle"
    assert seen["no2"] is False                       # senza credenziali niente immagini NO2: si usano quelle che ci sono
    entry = scheduler.once(["IT"], tmp_path, None, runner=fake, env={})
    assert seen["verify"] is None and entry["verification"] == "nessuna"
    scheduler.once(["IT"], tmp_path, None, runner=fake, env={"CDSE_CLIENT_ID": "a", "CDSE_CLIENT_SECRET": "b"})
    assert seen["no2"] is True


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


def test_series_are_not_downloaded_twice_and_only_missing_months_are_asked(tmp_path):
    """Registro per mese (issue #56): la seconda volta nessuna richiesta; il mese dopo solo i mesi nuovi e quelli da rileggere."""
    cache, calls = verify.FileCache(tmp_path), []

    def get(a, b):
        calls.append((a, b))
        return [{"month": m, "ndvi": 0.2} for m in verify.months_between(a, b) if m != "2020-02"]   # febbraio nuvoloso

    first = verify.cached_series(cache, "w1", "ndvi", "2020-01-01", "2020-07-01", get, today="2026-12-22")
    assert [m["month"] for m in first] == ["2020-01", "2020-03", "2020-04", "2020-05", "2020-06"]
    assert first[0]["read_at"] == "2026-12-22"
    assert calls == [("2020-01-01", "2020-07-01")]
    verify.cached_series(cache, "w1", "ndvi", "2020-01-01", "2020-07-01", get, today="2026-12-22")
    assert len(calls) == 1                                       # febbraio vuoto è già stato chiesto: non si richiede
    verify.cached_series(cache, "w1", "ndvi", "2020-01-01", "2020-09-01", get, today="2026-12-22")
    assert calls[-1] == ("2020-07-01", "2020-09-01")             # solo i due mesi nuovi
    calls.clear()
    verify.cached_series(cache, "w1", "ndvi", "2026-09-01", "2026-12-01", get, today="2026-11-20")
    verify.cached_series(cache, "w1", "ndvi", "2026-09-01", "2026-12-01", get, today="2026-11-28")
    assert calls == [("2026-09-01", "2026-12-01")]               # stesso mese: nessuna rilettura
    verify.cached_series(cache, "w1", "ndvi", "2026-09-01", "2027-01-01", get, today="2026-12-01")
    assert calls[-1] == ("2026-10-01", "2027-01-01")             # il mese dopo: ottobre e novembre si rileggono, dicembre è nuovo
    verify.cached_series(None, "w1", "ndvi", "2020-01-01", "2020-07-01", get)       # senza registro: sempre
    assert calls[-1] == ("2020-01-01", "2020-07-01")


def test_offline_uses_only_the_register(tmp_path):
    cache = verify.FileCache(tmp_path)
    cache.put_months("w1", "ndvi", ["2020-01", "2020-02"], [{"month": "2020-01", "ndvi": 0.3}], "2026-12-22")

    def get(a, b):
        raise AssertionError("in modalità senza credenziali non si chiede nulla al servizio")

    assert verify.cached_series(cache, "w1", "ndvi", "2019-01-01", "2026-12-01", get, offline=True) == [{"month": "2020-01", "ndvi": 0.3}]


def test_month_helpers():
    assert verify.months_between("2018-07-01", "2018-10-01") == ["2018-07", "2018-08", "2018-09"]
    assert verify.months_between("2018-07-01", "2018-09-15") == ["2018-07", "2018-08", "2018-09"]
    assert verify.missing_ranges(["2024-01", "2024-02", "2024-03", "2024-05"], {"2024-02": "2026-12-01"}, None) == [
        ("2024-01-01", "2024-02-01"), ("2024-03-01", "2024-04-01"), ("2024-05-01", "2024-06-01")]
    read = {"2024-11": "2024-12-02", "2024-12": "2024-12-02"}
    assert verify.missing_ranges(["2024-11", "2024-12"], read, "2024-12", "2024-12-20") == []          # letti questo mese
    assert verify.missing_ranges(["2024-11", "2024-12"], read, "2024-12", "2025-01-02") == [("2024-12-01", "2025-01-01")]
    assert verify.refresh_from_month("2026-12-22", 2) == "2026-11"
    assert verify.refresh_from_month("2026-01-05", 3) == "2025-11"
    # esecuzione mensile del giorno 1: novembre, letto il 1° dicembre appena chiuso, si rilegge il 1° gennaio
    since = verify.refresh_from_month("2027-01-01", VERIFY_UPDATE["refresh_months"])
    assert verify.missing_ranges(["2026-11"], {"2026-11": "2026-12-01"}, since, "2027-01-01") == [("2026-11-01", "2026-12-01")]


def test_rerequested_empty_month_drops_old_value(tmp_path):
    cache = verify.FileCache(tmp_path)
    cache.put_months("w1", "no2", ["2026-11"], [{"month": "2026-11", "no2_mol_m2": 1e-4, "days": 2}], "2026-12-01")
    cache.put_months("w1", "no2", ["2026-11"], [], "2027-01-01")
    assert cache.get_months("w1", "no2") == ({"2026-11": "2027-01-01"}, {})


@pytest.fixture
def files_api(tmp_path, monkeypatch):
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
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
    assert [r["version"] for r in query(db_url, "SELECT version FROM schema_migrations")] == ["001_schema", "002_observation_month",
                                                                                         "003_no2_area", "004_job"]


@needs_db
def test_series_cache_in_database(db_url):
    """Stesso comportamento della cache su disco; i campi accessori di NDVI non vanno persi."""
    with store.Store(db_url) as st:
        assert st.get_months("w1", "no2") == ({}, {})
        no2 = [{"month": "2020-01", "no2_mol_m2": 4e-5, "background_mol_m2": 3e-5, "days": 12, "read_at": "2026-12-22"}]
        st.put_months("w1", "no2", ["2020-01", "2020-02"], no2, "2026-12-22")
        assert st.get_months("w1", "no2") == ({"2020-01": "2026-12-22", "2020-02": "2026-12-22"}, {"2020-01": no2[0]})
        ndvi = [{"month": "2020-01", "ndvi": 0.2, "valid_fraction": 0.006}]
        st.put_months("w1", "ndvi", ["2020-01"], ndvi)
        # NO2 dell'aria attorno al sito (issue #82): il vincolo della migrazione 003 accetta il nuovo tipo
        area = [{"month": "2026-01", "no2_mol_m2": 1.1e-4, "days": 14, "read_at": "2026-12-23"}]
        st.put_months("w1", "no2_area", ["2026-01"], area, "2026-12-23")
        assert st.get_months("w1", "no2_area") == ({"2026-01": "2026-12-23"}, {"2026-01": area[0]})
        assert st.get_months("w1", "ndvi")[1]["2020-01"]["valid_fraction"] == 0.006
        st.put_months("w1", "no2", ["2020-01"], [], "2027-01-02")   # rilettura senza dati: il valore vecchio sparisce
        assert st.get_months("w1", "no2") == ({"2020-01": "2027-01-02", "2020-02": "2026-12-22"}, {})


@needs_db
def test_scheduled_run_is_logged(db_url, tmp_path, monkeypatch):
    monkeypatch.setenv("DC_MONITOR_DATABASE_URL", db_url)
    def fake(countries, out, osm, restart, verify=None, no2_layer=False):
        return {"countries_done": 1, "failed": [{"country": "DE", "message": "x"}]}
    entry = scheduler.once(["IT", "DE"], tmp_path, None, runner=fake, env={})
    assert entry["outcome"] == "parziale" and "DE" in entry["message"]
    rows = query(db_url, "SELECT outcome, countries, finished_at FROM run_log ORDER BY id DESC LIMIT 1")
    assert rows[0]["outcome"] == "parziale" and list(rows[0]["countries"]) == ["IT", "DE"] and rows[0]["finished_at"]
    assert json.loads((tmp_path / "run_log.jsonl").read_text().splitlines()[-1])["outcome"] == "parziale"
