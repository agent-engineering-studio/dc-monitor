"""Archivio PostGIS: esecuzioni, siti, stime, verifiche e serie satellitari, con lo storico (issue #10).

La stringa di connessione arriva solo dall'ambiente, nella variabile DC_MONITOR_DATABASE_URL: senza, la
pipeline e l'API lavorano sui file come prima. Accesso con asyncpg, senza ORM, sempre con interrogazioni
parametrizzate. Le migrazioni sono i file SQL in db/migrations, applicati in ordine e registrati.

La pipeline è sincrona: usa la facciata `Store`, che tiene un proprio ciclo di eventi. L'API è asincrona e
usa direttamente le funzioni `async`.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "db" / "migrations"
ENV = "DC_MONITOR_DATABASE_URL"
# Chiavi dei blocchi consultivi di sessione. Il worker ne ha una sua (pipeline/worker.py).
MIGRATE_LOCK_KEY = 890_001          # una migrazione alla volta: web e worker partono insieme
COUNTRY_LOCK_SPACE = 890_002        # con hashtext(paese): una pipeline alla volta per paese


def dsn_from_env(env: dict | None = None) -> str | None:
    v = (env if env is not None else os.environ).get(ENV, "").strip()
    return v or None


# ---------- migrazioni ----------

async def migrate(conn) -> list[str]:
    """Applica in ordine le migrazioni non ancora registrate. Ognuna in una transazione.

    Chi arriva mentre un altro sta migrando aspetta, poi trova il lavoro fatto.
    """
    await conn.execute("SELECT pg_advisory_lock($1)", MIGRATE_LOCK_KEY)
    try:
        return await _migrate(conn)
    finally:
        with contextlib.suppress(Exception):      # a connessione caduta il blocco è già libero
            await conn.execute("SELECT pg_advisory_unlock($1)", MIGRATE_LOCK_KEY)


async def _migrate(conn) -> list[str]:
    await conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                       "(version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
    done = {r["version"] for r in await conn.fetch("SELECT version FROM schema_migrations")}
    applied = []
    for f in sorted(MIGRATIONS.glob("*.sql")):
        if f.stem in done:
            continue
        async with conn.transaction():
            await conn.execute(f.read_text(encoding="utf-8"))
            await conn.execute("INSERT INTO schema_migrations (version) VALUES ($1)", f.stem)
        applied.append(f.stem)
    return applied


# ---------- scrittura di un'esecuzione ----------

def _footprint(rings: list) -> str | None:
    polys = [[[[p["lon"], p["lat"]] for p in r]] for r in rings if len(r) >= 4]
    return json.dumps({"type": "MultiPolygon", "coordinates": polys}) if polys else None


async def save_run(conn, summary: dict, features: list[dict], rings: dict[str, list]) -> int:
    """Scrive un'esecuzione completa in una transazione e restituisce l'id. `rings` dà l'impronta per sito."""
    v = summary.get("verification") or {}
    async with conn.transaction():
        run_id = await conn.fetchval(
            "INSERT INTO run (country, generated_at, assumptions, rules, sources, summary) "
            "VALUES ($1, $2, $3::jsonb, $4::jsonb, $5::jsonb, $6::jsonb) RETURNING id",
            summary["country"], datetime.fromisoformat(summary["generated_at"]), json.dumps(summary["assumptions"]),
            json.dumps(v.get("rules")) if v.get("rules") else None, json.dumps(summary["sources"]), json.dumps(summary))
        for f in features:
            p = f["properties"]
            lon, lat = f["geometry"]["coordinates"]
            await conn.execute(
                "INSERT INTO site (osm_id, country, kind, name, operator, footprint, centroid, first_seen, last_seen) "
                "VALUES ($1, $2, $3, $4, $5, ST_SetSRID(ST_GeomFromGeoJSON($6), 4326), ST_SetSRID(ST_MakePoint($7, $8), 4326), $9, $9) "
                "ON CONFLICT (osm_id) DO UPDATE SET kind = EXCLUDED.kind, name = EXCLUDED.name, operator = EXCLUDED.operator, "
                "footprint = EXCLUDED.footprint, centroid = EXCLUDED.centroid, last_seen = EXCLUDED.last_seen",
                p["id"], summary["country"], p["kind"], p.get("name") or "", p.get("operator") or "",
                _footprint(rings.get(p["id"], [])), lon, lat, run_id)
            await conn.execute(
                "INSERT INTO estimate VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13::jsonb)",
                run_id, p["id"], *(p["it_mw"][k] for k in ("low", "central", "high")),
                *(p["mwh_y"][k] for k in ("low", "central", "high")), *(p["tco2_y"][k] for k in ("low", "central", "high")),
                p["confidence"], json.dumps({**p, "_coords": [lon, lat]}))
            if p.get("verification"):
                vv = p["verification"]
                await conn.execute("INSERT INTO verification VALUES ($1, $2, $3, $4::jsonb, $5::jsonb, $6)",
                                   run_id, p["id"], vv["status"], json.dumps(vv["building"]), json.dumps(vv["no2"]), vv.get("note"))
    return run_id


