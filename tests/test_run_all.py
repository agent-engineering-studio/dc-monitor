"""Esecuzione su più paesi e riepilogo mondiale (issue #9). Estratti osmium sintetici, nessuna rete."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from pipeline import national, run_all
from pipeline.config import WORLD_REFERENCE

FIXTURES = Path(__file__).parent / "fixtures"
CI = {"IT": 284.78, "FR": 33.0, "ES": 120.0, "NL": 250.0, "PL": 660.0}


@pytest.fixture
def world(tmp_path, monkeypatch):
    from pipeline import carbon

    def ci(iso2, cache):
        if iso2 == "DE":
            raise RuntimeError("file del dataset rovinato")              # un paese che fallisce
        if iso2 == "IE":
            raise LookupError("Nessuna intensità carbonica disponibile per IRL")
        return CI[iso2], 2025
    monkeypatch.setattr(carbon, "carbon_intensity", ci)
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    osm_dir = tmp_path / "estratti"
    osm_dir.mkdir()
    for c in ("IT", "FR", "ES", "NL", "PL", "DE", "IE"):
        shutil.copy(FIXTURES / "osmium_sintetico.geojson", osm_dir / f"dc_{c}.geojson")
        (osm_dir / f"dc_{c}.date").write_text("2026-12-15")
    return tmp_path / "out", osm_dir


COUNTRIES = ["IT", "FR", "ES", "NL", "PL", "DE", "IE", "US", "SE"]


def test_five_countries_failures_and_skips_do_not_stop_the_run(world):
    out, osm_dir = world
    w = run_all.run_all(COUNTRIES, out, osm_dir, pause_s=0, log=lambda m: None)
    assert w["countries_done"] == 5 and all((out / f"summary_{c}.json").is_file() for c in ("IT", "FR", "ES", "NL", "PL"))
    assert [f["country"] for f in w["failed"]] == ["DE"] and "RuntimeError" in w["failed"][0]["message"]
    skipped = {s["country"]: s["message"] for s in w["skipped"]}
    assert set(skipped) == {"IE", "US", "SE"}
    assert "IRL" in skipped["IE"] and "zone di rete" in skipped["US"] and "dc_SE.geojson" in skipped["SE"]
    assert (w["countries_calibrated"], w["countries_uncalibrated"]) == (1, 4)          # solo IT ha un totale con fonte
    summaries = [json.loads((out / f"summary_{c}.json").read_text()) for c in ("IT", "FR", "ES", "NL", "PL")]
    for k in ("low", "central", "high"):
        assert w["total_twh_y"][k] == pytest.approx(sum(s["total_twh_y"][k] for s in summaries), abs=0.02)
        assert w["reference_share"][k] == pytest.approx(w["total_twh_y"][k] / WORLD_REFERENCE["twh"], abs=1e-4)
    assert w["reference"]["year"] == 2024 and w["reference"]["url"].startswith("https://www.iea.org/")
    assert [r["country"] for r in w["ranking"]][0] == "IT"
    sites = json.loads((out / "sites_WORLD.geojson").read_text())
    assert len(sites["features"]) == w["sites"] == 25
    assert set(sites["features"][0]["properties"]) == {*run_all.SLIM, "country", "status"}


def test_resume_skips_done_countries_and_retries_failed(world, monkeypatch):
    out, osm_dir = world
    run_all.run_all(COUNTRIES, out, osm_dir, pause_s=0, log=lambda m: None)
    calls = []
    from pipeline import run as run_mod
    real = run_mod.run

    def spy(country, *a, **kw):
        calls.append(country)
        return real(country, *a, **kw)
    w = run_all.run_all(COUNTRIES, out, osm_dir, pause_s=0, runner=spy, log=lambda m: None)
    assert calls == ["DE", "IE"] and w["countries_done"] == 5                  # i fatti non si ripetono
    calls.clear()
    run_all.run_all(["FR"], out, osm_dir, restart=True, pause_s=0, runner=spy, log=lambda m: None)
    assert calls == ["FR"]


def test_pause_between_live_overpass_countries(tmp_path):
    pauses = []
    fake = lambda c, mw, out, **kw: {"sites": 0, "total_mtco2_y": {"central": 0}, "national_it_mw_reference": None}  # noqa: E731
    run_all.run_all(["FR", "ES", "NL"], tmp_path, runner=fake, sleep=pauses.append, pause_s=60, log=lambda m: None)
    assert pauses == [60, 60]


def test_national_table_requires_a_source():
    t = national.parse("country,it_mw,year,value_kind,source_title,source_url,read_at,note\n"
                       "IT,609,2025,installata,Osservatorio,https://www.osservatori.net/,2026-12-12,\n"
                       "FR,500,2025,installata,Senza fonte,,2026-12-12,\nDE,,,,,,,nessun dato\n")
    assert national.reference_mw("IT", t) == 609 and national.reference_mw("FR", t) is None
    assert national.reference_mw("DE", t) is None and national.reference_mw("XX", t) is None
    assert national.reference_mw("IT") == 609                                  # il file del repository


def test_world_api(world, monkeypatch):
    out, osm_dir = world
    run_all.run_all(["IT", "FR"], out, osm_dir, pause_s=0, log=lambda m: None)
    monkeypatch.setattr(api_main, "DATA", out)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    with TestClient(api_main.app) as c:
        assert c.get("/api/world/summary").json()["countries_done"] == 2
        assert len(c.get("/api/world/sites").json()["features"]) == 10
        assert c.get("/api/countries").json() == ["FR", "IT"]                 # WORLD non è un paese


def test_invalid_country_codes_are_rejected():
    with pytest.raises(SystemExit):
        run_all.main(["--countries", "IT,fra,../x"])
