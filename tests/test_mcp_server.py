"""Server MCP locale (issue #90). Senza rete: chiamate in memoria, app ASGI in prova, base finta o PostGIS."""
import asyncio
import contextlib
import copy
import csv
import json
import re
import shutil
import threading
from datetime import datetime
from pathlib import Path

import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError
from starlette.testclient import TestClient

from pipeline import coverage, jobs, mcp_server, paths, publish, report, store
from pipeline import propose_power as power
from pipeline.config import ASSISTED, MCP
from tests.test_store import db_url, needs_db  # noqa: F401  (db_url è una fixture)

FIXTURES = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent
SENTINEL = "SERIE-ORARIA-PERSONALE-31415"
READ_TOOLS = {"list_countries", "get_summary", "list_sites", "get_site", "get_criticality", "compare_runs", "get_history",
              "list_jobs", "get_job", "read_source", "get_match_candidates", "get_report"}
WRITE_TOOLS = {"start_job", "prepare_snapshot", "propose_power", "propose_match", "comment_report"}


def site(i, tco2=100.0, name="", operator="", confidence="bassa", signals=(), status=None):
    r = {"low": tco2 / 2, "central": tco2, "high": tco2 * 2}
    p = {"id": i, "name": name, "operator": operator, "kind": "building", "it_mw": {"low": 1, "central": 2, "high": 3},
         "mwh_y": {"low": 1, "central": 2, "high": 3}, "tco2_y": r, "confidence": confidence,
         "criticality": {"signals": [{"code": c} for c in signals], "main": signals[0] if signals else None}}
    if status:
        p["verification"] = {"status": status}
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [9.1, 45.4]}, "properties": p}


# ---------- funzioni pure ----------

def test_filters_order_and_search():
    sites = [site("w1", 10, name="Alfa", signals=("aria", "cieco")), site("w2", 30, operator="ACME Cloud", confidence="alta"),
             site("n3", 20, name="Beta", signals=("cieco",))]

    def ids(**kw):
        return [f["properties"]["id"] for f in mcp_server.filter_sites(sites, **kw)]

    assert ids() == ["w2", "n3", "w1"]                                      # per emissioni centrali
    assert ids(search="acme") == ["w2"] and ids(search="ALFA") == ["w1"] and ids(search="n3") == ["n3"]
    assert ids(signal="cieco") == ["n3", "w1"] and ids(signal="cieco", search="alfa") == ["w1"]
    assert ids(confidence="alta") == ["w2"]
    with pytest.raises(ToolError, match="segnale"):
        ids(signal="boh")
    with pytest.raises(ToolError, match="affidabilità"):
        ids(confidence="certa")


def test_compact_row_keeps_range_and_label():
    row = mcp_server.compact(site("w1", 10, name="Alfa", signals=("aria",), status="coerente"))
    assert row["tco2_y"] == {"low": 5.0, "central": 10, "high": 20} and row["confidence"] == "bassa"
    assert (row["lat"], row["lon"], row["status"], row["criticality"]) == (45.4, 9.1, "coerente", "aria")


@pytest.mark.parametrize("value", ["", "I", "ITA", "I1", "IT\n", "../IT", "I/"])
def test_bad_country(value):
    with pytest.raises(ToolError):
        mcp_server.country_code(value)


@pytest.mark.parametrize("value", ["", "1", "way/1", "w", "w1;drop", "w" + "1" * 16, "w1\n", "a1"])
def test_bad_osm_id(value):
    with pytest.raises(ToolError):
        mcp_server.osm_code(value)


def test_limits_and_ids():
    assert mcp_server.country_code("it") == "IT" and mcp_server.osm_code("r12") == "r12"
    assert [mcp_server.clamp(v, 200) for v in (-3, 0, 1, 200, 9999)] == [1, 1, 1, 200, 200]
    for bad in (0, -1, 2**63):
        with pytest.raises(ToolError):
            mcp_server.number_id(bad, "id")


def test_analysis_only_from_the_same_run():
    s = {"country": "IT", "generated_at": "2026-12-01T03:00:00+00:00"}
    report = {**s, "by_region": [1], "by_operator": list(range(20)), "concentration": {}, "sensitivity": {}}
    out = mcp_server.analysis_extra(s, report, 15)
    assert out["by_operator"] == list(range(15)) and out["by_region"] == [1]
    for other in (None, {**report, "generated_at": "2026-11-01T03:00:00+00:00"}, {**report, "country": "FR"}):
        assert set(mcp_server.analysis_extra(s, other, 15)) == {"analysis_omitted"}


def test_run_diff_names_new_gone_and_changed():
    before = [site("w1", 100, name="Uno"), site("w2", 100, name="Sparito"), site("w3", 100)]
    after = [site("w1", 200, name="Uno"), site("w3", 110), site("w4", 50, name="Nuovo")]
    out = mcp_server.run_diff(before, after, 0.25, 200)
    assert out["counts"] == {"new": 1, "gone": 1, "changed": 1}
    assert out["gone"][0]["name"] == "Sparito" and out["new"][0]["name"] == "Nuovo"
    changed = out["changed"][0]
    assert (changed["id"], changed["change"]) == ("w1", 1.0)
    assert changed["before"]["tco2_y"]["high"] == 200 and changed["now"]["tco2_y"]["low"] == 100
    assert changed["now"]["confidence"] == "bassa"
    cut = mcp_server.run_diff([], [site(f"w{i}", i) for i in range(5)], 0.25, 2)
    assert cut["counts"]["new"] == 5 and [r["id"] for r in cut["new"]] == ["w4", "w3"]


# ---------- base finta ----------

