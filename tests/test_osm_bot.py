import json
import xml.etree.ElementTree as ET

import pytest

from pipeline import osm_bot, worker


def feature(**props):
    p = {"id": "n1", "kind": "point", "name": "", "operator": "", **props}
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [9.0, 45.0]}, "properties": p}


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


def test_login_exchanges_the_code_for_a_token():
    said, sent = [], {}

    def post(url, data=None, headers=None, timeout=None):
        sent.update(url=url, **data)
        return type("R", (), {"status_code": 200, "json": lambda self: {"access_token": "tok"}})()

    env = {osm_bot.CLIENT_ID_ENV: "id", osm_bot.CLIENT_SECRET_ENV: "s3"}
    assert osm_bot.login(env, lambda _: " abc ", said.append, post) == "tok"
    assert sent["url"] == "https://www.openstreetmap.org/oauth2/token" and sent["code"] == "abc"
    assert "scope=write_api" in said[0] and "s3" not in "".join(said)
    assert "tok" not in "".join(said)


def test_login_can_be_postponed():
    env = {osm_bot.CLIENT_ID_ENV: "id", osm_bot.CLIENT_SECRET_ENV: "s3"}
    with pytest.raises(SystemExit, match="rimandata"):
        osm_bot.login(env, lambda _: "\n", lambda _: None, None)


def test_login_needs_client_credentials():
    with pytest.raises(SystemExit):
        osm_bot.login({}, lambda _: "x", lambda _: None, None)
