"""Il costruito attorno ai siti non controllabili (issue #183): risposte vere del servizio in fixture, nessuna rete."""
import copy
import json
from pathlib import Path

import pytest
import requests

from pipeline import built
from pipeline import run as run_mod

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def answers():
    return json.loads((FIXTURES / "cdse_costruito_2026-12-27.json").read_text(encoding="utf-8"))


def feat(i, xy=(9.0, 45.0), result="non_verificabile", **p):
    v = {"status": "non verificabile", "building": {"result": result}}
    return {"geometry": {"coordinates": list(xy)}, "properties": {"id": i, "verification": v, **p}}


def test_land_cover_present_absent_and_without_valid_pixels(answers):
    assert built.classify_land(answers["land_present"]) == "presente"
    assert built.classify_land(answers["land_absent"]) == "assente"
    assert built.classify_land({"data": []}) == "non_letto"       # la mappa copre tutto il mondo: vuoto non è «assente»


def test_height_tells_no_building_from_area_not_covered(answers):
    assert built.classify_height(answers["height_present"], None) == "presente"
    assert built.classify_height(answers["height_no_tile"], answers["height_no_tile_wide"]) == "non_coperto"
    assert built.classify_height(answers["height_zero"], answers["height_zero_wide"]) == "assente"
    # Settala: il servizio risponde, ma senza un solo valore entro 1 km. Il primo caso è un parcheggio in una città coperta.
    assert built.classify_height(answers["height_edge"], answers["height_edge_wide"]) == "non_coperto"


def test_an_error_inside_a_good_answer_is_not_an_absence():
    for bad in ({"data": [{"error": {"type": "EXECUTION_ERROR"}}]}, {"error": "x"},
                {"data": [{"outputs": {"v": {"bands": {"B0": {"stats": {"max": "NaN", "sampleCount": 9, "noDataCount": 0}}}}}}]}):
        with pytest.raises(ValueError):
            built.classify_land(bad)


def test_the_wide_circle_is_asked_only_when_needed(answers, monkeypatch):
    asked = []

    def post(token, body, timeout):
        ring = body["input"]["bounds"]["geometry"]["coordinates"][0]
        asked.append(ring[0][0] - 9.0 > 0.005)
        return next(replies)
    monkeypatch.setattr(built.s5p, "post_statistics", post)
    replies = iter([answers["height_present"]])
    assert built.read_layer("t", "height", 9.0, 45.0) == "presente" and asked == [False]
    replies = iter([answers["height_zero"], answers["height_zero_wide"]])
    assert built.read_layer("t", "height", 9.0, 45.0) == "assente" and asked == [False, False, True]


def test_request_reads_the_built_class_in_a_circle():
    b = built.request("land_cover", 9.0, 45.0, 50)
    ring = b["input"]["bounds"]["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1] and len(ring) == 17 and (ring[4][1] - 45.0) * 111_320 == pytest.approx(50)
    assert "s.LCM10 === 90 ? 1 : 0" in b["aggregation"]["evalscript"] and b["aggregation"]["timeRange"]["from"].startswith("2020")


def test_only_uncheckable_sites_are_read_and_nothing_else_changes():
    fs = [feat("n1", tco2_y=5), feat("w2", result="compatibile")]
    before = copy.deepcopy(fs)
    r = built.attach(fs, "t", read=lambda t, layer, lon, lat: "presente", today="2026-12-27")
    assert (r["performed"], r["read"], r["failed"]) == (True, 2, 0) and "built" not in fs[1]["properties"]
    assert fs[0]["properties"].pop("built")["height"] == {"result": "presente", "year": 2021, "read_at": "2026-12-27"}
    assert fs == before                                            # stato di verifica e stima identici


def test_a_stopped_service_is_not_insisted_on_and_never_reads_as_absent():
    calls = []

    def down(*a):
        calls.append(a)
        raise requests.HTTPError("503 Server Error")
    fs = [feat(f"n{i}") for i in range(10)]
    r = built.attach(fs, "t", read=down, today="x", log=lambda m: None)
    assert len(calls) == 2 * built.BUILT["max_failures"] and (r["performed"], r["failed"]) == (False, 20)
    assert {v["result"] for f in fs for v in f["properties"]["built"].values()} == {"non_letto"}
    assert built.read_dates(fs) == {}


def test_one_map_down_does_not_stop_the_other_nor_is_insisted_on():
    calls = []

    def half(token, layer, *xy):
        calls.append(layer)
        if layer == "height":
            raise requests.HTTPError("503")
        return "presente"
    r = built.attach([feat(f"n{i}") for i in range(10)], "t", read=half, today="x", log=lambda m: None)
    assert (calls.count("land_cover"), calls.count("height")) == (10, built.BUILT["max_failures"]) and (r["read"], r["failed"]) == (10, 10)


def test_a_reading_is_kept_while_site_and_edition_stay_the_same():
    old = {"land_cover": {"result": "assente", "year": 2020, "read_at": "2026-12-01"},
           "height": {"result": "non_letto", "year": 2021, "read_at": None}}
    prev = {"features": [feat("n1", built=old), feat("n2", built=old),
                         feat("n3", built={"land_cover": {**old["land_cover"], "year": 2018}})]}
    fs, asked = [feat("n1"), feat("n2", xy=(9.1, 45.0)), feat("n3")], []
    r = built.attach(fs, "t", prev, read=lambda t, layer, *xy: asked.append(layer) or "presente", today="2027-01-01")
    assert (r["kept"], r["read"]) == (1, 5) and asked == ["height", "land_cover", "height", "land_cover", "height"]
    assert fs[0]["properties"]["built"]["land_cover"] == old["land_cover"]
    assert built.attach([feat("n1")], None, prev)["kept"] == 1     # senza credenziali resta ciò che era già letto


def test_sources_carry_licence_and_date():
    for k in built.BUILT["layers"]:
        s = run_mod.SOURCES[k]
        assert s["license"] and s["license_url"].startswith("https://land.copernicus.eu/")
        assert "dc-monitor" in s["attribution"] and "dc-monitor" in s["attribution_en"]


@pytest.mark.parametrize("lang", ["it", "en"])
def test_the_page_says_distance_and_limits(lang):
    words = json.loads((FIXTURES.parent.parent / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    assert built.BUILT["radius_m"] == 50 and " 50 met" in words["gaps.built.title"]
    assert "45%" in words["gaps.built.limits"] and {"it": "non conferme", "en": "not confirmations"}[lang] in words["gaps.built.limits"]