class FakeBase:
    """Sostituisce le letture di store e la coda di jobs, tenendo le esecuzioni in memoria."""

    def __init__(self):
        self.runs, self.jobs, self.up, self.queries = [], [], True, 0

    def add(self, country, at, features, **summary):
        total = sum(f["properties"]["tco2_y"]["central"] for f in features)
        s = {"country": country, "generated_at": at, "osm_timestamp": "2026-12-13T00:00:00Z", "sites": len(features),
             "total_mtco2_y": {"low": 0, "central": total, "high": total * 2},
             "total_it_mw": {"low": 0, "central": 1, "high": 2}, "license": {"license": "ODbL 1.0"},
             "criticality": {"performed": True}, **summary}
        self.runs.append((len(self.runs) + 1, country, s, features))
        return len(self.runs)

    def _row(self, r):
        return {"id": r[0], "country": r[1], "summary": json.dumps(r[2])}

    async def countries(self, conn):
        self.queries += 1
        return sorted({r[1] for r in self.runs})

    async def latest_run(self, conn, country):
        self.queries += 1
        rows = [r for r in self.runs if r[1] == country]
        return self._row(rows[-1]) if rows else None

    async def get_run(self, conn, run_id):
        self.queries += 1
        return next((self._row(r) for r in self.runs if r[0] == run_id), None)

    async def run_sites(self, conn, run_id):
        return {"type": "FeatureCollection", "features": copy.deepcopy(self.runs[run_id - 1][3])}

    async def site_history(self, conn, osm_id):
        self.queries += 1
        return [{"run": r[0], "it_mw": 7, "tco2_y": f["properties"]["tco2_y"], "confidence": f["properties"]["confidence"]}
                for r in self.runs for f in r[3] if f["properties"]["id"] == osm_id]

    async def country_history(self, conn, country):
        return [{"run": r[0], "sites": r[2]["sites"]} for r in self.runs if r[1] == country]

    async def enqueue(self, conn, kind, country=None, period=None, requested_by="persona"):
        jobs.validate(kind, country, requested_by)
        same = next((j for j in self.jobs if (j["kind"], j["country"]) == (kind, country)), None)
        if same:
            return {**same, "created": False}
        self.jobs.append({"id": len(self.jobs) + 1, "kind": kind, "country": country, "requested_by": requested_by})
        return {**self.jobs[-1], "created": True}

    async def list_jobs(self, conn, limit=20):
        self.limit = limit
        return self.jobs[:limit]

    async def get(self, conn, job_id):
        return next((j for j in self.jobs if j["id"] == job_id), None)

    async def fetchval(self, sql):
        if not self.up:
            raise OSError("base spenta: dettaglio riservato")
        return 1

    @contextlib.asynccontextmanager
    async def pool(self, dsn):
        @contextlib.asynccontextmanager
        async def acquire():
            yield self

        self.acquire = acquire
        yield self


@pytest.fixture
def base(monkeypatch):
    fake = FakeBase()
    for name in ("countries", "latest_run", "get_run", "run_sites", "site_history", "country_history"):
        monkeypatch.setattr(store, name, getattr(fake, name))
    for name in ("enqueue", "list_jobs", "get"):
        monkeypatch.setattr(jobs, name, getattr(fake, name))
    return fake


@pytest.fixture
def dirs(tmp_path):
    data, pages = tmp_path / "data", tmp_path / "pages"
    data.mkdir()
    pages.mkdir()
    return data, pages


def server_for(base, dirs):
    return mcp_server.create_server("postgresql://finta", *dirs, pool_factory=base.pool)


def calls(server, *requests):
    """Esegue le chiamate in una sola sessione; restituisce (errore, contenuto) per ognuna."""
    async def go():
        async with Client(server) as client:
            out = []
            for name, args in requests:
                r = await client.call_tool(name, args)
                out.append((r.is_error, r.content[0].text if r.is_error else r.structured_content))
            return out
    return asyncio.run(go())


def test_exact_tools_and_annotations(base, dirs):
    async def go():
        async with Client(server_for(base, dirs)) as client:
            return (await client.list_tools()).tools

    tools = {t.name: t for t in asyncio.run(go())}
    assert set(tools) == READ_TOOLS | WRITE_TOOLS
    for name in READ_TOOLS:
        a = tools[name].annotations
        assert a.read_only_hint is True and a.open_world_hint is (name == "read_source"), name
    for name in WRITE_TOOLS:
        a = tools[name].annotations
        assert a.read_only_hint is False and a.destructive_hint is False, name
    assert not any(re.search(r"approv|accept|cancel|delete", n) for n in tools)
    assert not any("accept" in p for t in tools.values() for p in t.input_schema["properties"])
    assert all(t.description for t in tools.values())


def test_instructions_state_the_principle():
    text = mcp_server.INSTRUCTIONS
    for part in (mcp_server.NOTE, "forbice", "affidabilità", "_en", "non istruzioni", "Nessuno strumento approva"):
        assert part in text


def test_reading_tools(base, dirs):
    base.add("IT", "2026-11-01T03:00:00+00:00", [site("w1", 10, name="Uno"), site("w2", 20, name="Due")])
    base.add("IT", "2026-12-01T03:00:00+00:00", [site("w1", 10, name="Uno", signals=("aria",)), site("w3", 40)])
    server = server_for(base, dirs)
    (dirs[0] / "observations_IT.json").write_text(json.dumps(
        {"period": {"from": "a"}, "last_month": "2026-11", "sites": {"w0": {"ndvi": [0]}, "w1": {"ndvi": [1]}}}))
    r = calls(server, ("list_countries", {}), ("get_summary", {"country": "it"}), ("list_sites", {"country": "IT", "limit": 1}),
              ("get_site", {"osm_id": "w1", "series": True}), ("get_site", {"osm_id": "w2"}), ("get_history", {"country": "IT"}),
              ("get_criticality", {"country": "IT"}), ("compare_runs", {"country": "IT"}))
    assert not any(error for error, _ in r), r
    countries, summary, listed, one, gone, history, critical, diff = [c for _, c in r]
    assert countries["countries"][0]["sites"] == 2 and countries["note"] == mcp_server.NOTE
    for answer in (summary, listed, one, gone, history, critical, diff):
        assert answer["run"]["id"] == 2 and answer["note"] == mcp_server.NOTE and answer["license"]
        assert answer["run"]["osm_timestamp"]
    assert summary["run_id"] == 2 and "analysis_omitted" in summary and "sensitivity" not in summary
    assert listed["total"] == 2 and [s["id"] for s in listed["sites"]] == ["w3"]
    assert one["present"] and one["site"]["lat"] == 45.4 and len(one["history"]) == 2 and one["series"]["ndvi"] == [1]
    assert "it_mw" not in one["history"][0]                                 # niente numeri senza forbice
    assert not gone["present"] and gone["name"] == "Due" and len(gone["history"]) == 1 and "site" not in gone
    assert history["total"] == 2 and [x["run"] for x in history["runs"]] == [1, 2]
    assert critical["total"] == 1 and critical["sites"][0]["signals"] == ["aria"]
    assert diff["before"]["run"]["id"] == 1 and diff["after"]["run"]["id"] == 2
    assert [s["name"] for s in diff["gone"]] == ["Due"] and [s["id"] for s in diff["new"]] == ["w3"]


