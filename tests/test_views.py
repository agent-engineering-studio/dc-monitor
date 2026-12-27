"""Immagini prima e dopo i lavori (issue #185): quali siti, quali giorni, che cosa resta quando il servizio non risponde."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
import requests

from pipeline import publish, views
from pipeline.config import VIEWS

ROOT = Path(__file__).parent.parent
RING = [{"lat": 45.0 + a, "lon": 9.0 + b} for a, b in ((-1e-3, -1e-3), (-1e-3, 1e-3), (1e-3, 1e-3), (1e-3, -1e-3), (-1e-3, -1e-3))]


def feat(i="w1", since="2023-11", m2=5000.0, lon=9.0):
    return {"geometry": {"coordinates": [lon, 45.0]},
            "properties": {"id": i, "footprint_m2": m2, "verification": {"status": "coerente", "building": {"built_since": since}}}}


def day(d, mean=1.0, empty=0):
    return {"interval": {"from": f"{d}T00:00:00Z"},
            "outputs": {"clear": {"bands": {"B0": {"stats": {"mean": mean, "sampleCount": 2500, "noDataCount": empty}}}}}}


class Service:
    """Risponde con un giorno sereno il 20 settembre dell'anno chiesto."""

    def __init__(self, png=views.PNG + b"x"):
        self.years, self.days, self.png = [], [], png

    def ask(self, body):
        self.years.append(int(body["aggregation"]["timeRange"]["from"][:4]))
        return {"data": [day(f"{self.years[-1]}-09-20")]}

    def draw(self, body):
        self.days.append(body["input"]["data"][0]["dataFilter"]["timeRange"]["from"][:10])
        return self.png

    def run(self, features, out, previous=None, today="2026-12-27"):
        return views.attach("IT", features, {"w1": [RING]}, "t", previous, out, today, self.ask, self.draw, lambda m: None)


