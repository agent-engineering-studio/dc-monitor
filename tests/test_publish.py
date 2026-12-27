"""Istantanea pubblica (issue #85): elenco dei file ammessi, controlli, storico, manifesto."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pipeline import publish as pub
from pipeline import report as report_mod
from scripts import build_pages as bp

FIXTURES = Path(__file__).parent / "fixtures"
REPO = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def computed(tmp_path_factory):
    """Dati di una esecuzione vera della pipeline, senza rete."""
    from pipeline import carbon
    from pipeline import run as run_mod

    data = tmp_path_factory.mktemp("calcolo") / "data"
    with pytest.MonkeyPatch.context() as m:
        m.delenv("DC_MONITOR_DATABASE_URL", raising=False)
        m.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
        run_mod.run("IT", 609, data, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json")
    return data


@pytest.fixture
def data(computed, tmp_path):
    shutil.copytree(computed, tmp_path / "data")
    return tmp_path / "data"


def edit(path, change):
    d = json.loads(path.read_text(encoding="utf-8"))
    change(d)
    path.write_text(json.dumps(d), encoding="utf-8")


def redate(data, at):
    for n in ("summary_IT.json", "analysis_IT.json", "sites_IT.geojson"):
        edit(data / n, lambda d: d.update(generated_at=at))


def add_no2(data):
    (data / "no2").mkdir()
    (data / "no2" / "IT_2026-11.png").write_bytes(pub.PNG + b"x")
    (data / "no2_IT.json").write_text(json.dumps({"country": "IT", "months": [{"month": "2026-11", "read_at": "2026-12-02"}]}))


def names(dest):
    return {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}


def test_only_allowed_files_leave(data, tmp_path):
    add_no2(data)
    (data / "personal").mkdir()
    (data / "personal" / "zonal_IT.json").write_text("{}")
    (data / "verification_IT.json").write_text("{}")
    (data / "run_log.jsonl").write_text("{}")
    (data / "no2" / "IT_2020-01.png").write_bytes(pub.PNG)          # immagine vecchia, fuori dall'indice
    dest = tmp_path / "pub"
    pub.publish("IT", data, dest, env={})
    assert names(dest) == {"sites_IT.geojson", "summary_IT.json", "analysis_IT.json", "candidates_IT.json", "history_IT.json",
                           "osm_tasks_IT.geojson", "manifest_IT.json", "no2_IT.json", "no2/IT_2026-11.png"}
    assert pub.check_snapshot("IT", dest, env={}) == []


def add_views(data, body=pub.PNG + b"x", after="2026-09-27"):
    """Una coppia di immagini per il primo sito (issue #185), più una vecchia che nessun sito cita."""
    (data / "views").mkdir(exist_ok=True)
    sites = json.loads((data / "sites_IT.geojson").read_text(encoding="utf-8"))
    i = sites["features"][0]["properties"]["id"]
    for d in ("2023-09-28", "2025-09-20", after):
        (data / "views" / f"IT_{i}_{d}.png").write_bytes(body)
    edit(data / "sites_IT.geojson", lambda d: d["features"][0]["properties"].update(
        views={"outline": [], "before": {"day": "2023-09-28", "read_at": "x"}, "after": {"day": after, "read_at": "x"}}))
    return i


def test_images_of_the_sites_leave_and_old_ones_are_removed(data, tmp_path):
    dest = tmp_path / "pub"
    i = add_views(data)
    pub.publish("IT", data, dest, env={})
    assert {n for n in names(dest) if n.startswith("views/")} == {f"views/IT_{i}_2023-09-28.png", f"views/IT_{i}_2026-09-27.png"}
    assert pub.check_snapshot("IT", dest, env={}) == []
    add_views(data, after="2027-09-20")
    pub.publish("IT", data, dest, env={})
    assert {n for n in names(dest) if n.startswith("views/")} == {f"views/IT_{i}_2023-09-28.png", f"views/IT_{i}_2027-09-20.png"}


def test_a_heavy_or_missing_image_stops_the_snapshot(data, tmp_path):
    i = add_views(data, body=pub.PNG + b"x" * 60_000)
    with pytest.raises(SystemExit, match="oltre il massimo"):
        pub.publish("IT", data, tmp_path / "pub", env={})
    (data / "views" / f"IT_{i}_2026-09-27.png").unlink()
    with pytest.raises(SystemExit, match="che manca"):
        pub.publish("IT", data, tmp_path / "pub", env={})
    add_views(data)
    edit(data / "sites_IT.geojson", lambda d: d["features"][0]["properties"]["views"]["after"].update(day="../../.env"))
    with pytest.raises(SystemExit, match="nome non valido"):
        pub.publish("IT", data, tmp_path / "pub", env={})


@pytest.mark.parametrize("name", ["personal/zonal_IT.json", "verification_IT.json", "../.env", "no2/../personal/zonal_IT.json",
                                  "sites_FR.geojson", "report_IT.md"])
def test_owned_rejects_everything_else(name):
    assert not pub.owned(name, "IT")


def test_second_run_changes_nothing(data, tmp_path):
    dest = tmp_path / "pub"
    pub.publish("IT", data, dest, env={"DC_MONITOR_VERSION": "a"})
    before = {n: (dest / n).read_bytes() for n in names(dest)}
    pub.publish("IT", data, dest, env={"DC_MONITOR_VERSION": "b"})
    assert {n: (dest / n).read_bytes() for n in names(dest)} == before
    assert json.loads(before["manifest_IT.json"])["code_version"] == "a"


def test_missing_range_or_confidence_stops_and_writes_nothing(data, tmp_path):
    def spoil(d):
        del d["features"][0]["properties"]["tco2_y"]["high"]
        d["features"][1]["properties"]["confidence"] = None
    edit(data / "sites_IT.geojson", spoil)
    with pytest.raises(SystemExit) as e:
        pub.publish("IT", data, tmp_path / "pub", env={})
    assert "manca la forbice" in str(e.value) and "manca l'affidabilità" in str(e.value)
    assert not (tmp_path / "pub").exists()


@pytest.mark.parametrize("name", ["analysis_IT.json", "sites_IT.geojson"])
def test_files_of_different_runs_are_refused(data, tmp_path, name):
    edit(data / name, lambda d: d.update(generated_at="2020-01-01T00:00:00+00:00"))
    with pytest.raises(SystemExit, match="esecuzioni diverse"):
        pub.publish("IT", data, tmp_path / "pub", env={})


def test_secret_value_in_a_file_is_refused_without_printing_it(data, tmp_path):
    secret = "valore-di-prova" * 2
    edit(data / "summary_IT.json", lambda d: d.update(nota=f"token {secret}"))
    with pytest.raises(SystemExit) as e:
        pub.publish("IT", data, tmp_path / "pub", env={"ENTSOE_API_TOKEN": secret})
    assert "ENTSOE_API_TOKEN" in str(e.value) and secret not in str(e.value)


def test_large_change_needs_a_person(data, tmp_path):
    dest = tmp_path / "pub"
    pub.publish("IT", data, dest, env={})
    before = (dest / "summary_IT.json").read_bytes()
    redate(data, "2027-01-02T03:00:00+00:00")
    edit(data / "summary_IT.json", lambda d: d.update(total_mtco2_y={"low": 1, "central": 3.0, "high": 4}))
    with pytest.raises(SystemExit, match="--accept-changes"):
        pub.publish("IT", data, dest, env={})
    assert (dest / "summary_IT.json").read_bytes() == before
    assert pub.publish("IT", data, dest, accept_changes=True, env={})["changes"]


def snap(sites=100, total=1.0, verified=False, no2=False):
    return {"sites": sites, "total_mtco2_y": {"central": total}, "verification": {"performed": verified},
            "no2_layer": {"performed": no2}}


@pytest.mark.parametrize(("old", "new", "n"), [
    (None, snap(), 0), (snap(), snap(110, 1.15), 0), (snap(), snap(111), 1), (snap(), snap(89, 0.8), 2),
    (snap(verified=True, no2=True), snap(), 2), (snap(), snap(verified=True, no2=True), 0), (snap(0), snap(1), 1),
])
def test_change_errors(old, new, n):
    assert len(pub.change_errors(old, new)) == n


def test_older_data_never_replace_newer(data, tmp_path):
    dest = tmp_path / "pub"
    pub.publish("IT", data, dest, env={})
    redate(data, "2026-01-01T00:00:00+00:00")
    with pytest.raises(SystemExit, match="più vecchi"):
        pub.publish("IT", data, dest, accept_changes=True, env={})


def test_older_osm_data_never_replace_newer(data, tmp_path):
    """Un'esecuzione più recente può aver letto una copia di OSM più vecchia: accettare le differenze non basta."""
    dest = tmp_path / "pub"
    edit(data / "summary_IT.json", lambda d: d.update(osm_timestamp="2026-12-23T18:55:20Z"))
    pub.publish("IT", data, dest, env={})
    before = (dest / "summary_IT.json").read_bytes()
    edit(data / "summary_IT.json", lambda d: d.update(osm_timestamp="2026-07-28T02:16:18Z"))
    with pytest.raises(SystemExit, match="OpenStreetMap sono del 2026-07-28"):
        pub.publish("IT", data, dest, accept_changes=True, env={})
    assert (dest / "summary_IT.json").read_bytes() == before


@pytest.mark.parametrize("old, new, older", [
    ("2026-12-24T14:33:06Z", "2026-12-24T01:00:00Z", True),              # stesso giorno, copia di qualche ora prima
    ("2026-12-24T01:00:00Z", "2026-12-24T14:33:06Z", False),
    ("2026-12-24T01:00:00+02:00", "2026-12-23T23:30:00Z", False),        # conta l'istante, non il testo
    ("2026-12-24T14:33:06Z", "2026-12-24", False), ("2026-12-24", "2026-12-23T10:00:00Z", True),   # estratto: solo il giorno
    (None, "2026-12-24", False),
])
def test_osm_age_compares_the_whole_timestamp(old, new, older):
    assert bool(pub.osm_age_error({"osm_timestamp": old}, {"osm_timestamp": new})) is older


def test_history_grows_with_each_snapshot_and_reaches_the_static_map(data, tmp_path, monkeypatch):
    dest = tmp_path / "pub"
    pub.publish("IT", data, dest, env={})
    redate(data, "2027-01-02T03:00:00+00:00")
    pub.publish("IT", data, dest, env={})
    history = json.loads((dest / "history_IT.json").read_text())
    assert len(history["runs"]) == 2 and history["runs"][-1]["generated_at"].startswith("2027")
    site = next(iter(history["sites"]))

    out = tmp_path / "mappa"
    bp.build_map(dest, out)
    assert json.loads((out / "api/countries/IT/history.json").read_text()) == history["runs"]
    rows = json.loads((out / f"api/sites/{site}/history.json").read_text())
    assert len(rows) == 2 and set(rows[0]["tco2_y"]) == {"low", "central", "high"}

    from api import main as api_main
    monkeypatch.setattr(api_main, "DATA", dest)
    with TestClient(api_main.app) as c:
        assert c.get("/api/sites/n999/history").json()["detail"] == "Sito sconosciuto"
        assert c.get("/api/countries/FR/history").status_code == 404


def test_report_goes_out_with_the_data_unless_altered(data, tmp_path, monkeypatch):
    names_ = ("report_IT.json", "report_IT.en.json")
    dest = tmp_path / "pub"
    report_mod.main(["--country", "IT", "--data", str(data)])
    drafts = {n: (data / n).read_bytes() for n in names_}
    assert set(names_) <= set(pub.publish("IT", data, dest, env={})["files"])
    for n in names_:
        rep = json.loads((dest / n).read_text(encoding="utf-8"))
        assert rep["status"] == "pubblicato" and rep["approval"] is None and report_mod.is_public(rep)
        assert (data / n).read_bytes() == drafts[n]                 # nella cartella dei dati resta una bozza
    bp.build_map(dest, tmp_path / "mappa")
    assert (tmp_path / "mappa/api/countries/IT/report.en.json").is_file()

    def excluded(reason, **kw):
        res = pub.publish("IT", data, dest, env={}, **kw)
        assert any(reason in n for n in res["notes"]) and not any((dest / n).exists() for n in names_)
        for n, body in drafts.items():
            (data / n).write_bytes(body)
        pub.publish("IT", data, dest, env={})
        assert all((dest / n).exists() for n in names_)

    excluded("su richiesta", with_report=False)
    edit(data / "report_IT.json", lambda d: d["sections"][0].update(title="cambiato a mano"))
    excluded("modificato a mano")
    edit(data / "report_IT.en.json", lambda d: d.update(data_generated_at="2000-01-01T00:00:00+00:00"))
    excluded("altri dati")
    for change in ({"title": "Emissioni misurate"}, {"country": "FR"}, {"lang": "it"}):
        edit(data / "report_IT.en.json", lambda d, change=change: d.update(change))
        excluded("modificato a mano")
    (data / "report_IT.en.json").unlink()
    excluded("manca in una lingua")


def test_preparations_wait_for_each_other(data, tmp_path):
    """Riga di comando, server MCP HTTP e stdio sono processi diversi sulla stessa cartella."""
    import fcntl
    import os
    import threading
    dest = tmp_path / "pages"
    dest.mkdir()
    fd = os.open(dest, os.O_RDONLY)
    fcntl.flock(fd, fcntl.LOCK_EX)
    t = threading.Thread(target=pub.publish, args=("IT", data, dest), kwargs={"env": {}})
    t.start()
    t.join(0.3)
    assert t.is_alive() and not names(dest)
    os.close(fd)
    t.join(20)
    assert pub.check_snapshot("IT", dest, {}) == []


def test_static_map_skips_a_draft_report(data, tmp_path, monkeypatch):
    report_mod.main(["--country", "IT", "--data", str(data)])
    bp.build_map(data, tmp_path / "mappa")
    assert not (tmp_path / "mappa/api/countries/IT/report.json").exists()


def test_check_finds_altered_and_foreign_files(data, tmp_path):
    dest = tmp_path / "pub"
    pub.publish("IT", data, dest, env={})
    edit(dest / "summary_IT.json", lambda d: d.update(nota="x"))
    (dest / "verification_IT.json").write_text("{}")
    errs = "\n".join(pub.check_snapshot("IT", dest, env={}))
    assert "summary_IT.json: impronta diversa" in errs and "verification_IT.json: fuori dal manifesto" in errs


def test_snapshot_in_the_repository_is_in_order():
    """Ogni pull request dei dati passa da qui: la cartella pubblicata coincide con il suo manifesto."""
    assert pub.check_snapshot("IT", REPO / "pages" / "data", env={}) == []