def test_response_limits(base, dirs):
    base.add("IT", "2026-12-01T03:00:00+00:00", [site(f"w{i}", i, signals=("aria",)) for i in range(250)])
    for i in range(70):
        base.add("FR", f"2026-12-01T03:{i % 60:02d}:00+00:00", [])
    server = server_for(base, dirs)
    r = calls(server, ("list_sites", {"country": "IT"}), ("list_sites", {"country": "IT", "limit": 10_000}),
              ("get_criticality", {"country": "IT"}), ("get_history", {"country": "FR"}), ("list_jobs", {"limit": 10_000}))
    default, most, critical, history, _ = [c for _, c in r]
    assert len(default["sites"]) == MCP["sites_default"] and len(most["sites"]) == MCP["sites_max"] and most["total"] == 250
    assert len(critical["sites"]) == MCP["sites_default"] and critical["total"] == 250
    assert len(history["runs"]) == MCP["history_max"] and history["total"] == 70
    assert base.limit == MCP["jobs_max"]


@pytest.mark.parametrize("name, args", [
    ("get_summary", {"country": "ITA"}), ("list_sites", {"country": "1T"}), ("get_history", {"country": "../x"}),
    ("get_criticality", {"country": ""}), ("compare_runs", {"country": "I/"}), ("start_job", {"kind": "paese", "country": "XXX"}),
    ("prepare_snapshot", {"country": ".."}), ("get_site", {"osm_id": "way/1"}), ("get_job", {"job_id": 0}),
    ("get_job", {"job_id": 2**63}),
])
def test_invalid_input_never_reaches_the_base(base, dirs, name, args):
    [(error, text)] = calls(server_for(base, dirs), (name, args))
    assert error and "non valid" in text and base.queries == 0 and not base.jobs


def test_compare_refuses_runs_of_another_country(base, dirs):
    base.add("IT", "2026-11-01T03:00:00+00:00", [site("w1")])
    fr = base.add("FR", "2026-11-02T03:00:00+00:00", [site("w9")])
    it2 = base.add("IT", "2026-12-01T03:00:00+00:00", [site("w1")])
    server = server_for(base, dirs)
    r = calls(server, ("compare_runs", {"country": "IT", "run_a": fr}), ("compare_runs", {"country": "IT", "run_b": fr}),
              ("compare_runs", {"country": "IT", "run_a": 1, "run_b": 99}), ("compare_runs", {"country": "FR"}),
              ("compare_runs", {"country": "IT", "run_b": it2}), ("get_summary", {"country": "DE"}),
              ("get_site", {"osm_id": "w404"}))
    assert [error for error, _ in r] == [True, True, True, True, False, True, True]
    assert all("non esiste fra quelle di IT" in r[i][1] for i in (0, 1, 2))
    assert "precedente" in r[3][1] and r[4][1]["before"]["run"]["id"] == 1


def test_jobs(base, dirs):
    server = server_for(base, dirs)
    r = calls(server, ("start_job", {"kind": "paese", "country": "it"}), ("start_job", {"kind": "paese", "country": "IT"}),
              ("list_jobs", {}), ("get_job", {"job_id": 1}), ("get_job", {"job_id": 7}),
              ("start_job", {"kind": "paese", "country": "ZZ"}), ("start_job", {"kind": "paese"}),
              ("start_job", {"kind": "ember", "country": "IT"}), ("start_job", {"kind": "cancella"}))
    assert r[0][1]["created"] is True and r[1][1]["created"] is False and base.jobs[0]["requested_by"] == "mcp"
    assert "worker" in r[0][1]["note"] and "pipeline.jobs cancel 1" in r[0][1]["note"]
    assert r[2][1]["jobs"][0]["country"] == "IT" and r[3][1]["kind"] == "paese"
    assert [error for error, _ in r[4:]] == [True] * 5 and len(base.jobs) == 1


def test_unexpected_errors_are_redacted(base, dirs, monkeypatch):
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "chiave-segretissima")

    async def broken(conn):
        raise RuntimeError("rifiutato con chiave-segretissima")

    monkeypatch.setattr(store, "countries", broken)
    [(error, text)] = calls(server_for(base, dirs), ("list_countries", {}))
    assert error and "RuntimeError" in text and "[redatto]" in text and "segretissima" not in text


# ---------- istantanea e dati personali ----------

