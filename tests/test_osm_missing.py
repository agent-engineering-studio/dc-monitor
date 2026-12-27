import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from pipeline import osm, osm_bot, osm_missing, worker

ROOT = Path(__file__).resolve().parent.parent
SITES = json.loads((ROOT / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]


def feature(**props):
    p = {"id": "n1", "kind": "point", "name": "", "operator": "", "levels": None,
         "osm_url": "https://www.openstreetmap.org/node/1", **props}
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [9.0, 45.0]}, "properties": p}


def square(i, lat, lon, half=0.0001, **tags):
    ring = [(-1, -1), (-1, 1), (1, 1), (1, -1), (-1, -1)]
    return {"type": "way", "id": i, "tags": {"building": "yes", **tags},
            "geometry": [{"lat": lat + a * half, "lon": lon + b * half} for a, b in ring]}


def test_missing_items():
    assert osm_missing.missing(feature()["properties"]) == ["outline", "name", "operator"]
    built = feature(kind="building", name="A", operator="B")["properties"]
    assert osm_missing.missing(built) == ["levels"]
    assert osm_missing.missing({**built, "levels": 2.0}) == []


def test_candidates_containing_first_then_near_and_far_ones_left_out():
    elements = [square(2, 45.0004, 9.0), square(1, 45.0, 9.0), square(3, 45.01, 9.0),
                square(1, 45.0, 9.0)]          # la stessa way arriva da is_in e da around
    got = osm_missing.pick(elements, 45.0, 9.0)
    assert [(c["osm_id"], c["contains"]) for c in got] == [("w1", True), ("w2", False)]
    assert got[1]["distance_m"] == pytest.approx(33, abs=2)


def test_candidates_not_read_is_not_none_found():
    def down(query):
        raise osm.OverpassError("giù")

    features = [feature()]
    assert osm_missing.attach(features, down) == {"performed": False}
    assert features[0]["properties"]["osm_candidates"] is None
    assert osm_missing.attach(features, lambda q: {"elements": []})["with_candidates"] == 0
    assert features[0]["properties"]["osm_candidates"] == []


def test_tasks_carry_no_cited_value():
    out = osm_missing.tasks([feature(cited={"operator": {"value": "ACME", "site_link": "certo"}})])
    assert out["features"][0]["properties"]["missing"] == "outline, name, operator"
    assert "ACME" not in json.dumps(out)


@pytest.mark.skipif(not shutil.which("node"), reason="serve Node")
def test_page_and_pipeline_agree_on_missing_items():
    script = ("import {osmMissing} from './web/gaps.js';"
              "const f=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "console.log(JSON.stringify(f.map(x=>osmMissing(x.properties))));")
    script = script.replace("require('fs')", "(await import('node:fs'))")
    r = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(SITES), cwd=ROOT,  # noqa: S603, S607
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout) == [osm_missing.missing(f["properties"]) for f in SITES]


# ---------- scrittura su OpenStreetMap ----------

def cited(value="ACME", link="certo", others=()):
    return {"operator": {"value": value, "site_link": link, "others": list(others), "source_url": "https://x.example/a"}}


def test_bot_plans_only_one_certain_operator_where_none_exists():
    features = [feature(cited=cited()), feature(id="n2", cited=cited(link="probabile")),
                feature(id="n3", cited=cited(others=[{"value": "B"}])), feature(id="n4", operator="C", cited=cited()),
                feature(id="n5")]
    assert [e["osm_id"] for e in osm_bot.plan(features)] == ["n1"]


def test_bot_is_off_without_token_or_discussion():
    assert osm_bot.settings({}) is None
    assert osm_bot.settings({osm_bot.TOKEN_ENV: "t"}) is None
    assert osm_bot.settings({osm_bot.DISCUSSION_ENV: "https://community.openstreetmap.org/t/x"}) is None


class FakeApi:
    def __init__(self, tags):
        self.calls, self.tags = [], tags

    def __call__(self, method, url, data=None, headers=None, timeout=None):
        self.calls.append((method, url, data, headers))
        tags = "".join(f'<tag k="{k}" v="{v}"/>' for k, v in self.tags.items())
        body = f'<osm><node id="1" version="3" lat="45.0" lon="9.0">{tags}</node></osm>'
        return type("R", (), {"status_code": 200, "content": body.encode(), "text": "77"})()


CFG = {"token": "t", "discussion": "https://community.openstreetmap.org/t/x", "api": "https://osm.example"}