# ---------- lettura per l'API ----------

async def latest_run(conn, country: str):
    return await conn.fetchrow("SELECT id, generated_at, summary FROM run WHERE country = $1 ORDER BY generated_at DESC, id DESC LIMIT 1",
                               country)


async def get_run(conn, run_id: int):
    """Un'esecuzione per id, con il suo paese: None se non esiste."""
    return await conn.fetchrow("SELECT id, country, generated_at, summary FROM run WHERE id = $1", run_id)


async def countries(conn) -> list[str]:
    return [r["country"] for r in await conn.fetch("SELECT DISTINCT country FROM run ORDER BY country")]


def _feature(row) -> dict:
    p = json.loads(row["properties"])
    lon, lat = p.pop("_coords")
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]}, "properties": p}


async def run_sites(conn, run_id: int) -> dict:
    rows = await conn.fetch("SELECT properties FROM estimate WHERE run_id = $1 ORDER BY tco2_central DESC, osm_id", run_id)
    return {"type": "FeatureCollection", "features": [_feature(r) for r in rows]}


async def sites_in_bbox(conn, west: float, south: float, east: float, north: float, limit: int = 5000) -> dict:
    """Siti dell'ultima esecuzione del loro paese che cadono nel riquadro: per la mappa mondiale."""
    rows = await conn.fetch(
        "WITH last AS (SELECT DISTINCT ON (country) id, country FROM run ORDER BY country, generated_at DESC, id DESC) "
        "SELECT e.properties FROM estimate e JOIN last ON e.run_id = last.id JOIN site s ON s.osm_id = e.osm_id "
        "WHERE s.centroid && ST_MakeEnvelope($1, $2, $3, $4, 4326) ORDER BY e.tco2_central DESC LIMIT $5",
        west, south, east, north, limit)
    return {"type": "FeatureCollection", "features": [_feature(r) for r in rows]}


async def site_history(conn, osm_id: str) -> list[dict]:
    rows = await conn.fetch(
        "SELECT r.id, r.generated_at, e.it_mw_central, e.tco2_low, e.tco2_central, e.tco2_high, e.confidence, v.status "
        "FROM estimate e JOIN run r ON r.id = e.run_id LEFT JOIN verification v ON v.run_id = e.run_id AND v.osm_id = e.osm_id "
        "WHERE e.osm_id = $1 ORDER BY r.generated_at, r.id", osm_id)
    return [{"run": r["id"], "generated_at": r["generated_at"].isoformat(), "it_mw": r["it_mw_central"],
             "tco2_y": {"low": r["tco2_low"], "central": r["tco2_central"], "high": r["tco2_high"]},
             "confidence": r["confidence"], "status": r["status"]} for r in rows]


async def country_history(conn, country: str) -> list[dict]:
    rows = await conn.fetch("SELECT id, generated_at, summary FROM run WHERE country = $1 ORDER BY generated_at, id", country)
    out = []
    for r in rows:
        s = json.loads(r["summary"])
        out.append({"run": r["id"], "generated_at": r["generated_at"].isoformat(), "sites": s["sites"],
                    "total_mtco2_y": s["total_mtco2_y"], "total_it_mw": s["total_it_mw"],
                    "by_status": (s.get("verification") or {}).get("by_status")})
    return out


# ---------- serie satellitari ----------

def _key(sensor: str) -> str:
    return "ndvi" if sensor == "ndvi" else "no2_mol_m2"


def _row_to_point(sensor: str, r) -> dict:
    # i campi accessori (quota di pixel validi, giorni validi, sfondo, data di lettura) stanno in extra per
    # entrambi i sensori: senza, i filtri di qualità di verify.Rules non avrebbero i dati per decidere
    return {"month": r["month"], _key(sensor): r["value"], **json.loads(r["extra"])}


async def get_months(conn, osm_id: str, sensor: str) -> tuple[dict[str, str], dict[str, dict]]:
    """Mesi già chiesti al servizio, con la data di lettura, e punti dei mesi con osservazioni (issue #56)."""
    asked = {r["month"]: r["fetched_at"].date().isoformat() for r in await conn.fetch(
        "SELECT month, fetched_at FROM observation_month WHERE osm_id = $1 AND sensor = $2", osm_id, sensor)}
    rows = await conn.fetch("SELECT month, value, extra FROM observation WHERE osm_id = $1 AND sensor = $2 ORDER BY month",
                            osm_id, sensor)
    return asked, {r["month"]: _row_to_point(sensor, r) for r in rows}


