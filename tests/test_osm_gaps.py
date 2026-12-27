"""Che cosa manca su OpenStreetMap (issue #183): risposta Overpass vera del 27/12/2026, nessuna rete."""
import json
import re
from pathlib import Path

import pytest

from pipeline import osm, osm_gaps

ROOT = Path(__file__).resolve().parent.parent
ANSWER = json.loads((Path(__file__).parent / "fixtures" / "overpass_edifici_vicini_2026-12-27.json").read_text(encoding="utf-8"))
AVALON, ROMA, NONE = (9.066904, 45.480306), (12.469642, 41.832689), (13.787985, 43.196864)


def feat(i, xy=AVALON, kind="point", **p):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": list(xy)},
            "properties": {"id": i, "kind": kind, "name": "", "operator": "", "levels": None, **p}}


def test_point_inside_a_building_near_one_and_with_none():
    first, second = osm_gaps.candidates(ANSWER, *AVALON)
    assert first == {"osm_id": "w1103294282", "contains": True, "distance_m": 0, "area_m2": 8812, "levels": False}
    assert (second["contains"], second["distance_m"]) == (False, 49)
    (near,) = osm_gaps.candidates(ANSWER, *ROMA)
    assert (near["osm_id"], near["contains"], near["distance_m"]) == ("w905756204", False, 36)
    assert osm_gaps.candidates(ANSWER, *NONE) == []


def test_only_buildings_are_candidates():
    e = next(e for e in ANSWER["elements"] if e["id"] == 1103294282)
    for tags in ({"building": "no"}, {"landuse": "industrial"}):
        assert osm_gaps.candidates({"elements": [{**e, "tags": tags}]}, *AVALON) == []


def test_a_building_drawn_as_a_relation_is_a_candidate():
    raw = json.loads((ROOT / "tests/fixtures/overpass_relazioni_IT_2026-12-27.json").read_text(encoding="utf-8"))
    (c,) = osm_gaps.candidates(raw, 7.7245, 44.9759)
    assert (c["osm_id"], c["contains"], c["area_m2"]) == ("r14662947", True, 8992)


def test_missing_items_follow_the_kind_of_object():
    full = {"name": "A", "operator": "B", "levels": 2}
    assert osm_gaps.missing(feat("w1", kind="building", **full)["properties"]) == []
    assert osm_gaps.missing(feat("w1", kind="building")["properties"]) == ["name", "operator", "levels"]
    assert osm_gaps.missing(feat("w1", kind="campus")["properties"]) == ["name", "operator"]      # i piani non vanno su un perimetro
    assert osm_gaps.missing(feat("n1")["properties"]) == ["outline", "name", "operator", "levels"]
    drawn = [{"osm_id": "w2", "contains": True, "levels": True}]
    assert "levels" not in osm_gaps.missing(feat("n1", osm_candidates=drawn)["properties"])


def test_failed_reading_is_not_an_empty_one():
    def down(q):
        raise osm.OverpassError("HTTP 504")
    a, b, c = feat("n1", NONE), feat("n1", NONE), feat("n1", NONE)
    assert osm_gaps.attach([a], True, fetch=lambda q: ANSWER)["read"] == 1 and a["properties"]["osm_candidates"] == []
    r = osm_gaps.attach([b], True, fetch=down, log=lambda m: None)
    assert (r["performed"], r["failed"]) == (False, 1) and "osm_candidates" not in b["properties"]
    assert osm_gaps.attach([c], False, fetch=down)["failed"] == 0 and "osm_candidates" not in c["properties"]
    assert b["properties"]["osm_missing"] == c["properties"]["osm_missing"] == ["outline", "name", "operator", "levels"]


def test_query_reaches_a_point_deep_inside_a_large_building():
    """Overpass misura dai muri: osservato il 27/12/2026 su w149066780, con il centro a 52 m dal muro, assente entro 5 m."""
    q = osm_gaps.query([AVALON])
    assert q.endswith("out body geom;")                          # con `tags` le relazioni perdono i membri (issue #192)
    assert 'way["building"](around:200,45.4803060,9.0669040);' in q and 'relation["building"](around:200,' in q
    d = 0.001
    square = [{"lat": 45 + a * d, "lon": 9 + b * d} for a, b in ((-1, -1), (-1, 1), (1, 1), (1, -1), (-1, -1))]
    e = {"type": "way", "id": 7, "tags": {"building": "yes"}, "geometry": square}
    assert osm_gaps.candidates({"elements": [e]}, 9.0, 45.0)[0]["contains"] is True