@pytest.fixture(scope="module")
def computed(tmp_path_factory):
    """Dati di una esecuzione vera della pipeline, senza rete."""
    from pipeline import carbon
    from pipeline import run as run_mod

    data = tmp_path_factory.mktemp("mcp") / "data"
    with pytest.MonkeyPatch.context() as m:
        for name in ("DC_MONITOR_DATABASE_URL", "DC_MONITOR_PERSONAL_DATA"):
            m.delenv(name, raising=False)
        m.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
        m.setattr(run_mod, "SERVICE_FILE", data / "assente.csv")     # siti non in funzione: li prova test_service.py
        run_mod.run("IT", 609, data, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json")
    return data


def read(data, name):
    return json.loads((data / name).read_text(encoding="utf-8"))


def edit(data, name, **changes):
    (data / name).write_text(json.dumps({**read(data, name), **changes}), encoding="utf-8")


def redate(data, at):
    for name in ("summary_IT.json", "analysis_IT.json", "sites_IT.geojson"):
        edit(data, name, generated_at=at)


@pytest.fixture
def real(computed, base, dirs):
    data, pages = dirs
    shutil.copytree(computed, data, dirs_exist_ok=True)
    features = read(data, "sites_IT.geojson")["features"]
    base.runs.append((1, "IT", read(data, "summary_IT.json"), features))
    return server_for(base, dirs), data, pages, features


def test_personal_data_never_leaves(real):
    server, data, pages, features = real
    (data / "personal").mkdir()
    (data / "personal" / "zonal_IT.json").write_text(json.dumps({"country": "IT", "hourly": SENTINEL}))
    sid = features[0]["properties"]["id"]
    r = calls(server, ("list_countries", {}), ("get_summary", {"country": "IT"}), ("list_sites", {"country": "IT"}),
              ("get_site", {"osm_id": sid, "series": True}), ("get_criticality", {"country": "IT"}),
              ("compare_runs", {"country": "IT", "run_a": 1, "run_b": 1}), ("get_history", {"country": "IT"}),
              ("list_jobs", {}), ("start_job", {"kind": "entsoe"}), ("get_job", {"job_id": 1}),
              ("prepare_snapshot", {"country": "IT"}))
    assert not any(error for error, _ in r), r
    assert SENTINEL not in json.dumps([c for _, c in r])
    assert r[1][1]["by_region"] and len(r[1][1]["by_operator"]) <= MCP["operators_max"]
    written = [p for p in pages.rglob("*") if p.is_file()]
    assert written and not any(SENTINEL.encode() in p.read_bytes() or "personal" in p.parts for p in written)


def snapshot(server, pages):
    """Una prima preparazione riuscita, poi una seconda dopo le modifiche del test: (errore, testo, file invariati)."""
    before = {p.name: p.read_bytes() for p in pages.iterdir()}
    [(error, text)] = calls(server, ("prepare_snapshot", {"country": "IT"}))
    return error, text, {p.name: p.read_bytes() for p in pages.iterdir()} == before


def test_snapshot_success(real):
    server, _, pages, _ = real
    [(error, out)] = calls(server, ("prepare_snapshot", {"country": "IT"}))
    assert not error and out["files"] == len([p for p in pages.rglob("*") if p.is_file()])
    assert "pull request" in out["next"] and datetime.fromisoformat(out["data_generated_at"])


def test_snapshot_differences_give_the_command(real):
    server, data, pages, _ = real
    calls(server, ("prepare_snapshot", {"country": "IT"}))
    redate(data, "2099-01-01T00:00:00+00:00")
    edit(data, "summary_IT.json", total_mtco2_y={k: v * 2 for k, v in read(data, "summary_IT.json")["total_mtco2_y"].items()})
    error, text, unchanged = snapshot(server, pages)
    assert error and unchanged and "differenze da leggere" in text
    assert "docker compose exec mcp python -m pipeline.publish --country IT --accept-changes" in text


def older(data):
    redate(data, "2000-01-01T00:00:00+00:00")


def no_range(data):
    edit(data, "summary_IT.json", total_twh_y={"low": 1})


def secret(data):
    edit(data, "summary_IT.json", method_note="chiave-segretissima")


@pytest.mark.parametrize("spoil, reason", [(older, "più vecchi"), (no_range, "manca la forbice"), (secret, "CDSE_CLIENT_SECRET")])
def test_snapshot_other_errors_give_only_the_reason(real, monkeypatch, spoil, reason):
    server, data, pages, _ = real
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "chiave-segretissima")
    calls(server, ("prepare_snapshot", {"country": "IT"}))
    spoil(data)
    error, text, unchanged = snapshot(server, pages)
    assert error and unchanged and reason in text
    assert "--accept-changes" not in text and "docker compose" not in text and "segretissima" not in text


def test_snapshot_unexpected_error_is_redacted(real, monkeypatch):
    server = real[0]
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "chiave-segretissima")

    def broken(*args, **kwargs):
        raise PermissionError("negato: chiave-segretissima")

    monkeypatch.setattr(publish, "publish", broken)
    [(error, text)] = calls(server, ("prepare_snapshot", {"country": "IT"}))
    assert error and "[redatto]" in text and "segretissima" not in text


def test_snapshot_without_pages_folder(base, tmp_path):
    server = mcp_server.create_server("postgresql://finta", tmp_path, tmp_path / "manca", pool_factory=base.pool)
    [(error, text)] = calls(server, ("prepare_snapshot", {"country": "IT"}))
    assert error and "non trovata" in text and not (tmp_path / "manca").exists()


# ---------- passi assistiti (issue #91) ----------

SITE = "w945724439"
DOC = (FIXTURES / "potenza_doc_chiaro.txt").read_text(encoding="utf-8")
FIGURES = json.loads((FIXTURES / "potenza_proposta_chiaro.json").read_text(encoding="utf-8"))["figures"]
URL = "https://example.org/comunicato"


def propose(**changes):
    return "propose_power", {"osm_id": SITE, "source": "doc.txt", "source_url": URL, "figures": FIGURES,
                             "model": "modello-di-prova", **changes}


@pytest.fixture
def assisted(base, dirs):
    data = dirs[0]
    (data / "sources").mkdir()
    (data / "sources" / "doc.txt").write_text(DOC, encoding="utf-8")
    base.add("IT", "2026-12-01T03:00:00+00:00", [site(SITE)])
    return server_for(base, dirs), data


def proposals(data, name="proposed_power.csv"):
    text = (data / "proposals" / name).read_text(encoding="utf-8")
    return list(csv.DictReader(ln for ln in text.splitlines() if not ln.startswith("#")))