def test_only_sites_with_a_visible_change():
    data = json.loads((ROOT / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    chosen = {f["properties"]["id"] for f in data if views.eligible(f["properties"])}
    seen = {f["properties"]["id"] for f in data if views.built_since(f["properties"])}
    assert "w945724439" in chosen and chosen <= seen and not chosen & {"w919169883", "w1115952168"}
    assert not views.eligible(feat(m2=1499.0)["properties"]) and views.eligible(feat(m2=1500.0)["properties"])
    assert not views.eligible({"footprint_m2": 9000.0}) and not views.eligible(feat(since=None)["properties"])


@pytest.mark.parametrize("since,today,years", [
    ("2023-11", "2026-12-27", (2023, 2026)), ("2023-10", "2026-12-27", (2023, 2026)),
    ("2023-09", "2026-12-27", (2022, 2026)), ("2023-05", "2026-10-01", (2022, 2026)),
    ("2023-11", "2026-09-30", (2023, 2025)),
    ("2026-04", "2026-12-27", (2025, 2026)), ("2026-05", "2026-12-27", None), ("2025-11", "2026-08-01", None)])
def test_seasons_before_the_works_and_last_complete(since, today, years):
    assert views.seasons(since, today) == years


def test_the_day_is_recent_clear_and_whole():
    ok = [day("2026-06-01"), day("2026-07-01", VIEWS["min_clear"]), day("2026-08-01", 0.97), day("2026-09-01", 1.0, empty=1)]
    assert views.best_day({"data": ok}) == "2026-07-01"
    assert views.best_day({"data": [day("2026-08-01", 0.5)]}) is None and views.best_day({"data": []}) is None
    for bad in ({}, {"data": [{"error": {"type": "x"}}]}):
        with pytest.raises(ValueError):
            views.best_day(bad)


def test_day_from_a_recorded_answer():
    d = json.loads((ROOT / "tests" / "fixtures" / "cdse_giorni_sereni_noviglio_2026-12-27.json").read_text(encoding="utf-8"))
    assert views.best_day(d) == "2026-09-29"
    stats = [x["outputs"]["clear"]["bands"]["B0"]["stats"] for x in d["data"]]
    assert any(float(s["mean"]) < VIEWS["min_clear"] for s in stats)           # la risposta ha anche giorni nuvolosi


def test_square_is_one_kilometre_and_the_outline_is_drawn_inside():
    box = views.square(9.0, 45.0)
    assert (box[2] - box[0]) * 0.7071 == pytest.approx(1000, abs=1) and box[3] - box[1] == pytest.approx(box[2] - box[0], abs=0.2)
    (ring,) = views.outline([RING], box)
    xs, ys = [q[0] for q in ring], [q[1] for q in ring]
    assert (min(xs) + max(xs)) / 2 == pytest.approx(500, abs=1) and (min(ys) + max(ys)) / 2 == pytest.approx(500, abs=1)
    assert max(ys) - min(ys) == pytest.approx(222, abs=2) and ring[0][1] > ring[2][1]     # il sud sta in basso
    r = views.image_request(box, "2026-09-27")
    assert (r["output"]["width"], r["output"]["height"]) == (100, 100) and "2026-09-27T23:59:59Z" in json.dumps(r)


def test_images_are_kept_until_a_new_season(tmp_path):
    s, f = Service(), feat()
    assert s.run([f], tmp_path) == {"performed": True, "sites": 1, "read": 2, "kept": 0, "failed": 0}
    assert s.years == [2023, 2026] and publish.view_files("IT", [f]) == ["views/IT_w1_2023-09-20.png", "views/IT_w1_2026-09-20.png"]
    prev = {"features": [f]}
    again = feat()
    assert s.run([again], tmp_path, prev, "2027-09-30")["kept"] == 2 and len(s.years) == 2 and again == f
    later = feat()
    assert s.run([later], tmp_path, prev, "2027-10-01") == {"performed": True, "sites": 1, "read": 1, "kept": 1, "failed": 0}
    assert s.years[2:] == [2027] and later["properties"]["views"]["before"] == f["properties"]["views"]["before"]
    s.run([feat(lon=9.001)], tmp_path, prev)                              # il sito si è spostato: si rilegge tutto
    assert s.years[3:] == [2023, 2026]


def test_a_failure_keeps_the_previous_image_and_never_stops_the_run(tmp_path):
    s, f = Service(), feat()
    s.run([f], tmp_path)
    s.ask = lambda body: (_ for _ in ()).throw(requests.HTTPError("503"))
    later = feat()
    r = s.run([later], tmp_path, {"features": [f]}, "2027-12-01")
    assert r["failed"] == 1 and later["properties"]["views"]["after"]["day"] == "2026-09-20"
    new = feat()
    assert not s.run([new], tmp_path / "vuota")["performed"] and new["properties"]["views"]["before"] is None
    assert publish.view_files("IT", [new]) == [] and new["properties"]["verification"] == feat()["properties"]["verification"]


@pytest.mark.parametrize("first,then,lost", [("2023-11", "2021-08", "before"), ("2021-08", "2026-04", "after")])
def test_an_old_image_never_ends_on_the_wrong_side_of_the_works(tmp_path, first, then, lost):
    """Il mese dei lavori si ricalcola: se si sposta e il servizio è fermo, un'immagine di «prima» non può essere di dopo."""
    s, f = Service(), feat(since=first)
    s.run([f], tmp_path, today="2025-12-01")
    s.ask = lambda body: (_ for _ in ()).throw(requests.HTTPError("503"))
    moved = feat(since=then)
    s.run([moved], tmp_path, {"features": [f]})
    v = moved["properties"]["views"]
    assert v[lost] is None and publish.view_files("IT", [moved]) == []


def test_no_clear_day_wrong_answers_and_a_stopped_service(tmp_path):
    s, f = Service(), feat()
    s.ask = lambda body: {"data": [day("2026-08-01", 0.4)]}
    assert s.run([f], tmp_path)["failed"] == 2 and s.days == []
    for png in (b"<html>", views.PNG + b"x" * VIEWS["max_bytes"]):
        assert Service(png).run([feat()], tmp_path)["failed"] == 2
    assert not (tmp_path / "views").exists()
    calls = []

    def down(body):
        calls.append(1)
        raise requests.ConnectionError("fermo")
    s.ask = down
    assert s.run([feat(f"w{i}") for i in range(5)], tmp_path)["failed"] == 10 and len(calls) == VIEWS["max_failures"]


# ---------- API e pagina ----------

def test_api_serves_only_the_image_of_a_site_and_a_day(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main as api_main
    Service().run([feat()], tmp_path)
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/it/sites/w1/views/2023-09-20.png")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content == views.PNG + b"x"
        assert c.get("/api/countries/IT/sites/w1/views/2023-09-21.png").status_code == 404
        for bad in ("w1/views/..%2F..%2Fsummary_IT.png", "../views/2023-09-20.png", "w1/views/2023-9-20.png"):
            assert c.get(f"/api/countries/IT/sites/{bad}").status_code in (404, 422)


def pair(p):
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    script = "import(process.argv[1]).then((m) => console.log(JSON.stringify(m.pair(JSON.parse(process.argv[2])))));"
    out = subprocess.run([exe, "--input-type=module", "-e", script, (ROOT / "web" / "views.js").as_uri(), json.dumps(p)],  # noqa: S603
                         capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


def test_the_card_shows_both_images_or_says_they_are_missing():
    a, b = {"day": "2023-09-28"}, {"day": "2026-09-27"}
    assert pair({}) is None and pair({"views": None}) is None
    assert pair({"views": {"before": a, "after": None}}) == pair({"views": {"before": None, "after": b}}) == {"missing": True}
    assert pair({"views": {"before": a, "after": b, "outline": [[[1, 2]]]}}) == {
        "before": "2023-09-28", "after": "2026-09-27", "outline": [[[1, 2]]], "years": "2023, 2026"}


@pytest.mark.parametrize("lang,surface,emits,credit,nothing", [
    ("it", "mostrano la superficie", "né quanto emette", "Contiene dati Copernicus Sentinel modificati [{years}]",
     "non dice nulla sull'edificio"),
    ("en", "show the surface", "or how much it emits", "Contains modified Copernicus Sentinel data [{years}]",
     "says nothing about the building")])
def test_the_texts_say_what_the_images_are_not(lang, surface, emits, credit, nothing):
    d = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    assert surface in d["views.note"] and emits in d["views.note"] and "OpenStreetMap" in d["views.note"]
    assert credit in d["views.credit"] and nothing in d["views.missing"]
    assert all("{day}" in d[f"views.{k}"] for k in ("before", "after", "alt.before", "alt.after"))


def test_the_page_asks_our_api_for_the_images():
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    block = js[js.index("function viewsBlock"):js.index("async function fillObservations")]
    assert 'img.src = api("/api/countries/"' in block and "innerHTML" not in block
    assert '"/views/"' in block and "views.credit" in block and "views.note" in block