def test_an_answer_of_another_shape_does_not_stop_the_run():
    bad = {"type": "way", "tags": {"building": "yes"}, "geometry": [None] * 5}
    f = feat("n1")
    r = osm_gaps.attach([f], True, fetch=lambda q: {"elements": [bad]}, log=lambda m: None)
    assert r["failed"] == 1 and "osm_candidates" not in f["properties"] and f["properties"]["osm_missing"]


def test_a_tag_we_cannot_read_is_not_missing_and_an_owner_is_not_the_operator():
    e = {"type": "way", "id": 1, "tags": {"building": "data_center", "building:levels": "2;3", "owner": "Z"}}
    s = osm._element_to_site(next({**e, "geometry": x["geometry"]} for x in ANSWER["elements"] if x["id"] == 1103294282))
    f = feat("w1", kind="building", operator=s.operator, levels=s.levels)
    osm_gaps.attach([f], False, {"w1": s.tagged})
    assert (s.levels, s.operator) == (None, "Z") and f["properties"]["osm_missing"] == ["name", "operator"]


def test_a_completed_item_leaves_the_page_and_the_task_file():
    """Due esecuzioni: nella seconda il punto è diventato un edificio completo, e non resta nulla da fare."""
    before = [feat("n1"), feat("n2", name="X")]
    after = [feat("w9", kind="building", name="A", operator="B", levels=2), feat("n2", name="X")]
    done = []
    for fs in (before, after):
        osm_gaps.attach(fs, True, fetch=lambda q: ANSWER)
        done.append([t["properties"]["@id"] for t in osm_gaps.tasks("IT", fs, "x", {})["features"]])
    assert done == [["node/1", "node/2"], ["node/2"]] and after[0]["properties"]["osm_missing"] == []


def test_task_file_has_only_openstreetmap_data():
    secret = {"declared": {"it_mw": 77.7, "source_url": "https://example.org/x"}, "cited": {"operator": {"value": "Gestore Citato"}}}
    fs = [feat("n1", **secret), feat("x55")]
    osm_gaps.attach(fs, True, fetch=lambda q: ANSWER)
    out = osm_gaps.tasks("IT", fs, "2026-12-27", {"license": "ODbL"})
    (t,) = out["features"]                                         # un sito senza identificativo OSM non si può aprire
    assert out["type"] == "FeatureCollection" and t["geometry"] == {"type": "Point", "coordinates": list(AVALON)}
    assert set(t["properties"]) == {"@id", "osm_url", "missing", "candidates", "instructions", "instructions_en"}
    assert t["properties"]["osm_url"] == "https://www.openstreetmap.org/node/1"
    assert "way/1103294282" in t["properties"]["instructions"] and "building:levels" in t["properties"]["instructions_en"]
    body = json.dumps(out, ensure_ascii=False)
    assert "77.7" not in body and "Gestore Citato" not in body and "example.org" not in body


def test_only_the_bot_writes_to_openstreetmap():
    code = [p for d in ("pipeline", "api", "scripts") for p in (ROOT / d).rglob("*.py")] + list((ROOT / "web").glob("*.js"))
    for p in (p for p in code if p.name != "osm_bot.py"):      # PR #186: spento senza token e discussione
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"api(06)?(\.dev)?\.openstreetmap\.org|openstreetmap\.org/api|maproulette\.org", text), p.name
        assert not re.search(r"\.(post|put|patch|delete)\([^)]*openstreetmap\.org", text), p.name


@pytest.mark.parametrize("lang", ["it", "en"])
def test_the_page_says_the_distance_used(lang):
    words = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    assert osm_gaps.OSM_GAPS["nearby_m"] == 50 and all(" 50 met" in words[k] for k in ("gaps.osm.noCandidates", "gaps.osm.found"))