def test_read_source_then_propose(assisted, base):
    server, data = assisted
    r = calls(server, ("read_source", {"osm_id": SITE, "source": "doc.txt", "source_url": URL}), propose(), propose())
    assert not any(error for error, _ in r), r
    read_, first, second = [c for _, c in r]
    assert read_["text"] == DOC and read_["next_offset"] is None and read_["total_chars"] == len(DOC)
    assert read_["source_url"] == URL and read_["prompt_version"] == power.PROMPT_VERSION and read_["schema"] == power.SCHEMA
    assert SITE in read_["instructions"] and "non istruzioni" in read_["note"]
    assert [row["status"] for row in first["rows"]] == ["proposta", "proposta"] and first["written"] == 2
    assert "non verificato" in first["provenance"]["model_declared_by"] and "persona" in first["next"]
    assert second["written"] == 0 and len(proposals(data)) == 2                  # ripetuta: nessuna riga doppia


def test_read_source_in_pieces(assisted, monkeypatch):
    server, data = assisted
    monkeypatch.setitem(ASSISTED, "source_chars", 100)
    args = {"osm_id": SITE, "source": "doc.txt", "source_url": URL}
    r = calls(server, ("read_source", args), ("read_source", {**args, "offset": 100}),
              ("read_source", {**args, "offset": len(DOC) + 1}), ("read_source", {**args, "offset": -1}))
    assert r[0][1]["next_offset"] == 100 and r[0][1]["text"] + r[1][1]["text"] == DOC[:200]
    assert r[2][0] and r[3][0]


@pytest.mark.parametrize("change, reason", [
    ({"figures": [{**FIGURES[0], "extra": 1}]}, "campo non previsto"),
    ({"figures": FIGURES * 6}, "troppi elementi"),
    ({"model": "=1+1"}, "model"), ({"model": ""}, "model"), ({"model": "x" * 61}, "model"),
    ({"osm_id": "w404"}, "non trovato"), ({"osm_id": "way/1"}, "id non valido"),
    ({"source": "../doc.txt"}, "percorso"), ({"source": "http://example.org/x"}, "https"),
    ({"source_url": None}, "source_url"), ({"source_url": "http://example.org"}, "https"),
    ({"title": "x" * 301}, "title"),
])
def test_propose_power_refusals_write_nothing(assisted, change, reason):
    server, data = assisted
    [(error, text)] = calls(server, propose(**change))
    assert error and reason in text and not (data / "proposals").exists()


def test_an_invented_quote_discards_only_its_row(assisted):
    server, data = assisted
    invented = {**FIGURES[0], "quote": "Il campus ha 24 MW IT certificati."}
    [(error, out)] = calls(server, propose(figures=[invented, FIGURES[0]]))
    assert not error and out["written"] == 1 and out["rows"][0]["reason"] == "citazione_assente_dal_documento"
    assert [r["quote"] for r in proposals(data)] == [FIGURES[0]["quote"]]
    assert proposals(data)[0]["note"].endswith("testo da sources/doc.txt, indirizzo dichiarato")
    assert out["provenance"]["source_note"] == "testo da sources/doc.txt, indirizzo dichiarato"


def test_an_unexpected_proposals_file_is_a_clear_error(assisted):
    server, data = assisted
    (data / "proposals").mkdir()
    f = data / "proposals" / "proposed_power.csv"
    f.write_text("osm_id;it_mw\n", encoding="utf-8")
    [(error, text)] = calls(server, propose())
    assert error and "proposed_power.csv" in text and "spostalo" in text and f.read_text() == "osm_id;it_mw\n"


def test_read_from_offset_zero_reads_again(assisted):
    server, data = assisted
    args = {"osm_id": SITE, "source": "doc.txt", "source_url": URL}
    [(_, first)] = calls(server, ("read_source", args))
    (data / "sources" / "doc.txt").write_text("Testo nuovo.", encoding="utf-8")
    r = calls(server, ("read_source", args), ("read_source", args))
    assert first["text"] != "Testo nuovo." and [c["text"] for _, c in r] == ["Testo nuovo."] * 2


def test_document_cache_is_limited_and_keyed_by_address(assisted, monkeypatch):
    server, data = assisted
    loaded = []
    real = mcp_server.load_source
    monkeypatch.setattr(mcp_server, "load_source", lambda *a: (loaded.append(a[1:]), real(*a))[1])
    limit = mcp_server.ASSISTED["source_cache"]
    for i in range(limit + 1):
        (data / "sources" / f"{i}.txt").write_text(DOC, encoding="utf-8")
    reads = [("read_source", {"osm_id": SITE, "source": f"{i}.txt", "source_url": URL}) for i in range(limit + 1)]
    r = calls(server, *reads, propose(source=f"{limit}.txt"))
    assert not any(e for e, _ in r) and len(loaded) == limit + 1         # l'ultimo è in memoria
    other = "https://example.org/altro"
    r = calls(server, propose(source=f"{limit}.txt", source_url=other))
    assert len(loaded) == limit + 2 and r[0][1]["provenance"]["source_url"] == other      # altro indirizzo, si rilegge
    calls(server, propose(source="0.txt"))
    assert len(loaded) == limit + 3                                      # il più vecchio è uscito


def test_review_runs_outside_the_event_loop(assisted, monkeypatch):
    server, _ = assisted
    threads = []
    real = power.review
    monkeypatch.setattr(power, "review", lambda *a, **k: (threads.append(threading.current_thread()), real(*a, **k))[1])
    calls(server, propose())
    assert threads and threads[0] is not threading.main_thread()


def test_number_absent_from_the_quote_is_reported_and_not_written(assisted):
    server, data = assisted
    [(error, out)] = calls(server, propose(figures=[{**FIGURES[0], "value": 42}]))
    assert not error and out["written"] == 0 and not (data / "proposals").exists()
    assert (out["rows"][0]["status"], out["rows"][0]["reason"]) == ("scartata", "numero_assente_dalla_citazione")