async def put_months(conn, osm_id: str, sensor: str, asked: list[str], points: list[dict], read_at: str | None = None) -> None:
    """Registra un tratto letto: i mesi chiesti senza dati perdono l'eventuale valore precedente."""
    key = _key(sensor)
    async with conn.transaction():
        await conn.execute("DELETE FROM observation WHERE osm_id = $1 AND sensor = $2 AND month = ANY($3::text[])",
                           osm_id, sensor, list(asked))
        for m in points:
            extra = {k: v for k, v in m.items() if k not in ("month", key)}
            await conn.execute("INSERT INTO observation VALUES ($1, $2, $3, $4, $5::jsonb) ON CONFLICT (osm_id, sensor, month) "
                               "DO UPDATE SET value = EXCLUDED.value, extra = EXCLUDED.extra",
                               osm_id, sensor, m["month"], m.get(key), json.dumps(extra))
        when = datetime.fromisoformat(read_at + "T00:00:00+00:00") if read_at else datetime.now(UTC)
        await conn.executemany("INSERT INTO observation_month (osm_id, sensor, month, fetched_at) VALUES ($1, $2, $3, $4) "
                               "ON CONFLICT (osm_id, sensor, month) DO UPDATE SET fetched_at = EXCLUDED.fetched_at",
                               [(osm_id, sensor, m, when) for m in asked])


# ---------- registro delle esecuzioni pianificate ----------

async def log_start(conn, countries_: list[str], started_at: datetime) -> int:
    return await conn.fetchval("INSERT INTO run_log (started_at, countries, outcome) VALUES ($1, $2, 'in corso') RETURNING id",
                               started_at, countries_)


async def log_end(conn, log_id: int, finished_at: datetime, outcome: str, message: str) -> None:
    await conn.execute("UPDATE run_log SET finished_at = $2, outcome = $3, message = $4 WHERE id = $1",
                       log_id, finished_at, outcome, message[:2000])


# ---------- una pipeline alla volta per paese ----------

async def lock_country(conn, country: str, log=print) -> None:
    """Blocco di sessione sul paese. Se un'altra pipeline lo sta elaborando, avvisa e aspetta."""
    if not await conn.fetchval("SELECT pg_try_advisory_lock($1, hashtext($2))", COUNTRY_LOCK_SPACE, country):
        log(f"{country}: un'altra pipeline sta elaborando questo paese, aspetto che finisca.")
        await conn.execute("SELECT pg_advisory_lock($1, hashtext($2))", COUNTRY_LOCK_SPACE, country)


async def unlock_country(conn, country: str) -> None:
    await conn.execute("SELECT pg_advisory_unlock($1, hashtext($2))", COUNTRY_LOCK_SPACE, country)


# ---------- facciata sincrona per la pipeline ----------

class Store:
    """Connessione per la pipeline sincrona. `with Store(dsn) as st: st.save_run(...)`."""

    def __init__(self, dsn: str):
        import asyncpg
        self.loop = asyncio.new_event_loop()
        self.conn = self.loop.run_until_complete(asyncpg.connect(dsn))
        self.loop.run_until_complete(migrate(self.conn))

    def _run(self, coro):
        return self.loop.run_until_complete(coro)

    def lock_country(self, country):
        return self._run(lock_country(self.conn, country))

    def unlock_country(self, country):
        return self._run(unlock_country(self.conn, country))

    def save_run(self, summary, features, rings):
        return self._run(save_run(self.conn, summary, features, rings))

    def previous_sites(self, country):
        """Siti e data dell'ultima esecuzione registrata per il paese, oppure (None, None)."""
        async def go():
            r = await latest_run(self.conn, country)
            return (await run_sites(self.conn, r["id"]), r["generated_at"].isoformat()) if r else (None, None)
        return self._run(go())

    def get_months(self, osm_id, sensor):
        return self._run(get_months(self.conn, osm_id, sensor))

    def put_months(self, osm_id, sensor, asked, points, read_at=None):
        return self._run(put_months(self.conn, osm_id, sensor, asked, points, read_at))

    def log_start(self, countries_, started_at):
        return self._run(log_start(self.conn, countries_, started_at))

    def log_end(self, log_id, finished_at, outcome, message):
        return self._run(log_end(self.conn, log_id, finished_at, outcome, message))

    def close(self):
        self._run(self.conn.close())
        self.loop.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
