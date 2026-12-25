"""Regione, provincia e comune dei siti (issue #113): risposta vera di Overpass del 25/12/2026, ridotta ai tag usati."""
import json
from pathlib import Path

import pytest

from pipeline import osm, places

ANSWER = json.loads((Path(__file__).parent / "fixtures" / "overpass_luoghi_2026-12-25.json").read_text(encoding="utf-8"))


def feat(i, lon=9.0, lat=45.0, **p):
    return {"geometry": {"coordinates": [lon, lat]}, "properties": {"id": i, **p}}


@pytest.mark.parametrize("country, point, region, municipality", [
    ("IT", "n6697593261", ("Lazio", "IT-62"), ("Roma", "058091")),
    ("IT", "aosta", ("Valle d'Aosta / Vallée d'Aoste", "IT-23"), ("Aosta / Aoste", "007003")),      # senza provincia
    ("FR", "parigi", ("Île-de-France", "FR-IDF"), ("Paris", "75056")),
    ("DE", "berlino", ("Berlin", "DE-BE"), ("Berlin", "DE-BE")),                                    # città e regione
    ("DE", "monaco", ("Bayern", "DE-BY"), ("München", "09162000")),
    ("ES", "madrid", ("Comunidad de Madrid", "ES-MD"), ("Madrid", "28079")),
    ("NL", "amsterdam", ("Noord-Holland", "NL-NH"), ("Amsterdam", None)),
])
def test_one_rule_for_every_country(country, point, region, municipality):
    p = places.parse(ANSWER, country)[point]
    assert (p["region"]["name"], p["region"]["code"]) == region
    assert (p["municipality"]["name"], p["municipality"]["code"]) == municipality


def test_a_country_without_a_regional_level_keeps_the_county():
    p = places.parse(ANSWER, "IE")["dublino"]
    assert p["region"] is None and p["province"]["name"] == "County Dublin" and p["municipality"]["name"] == "South Dublin"
    assert places.parse(ANSWER, "GB")["londra"]["region"]["name"] == "England"


def test_points_at_sea_or_abroad_have_no_place():
    it = places.parse(ANSWER, "IT")
    assert set(it) & {"mare", "parigi", "berlino", "monaco", "madrid", "londra", "dublino", "amsterdam"} == set()


def test_attach_asks_in_batches_and_leaves_the_estimate_alone(monkeypatch):
    monkeypatch.setitem(places.PLACES, "batch", 2)
    asked = []
    fs = [feat("n6697593261", tco2_y=1), feat("bolzano"), feat("mare")]
    r = places.attach(fs, "IT", fetch=lambda q: asked.append(q) or ANSWER)
    assert len(asked) == 2 and 'make sito id="mare"' in asked[1] and "is_in(45.000000,9.000000)" in asked[0]
    assert r == {"performed": True, "read": 3, "kept": 0, "failed": 0, "missing": 1}
    assert fs[0]["properties"]["tco2_y"] == 1 and fs[2]["properties"]["place"] is None


def test_without_answer_previous_places_stay_only_for_sites_that_did_not_move():
    def down(q):
        raise osm.OverpassError("HTTP 504")
    before = {"features": [feat("a", place={"region": None}), feat("b", place={"region": None})]}
    fs, said = [feat("a"), feat("b", lon=9.1), feat("c")], []
    r = places.attach(fs, "IT", before, fetch=down, log=said.append)
    assert [f["properties"]["place"] for f in fs] == [{"region": None}, None, None]
    assert (r["kept"], r["failed"], r["missing"]) == (1, 3, 2) and "HTTP 504" in said[0]


def _files(folder, ids):
    for name, body in (("sites_IT.geojson", {"generated_at": "x", "features": [feat(i, tco2_y=1) for i in ids]}),
                       ("summary_IT.json", {"generated_at": "x", "sites": len(ids)})):
        (folder / name).write_text(json.dumps(body), encoding="utf-8")


def test_places_are_added_to_computed_files_and_nothing_else_changes(tmp_path):
    _files(tmp_path, ["n6697593261", "mare"])
    places.update_files("IT", tmp_path, fetch=lambda q: ANSWER)
    sites, summary = (json.loads((tmp_path / n).read_text(encoding="utf-8")) for n in ("sites_IT.geojson", "summary_IT.json"))
    found = [f["properties"].pop("place") for f in sites["features"]]
    assert found[0]["municipality"]["name"] == "Roma" and found[1] is None
    assert sites == {"generated_at": "x", "features": [feat(i, tco2_y=1) for i in ("n6697593261", "mare")]}
    assert summary.pop("places")["missing"] == 1 and summary == {"generated_at": "x", "sites": 2}


def test_a_failed_reading_leaves_the_computed_files_alone(tmp_path):
    _files(tmp_path, ["n6697593261"])
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")}

    def down(q):
        raise osm.OverpassError("giù")
    for fetch in (down, lambda q: {"elements": []}):
        with pytest.raises(SystemExit):
            places.update_files("IT", tmp_path, fetch=fetch, log=lambda m: None)
        assert {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")} == before