def test_bot_writes_one_tag_and_keeps_the_rest():
    api = FakeApi({"telecom": "data_center", "name": "N"})
    out = osm_bot.apply(osm_bot.plan([feature(cited=cited())]), CFG, api)
    assert out["written"] == ["n1"] and out["changesets"] == ["77"] and not out["errors"]
    changeset = {t.get("k"): t.get("v") for t in ET.fromstring(api.calls[1][2]).iter("tag")}  # noqa: S314
    assert changeset["bot"] == "yes" and changeset["source"] == "https://x.example/a"
    assert changeset["discussion"] == CFG["discussion"]
    node = ET.fromstring(api.calls[2][2]).find("node")  # noqa: S314
    assert node.get("version") == "3" and node.get("changeset") == "77" and node.get("lat") == "45.0"
    assert {t.get("k"): t.get("v") for t in node} == {"telecom": "data_center", "name": "N", "operator": "ACME"}
    assert api.calls[3][1].endswith("/changeset/77/close")
    assert "Authorization" not in api.calls[0][3]


@pytest.mark.parametrize("tags", [{"telecom": "data_center", "operator": "X"},
                                  {"telecom": "data_center", "owner": "X"}, {"building": "yes"}])
def test_bot_never_overwrites_and_opens_no_empty_changeset(tags):
    api = FakeApi(tags)
    out = osm_bot.apply(osm_bot.plan([feature(cited=cited())]), CFG, api)
    assert out["skipped"] == ["n1"] and out["changesets"] == []
    assert [c[0] for c in api.calls] == ["GET"]


def test_bot_without_configuration_only_lists(tmp_path):
    (tmp_path / "sites_IT.geojson").write_text(json.dumps({"features": [feature(cited=cited())]}), encoding="utf-8")
    api = FakeApi({})
    out = osm_bot.run("IT", tmp_path, write=True, env={}, http=api)
    assert out["planned"] and not out["written"] and not out["enabled"] and not api.calls


def node_eval(script, data):
    r = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(data), cwd=ROOT,  # noqa: S603, S607
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="serve Node")
def test_blind_causes_and_edit_link():
    def site(kind, building, air):
        check = lambda reason: {"result": "non_verificabile", "reason": reason}     # noqa: E731
        return {"properties": {"kind": kind, "verification": {"building": check(building), "no2": check(air)}}}

    sites = [site("point", "sito mappato come punto", "potenza stimata sotto 20 MW: x"),
             site("building", "impronta sotto 1000 m²", "data di apertura non ricavabile"),
             site("building", "servizio Copernicus non disponibile", "servizio Copernicus non disponibile")]
    script = ("import {blindCauses, osmEditUrl} from './web/gaps.js';"
              "const f=JSON.parse((await import('node:fs')).readFileSync(0,'utf8'));"
              "console.log(JSON.stringify([blindCauses(f), osmEditUrl('https://www.openstreetmap.org/way/5'),"
              "osmEditUrl('javascript:alert(1)')]));")
    causes, edit, bad = node_eval(script, sites)
    assert causes == {"building": {"point": 1, "small": 1, "other": 1}, "air": {"power": 1, "months": 1, "other": 1}}
    assert edit == "https://www.openstreetmap.org/edit?way=5" and bad is None


# ---------- registro, errori e worker ----------

def test_item_completed_on_osm_disappears_at_the_next_run():
    before, after = feature(), feature(operator="ACME")
    assert "operator" in osm_missing.tasks([before])["features"][0]["properties"]["missing"]
    assert "operator" not in osm_missing.tasks([after])["features"][0]["properties"]["missing"]


def test_bot_never_writes_the_same_object_twice(tmp_path):
    (tmp_path / "sites_IT.geojson").write_text(json.dumps({"features": [feature(cited=cited())]}), encoding="utf-8")
    env = {osm_bot.TOKEN_ENV: "t", osm_bot.DISCUSSION_ENV: CFG["discussion"]}
    api = FakeApi({"telecom": "data_center"})          # anche se qualcuno ha poi tolto il gestore
    assert osm_bot.run("IT", tmp_path, True, env, api)["written"] == ["n1"]
    calls = len(api.calls)
    assert osm_bot.run("IT", tmp_path, True, env, api)["written"] == [] and len(api.calls) == calls


def test_bot_reports_a_refused_write(tmp_path):
    class Refusing(FakeApi):
        def __call__(self, method, url, **kw):
            r = super().__call__(method, url, **kw)
            if method == "PUT" and url.endswith("/node/1"):
                r.status_code = 409
            return r

    seen = []
    out = osm_bot.apply(osm_bot.plan([feature(cited=cited())]), CFG, Refusing({"telecom": "data_center"}), seen.append)
    assert out["written"] == [] and not seen and "409" in out["errors"][0]


@pytest.mark.parametrize("who,expected", [("pianificazione", True), ("mcp", False), ("persona", False)])
def test_only_scheduled_jobs_may_write(monkeypatch, tmp_path, who, expected):
    got = {}
    monkeypatch.setattr(worker, "run_country", lambda *a, **kw: got.update(kw) or ("ok", "", {}))
    worker.execute({"kind": "paese", "country": "IT", "requested_by": who}, tmp_path, None)
    assert got["write_osm"] is expected