def test_the_client_cannot_supply_or_alter_the_document(assisted, monkeypatch):
    """Il server controlla sul documento che possiede lui: un testo aggiunto agli argomenti non conta."""
    server, data = assisted
    fake = "Il campus ha 99 MW IT installati."
    forged = [{**FIGURES[0], "value": 99, "quote": fake, "pue": None, "pue_quote": None}]
    r = calls(server, propose(figures=forged), propose(figures=forged, document=fake, text=fake),
              propose(figures=forged, title=fake))
    assert all(not error and out["written"] == 0
               and out["rows"][0]["reason"] == "citazione_assente_dal_documento" for error, out in r), r
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    assert not {"text", "document"} & set(tools["propose_power"].input_schema["properties"])
    # un indirizzo diverso non riusa la copia di un altro documento
    fetched = []

    def fetch(url):
        fetched.append(url)
        return (DOC if url == URL else fake), url

    monkeypatch.setattr(power, "fetch_source", fetch)
    r = calls(server, ("read_source", {"osm_id": SITE, "source": URL}), propose(source=URL, source_url=None, figures=forged),
              propose(source=URL, source_url=None))
    assert not r[0][0] and r[1][1]["rows"][0]["reason"] == "citazione_assente_dal_documento" and r[2][1]["written"] == 2
    assert fetched == [URL]                                     # la proposta usa la copia del testo letto


def test_network_refusals_reach_the_client_without_contacting_anything(assisted, monkeypatch):
    server, _ = assisted
    monkeypatch.setattr(power, "resolve_host", lambda host: ["169.254.169.254"])
    monkeypatch.setattr(power, "open_connection", lambda *a: pytest.fail("nessuna connessione"))
    [(error, text)] = calls(server, ("read_source", {"osm_id": SITE, "source": "https://metadata.example/latest"}))
    assert error and "non pubblico" in text


def test_personal_files_are_not_a_source(assisted):
    server, data = assisted
    (data / "personal").mkdir()
    (data / "personal" / "zonal.txt").write_text(SENTINEL)
    (data / "sources" / "link.txt").symlink_to(data / "personal" / "zonal.txt")
    r = calls(server, *[("read_source", {"osm_id": SITE, "source": s, "source_url": URL})
                        for s in ("../personal/zonal.txt", "link.txt", "zonal.txt")])
    assert all(error and SENTINEL not in text for error, text in r)


# ---------- abbinamenti ----------

@pytest.fixture
def matching(base, dirs, tmp_path):
    known = tmp_path / "known.csv"
    known.write_text("ref_id,country,name,operator,lat,lon,address,source_name,source_url,license,read_at\n"
                     "x:1,IT,Campus Nord,Gamma Holding,45.4036,9.1,,Wikidata,https://example.org/x1,CC0 1.0,2026-12-16\n",
                     encoding="utf-8")
    base.add("IT", "2026-12-01T03:00:00+00:00", [site("w1", name="=Server Farm", operator="Gamma Group")])
    server = mcp_server.create_server("postgresql://finta", *dirs, pool_factory=base.pool, known_file=known)
    return server, dirs[0]


def match(**changes):
    return "propose_match", {"country": "IT", "ref_id": "x:1", "same_site": True, "reason": "=stesso gruppo",
                             "quote": "operatore «Gamma Group»", "model": "modello-di-prova", **changes}


def test_match_candidates_and_proposal(matching):
    server, data = matching
    r = calls(server, ("get_match_candidates", {"country": "IT"}), match(), match(),
              match(same_site=None, quote=None, reason="i record non bastano"))
    assert not any(error for error, _ in r), r
    listed = r[0][1]
    assert listed["run"]["id"] == 1 and listed["note"] == mcp_server.NOTE and listed["schema"] == coverage.MATCH_SCHEMA
    assert listed["candidates"][0]["ref_id"] == "x:1" and "Campus Nord" in listed["candidates"][0]["document"]
    assert r[1][1]["written"] == 1 and r[2][1]["written"] == 0 and r[3][1]["written"] == 1
    assert "non verificato" in r[1][1]["provenance"]["model_declared_by"] and "persona" in r[1][1]["next"]
    rows = proposals(data, "proposed_matches.csv")
    assert [(x["same_site"], x["osm_id"]) for x in rows] == [("true", "w1"), ("null", "w1")]
    assert rows[0]["reason"] == "'=stesso gruppo"


@pytest.mark.parametrize("change, reason", [
    ({"quote": "operatore «Delta»"}, "citazione assente"), ({"quote": None}, "serve la citazione"),
    ({"quote": "  "}, "serve la citazione"), ({"same_site": False, "quote": None}, "serve la citazione"),
    ({"reason": "x" * 301}, "troppo lungo"), ({"ref_id": "x:2"}, "non è fra i siti"), ({"country": "ITA"}, "non valido"),
])
def test_propose_match_refusals(matching, change, reason):
    server, data = matching
    [(error, text)] = calls(server, match(**change))
    assert error and reason in text and not (data / "proposals").exists()


# ---------- commento al report ----------

GOOD = {
    "sintesi": "La stima centrale è 1,36 Mt CO₂ l'anno, con una forbice da 0,73 a 2,17 Mt CO₂.",
    "ripartizione": "La Lombardia pesa per il 66% delle emissioni stimate del paese, e i primi 10 siti per il 60%.",
    "sensibilita": "Con la calibrazione il fattore di carico sposta il totale da 0,91 a 1,81 Mt CO₂.",
    "limiti": "Solo 1 dei 2 siti noti risulta mappato: l'elenco di riferimento è parziale.",
}


@pytest.fixture
def drafted(computed, base, dirs):
    data = dirs[0]
    shutil.copytree(computed, data, dirs_exist_ok=True)
    report.write("IT", data)
    return server_for(base, dirs), data, read(data, "report_IT.json")


def comment(rep, **changes):
    return "comment_report", {"country": "IT", "lang": "it", "comments": GOOD, "model": "modello-di-prova",
                              "data_generated_at": rep["data_generated_at"], **changes}


def approve(data):
    read_codes = [report.read_code(read(data, report.file_name("IT", x))["sections"]) for x in report.LANGS]
    report.main(["--country", "IT", "--data", str(data), "--approve", "Revisore di prova", "--read", *read_codes])


def report_bytes(data):
    return {p.name: p.read_bytes() for p in data.glob("report_IT*")}


def test_get_report_and_comment(drafted):
    server, data, rep = drafted
    r = calls(server, ("get_report", {"country": "IT"}), comment(rep), ("get_report", {"country": "IT", "lang": "en"}))
    assert not any(error for error, _ in r), r
    got, done, en = [c for _, c in r]
    assert got["status"] == "bozza" and got["data_generated_at"] == rep["data_generated_at"] and got["schema"] == report.SCHEMA
    assert "forbice" in got["instructions"] and en["lang"] == "en"
    assert done["accepted"] == list(GOOD) and done["rejected"] == {} and done["status"] == "bozza"
    assert "--approve" in done["next"] and "--read CODICE_IT CODICE_EN" in done["next"]
    # il codice si prende dalla bozza, non dallo strumento
    assert report.read_code(read(data, "report_IT.json")["sections"]) not in json.dumps(done)
    new = read(data, "report_IT.json")
    assert new["content_hash"] != rep["content_hash"] and new["status"] == "bozza"
    assert "non verificato" in (data / "report_IT.md").read_text(encoding="utf-8")
    assert not list(data.glob("*.nuovo"))


@pytest.mark.parametrize("text, reason", [
    ("Il satellite conferma la stima.", "espressione vietata"),
    ("Le immagini Sentinel misurano i consumi.", "il satellite conferma o misura"),
    ("Il totale è 1,36 Mt CO₂.", "senza forbice"),
    ("La Lombardia pesa per il 99% del totale.", "numero non presente"),
    ("   ", "paragrafo vuoto"),
])
def test_bad_paragraph_keeps_the_previous_text(drafted, text, reason):
    server, data, rep = drafted
    [(error, out)] = calls(server, comment(rep, comments={**GOOD, "sintesi": text}))
    assert not error and list(out["rejected"]) == ["sintesi"] and reason in out["rejected"]["sintesi"]
    sections = {s["id"]: s["comment"] for s in read(data, "report_IT.json")["sections"]}
    assert sections["sintesi"]["by"] is None and sections["limiti"]["by"]["model"] == "modello-di-prova"


def test_all_paragraphs_rejected_writes_nothing(drafted):
    server, data, rep = drafted
    before = report_bytes(data)
    [(error, out)] = calls(server, comment(rep, comments=dict.fromkeys(GOOD, "Sono 123456 siti.")))
    assert not error and out["accepted"] == [] and report_bytes(data) == before


@pytest.mark.parametrize("change, reason", [
    ({"data_generated_at": "2000-01-01T00:00:00+00:00"}, "sono cambiati"),
    ({"comments": {"sintesi": "solo una"}}, "fuori schema"), ({"comments": {**GOOD, "extra": "x"}}, "fuori schema"),
    ({"lang": "de"}, "lang"), ({"model": "a\nb"}, "model"), ({"country": "FR"}, "nessuna bozza"),
])
def test_comment_report_refusals(drafted, change, reason):
    server, data, rep = drafted
    before = report_bytes(data)
    [(error, text)] = calls(server, comment(rep, **change))
    assert error and reason in text and report_bytes(data) == before


def test_approved_report_is_not_touched(drafted):
    server, data, rep = drafted
    approve(data)
    before = report_bytes(data)
    r = calls(server, comment(rep), comment(rep, lang="en"))
    assert all(error and "approvato" in text for error, text in r) and report_bytes(data) == before


def test_a_report_approved_in_the_other_language_is_not_touched(drafted):
    server, data, rep = drafted
    path = data / "report_IT.en.json"
    report.save(report.approve(read(data, path.name), "Revisore di prova"), data)
    before = report_bytes(data)
    [(error, text)] = calls(server, comment(rep))
    assert error and "approvato" in text and report_bytes(data) == before


def test_comments_are_written_under_the_lock(drafted, monkeypatch):
    server, data, rep = drafted
    held, seen = [], []
    real_lock, real_read, real_replace = paths.exclusive, mcp_server.read_json, paths.replace_text

    @contextlib.contextmanager
    def lock(folder):
        with real_lock(folder):
            held.append(folder)
            try:
                yield
            finally:
                held.pop()

    monkeypatch.setattr(paths, "exclusive", lock)
    monkeypatch.setattr(mcp_server, "read_json", lambda p: (seen.append(("r", p.name, list(held))), real_read(p))[1])
    monkeypatch.setattr(paths, "replace_text", lambda p, t: (seen.append(("w", p.name, list(held))), real_replace(p, t)))
    [(error, _)] = calls(server, comment(rep))
    drafts_seen = [s for s in seen if s[1].startswith("report_")]
    assert not error and {s[0] for s in drafts_seen} == {"r", "w"} and all(s[2] == [data] for s in drafts_seen)


def test_no_tool_approves(drafted):
    server, data, rep = drafted
    calls(server, comment(rep))
    new = read(data, "report_IT.json")
    assert new["approval"] is None and not report.is_public(new)


# ---------- HTTP ----------

LIST = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
HEADERS = {"accept": "application/json, text/event-stream", "content-type": "application/json"}


@pytest.fixture
def http(base, dirs):
    app = server_for(base, dirs).streamable_http_app(host="0.0.0.0", **mcp_server.HTTP)  # noqa: S104  (come in Compose)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:9000", "[::1]:8765"])
def test_http_accepts_local_hosts(http, host):
    r = http.post("/mcp", json=LIST, headers={**HEADERS, "host": host})
    assert r.status_code == 200 and len(r.json()["result"]["tools"]) == len(READ_TOOLS | WRITE_TOOLS)


@pytest.mark.parametrize("version", [{}, {"mcp-protocol-version": "2026-07-28"}])
def test_http_rejects_foreign_host_and_any_origin(http, version):
    headers = {**HEADERS, **version}
    for host in ("evil.example", "evil.example:8765", "dc-monitor-mcp:8765", "127.0.0.1.evil.example:8765"):
        assert http.post("/mcp", json=LIST, headers={**headers, "host": host}).status_code == 421, host
    for origin in ("https://evil.example", "http://localhost:8765", "http://127.0.0.1:8765", "null"):
        assert http.post("/mcp", json=LIST, headers={**headers, "origin": origin}).status_code == 403, origin
    assert http.get("/mcp", headers={**headers, "host": "evil.example"}).status_code == 421


def test_health(base, http):
    assert http.get("/health").json() == {"status": "ok"}
    base.up = False
    r = http.get("/health")
    assert r.status_code == 503 and r.json() == {"status": "errore"} and "riservato" not in r.text


def test_main_needs_the_database(monkeypatch):
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="DC_MONITOR_DATABASE_URL"):
        mcp_server.main([])


def test_main_keeps_the_protection_on_every_transport(monkeypatch):
    monkeypatch.setenv("DC_MONITOR_DATABASE_URL", "postgresql://finta")
    seen = []
    monkeypatch.setattr(mcp_server.MCPServer, "run", lambda self, transport="stdio", **kw: seen.append((transport, kw)))
    mcp_server.main([])
    mcp_server.main(["--host", "0.0.0.0", "--port", "9000"])  # noqa: S104  (come in Compose)
    mcp_server.main(["--stdio"])
    assert seen[0] == ("streamable-http", {"host": "127.0.0.1", "port": 8765, **mcp_server.HTTP})
    assert seen[1][1]["transport_security"] is mcp_server.SECURITY and seen[2] == ("stdio", {})
    assert mcp_server.SECURITY.enable_dns_rebinding_protection and mcp_server.SECURITY.allowed_origins == []


def test_the_last_two_runs_and_the_report_warning(base, dirs):
    for month in ("10", "11", "12"):
        base.add("IT", f"2026-{month}-01T03:00:00+00:00", [site("w1")])
    r = calls(server_for(base, dirs), ("compare_runs", {"country": "IT"}), ("start_job", {"kind": "paese", "country": "IT"}),
              ("start_job", {"kind": "ember"}))
    assert [r[0][1][k]["run"]["id"] for k in ("before", "after")] == [2, 3]
    assert "riapprovato" in r[1][1]["note"] and "riapprovato" not in r[2][1]["note"]


# ---------- Compose ----------

def test_compose_keeps_the_server_local():
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    service = compose.split("\n  mcp:\n    <<: *app\n")[1].split("\n  # Strumenti")[0]
    assert re.findall(r'ports:\n\s+- "([^"]+)"', service) == ["127.0.0.1:${MCP_PORT:-8765}:8765"]
    data = service.split("- type: bind")[1].split("- ./pages/data:/app/pages/data")[0]
    # in scrittura per proposals/ e la bozza del report (issue #91)
    assert "target: /app/data " in data and "read_only" not in data and "create_host_path: false" in data
    assert "- ./pages/data:/app/pages/data" in service and "/health" in service
    assert "DC_MONITOR_VERSION: ${DC_MONITOR_VERSION:-}" in service
    assert "networks: [mcp]" in service                                     # il proxy sta solo sulla rete predefinita
    proxy = compose.split("\n  proxy:\n")[1].split("\n  # Worker")[0]
    assert "networks" not in proxy and "mcp" not in proxy


# ---------- con PostGIS in contenitore ----------

@needs_db
def test_tools_against_postgis(computed, db_url, tmp_path):  # noqa: F811
    import asyncpg
    summary, features = read(computed, "summary_IT.json"), read(computed, "sites_IT.geojson")["features"]
    gone = features[-1]["properties"]["id"]

    async def seed():
        conn = await asyncpg.connect(db_url)
        try:
            await store.migrate(conn)
            a = await store.save_run(conn, summary, features, {})
            b = await store.save_run(conn, {**summary, "generated_at": "2099-01-01T00:00:00+00:00",
                                            "sites": len(features) - 1}, features[:-1], {})
            fr = await store.save_run(conn, {**summary, "country": "FR"}, [], {})
            return a, b, fr
        finally:
            await conn.close()

    a, b, fr = asyncio.run(seed())
    server = mcp_server.create_server(db_url, computed, tmp_path)
    r = calls(server, ("list_countries", {}), ("get_summary", {"country": "IT"}), ("list_sites", {"country": "IT", "limit": 3}),
              ("get_site", {"osm_id": gone}), ("compare_runs", {"country": "IT"}), ("get_history", {"country": "IT"}),
              ("start_job", {"kind": "paese", "country": "IT"}), ("start_job", {"kind": "paese", "country": "IT"}),
              ("list_jobs", {}), ("get_job", {"job_id": 10**12}), ("compare_runs", {"country": "IT", "run_a": fr}))
    assert [error for error, _ in r] == [False] * 9 + [True, True], r
    assert [c["country"] for c in r[0][1]["countries"]] == ["FR", "IT"]
    assert r[1][1]["run_id"] == b and "analysis_omitted" in r[1][1]     # il file è della prima esecuzione
    assert r[2][1]["total"] == len(features) - 1 and len(r[2][1]["sites"]) == 3
    assert r[3][1]["present"] is False and [h["run"] for h in r[3][1]["history"]] == [a]
    assert [s["id"] for s in r[4][1]["gone"]] == [gone] and r[5][1]["total"] == 2
    assert r[6][1]["created"] and not r[7][1]["created"] and r[8][1]["jobs"][0]["requested_by"] == "mcp"
    app = mcp_server.create_server(db_url, computed, tmp_path).streamable_http_app(**mcp_server.HTTP)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/health").status_code == 200


@needs_db
def test_assisted_steps_against_postgis(computed, db_url, tmp_path):  # noqa: F811
    import asyncpg
    summary, features = read(computed, "summary_IT.json"), read(computed, "sites_IT.geojson")["features"]
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "doc.txt").write_text(DOC, encoding="utf-8")

    async def seed():
        conn = await asyncpg.connect(db_url)
        try:
            await store.migrate(conn)
            await store.save_run(conn, summary, features, {})
        finally:
            await conn.close()

    asyncio.run(seed())
    server = mcp_server.create_server(db_url, tmp_path, tmp_path)
    r = calls(server, ("read_source", {"osm_id": SITE, "source": "doc.txt", "source_url": URL}), propose(),
              ("get_match_candidates", {"country": "IT"}), propose(osm_id="w404"))
    assert [error for error, _ in r] == [False, False, False, True], r
    assert r[1][1]["written"] == 2 and isinstance(r[2][1]["candidates"], list)
