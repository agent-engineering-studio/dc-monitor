"""Gestore e data di apertura da fonti citate (issue #126): stanno accanto al dato di OpenStreetMap, mai al suo posto."""
from pathlib import Path

import pytest

from pipeline import site_facts

FILE = Path(__file__).resolve().parent.parent / "data_reference" / "site_facts.csv"


def site(i, operator=""):
    return {"properties": {"id": i, "operator": operator}}


def row(**kw):
    return {"osm_id": "w1", "field": "operator", "value": "Eni", "source_url": "https://e.org/x",
            "source_title": "t", "quote": "q", "read_at": "2026-12-25", **kw}


def test_a_cited_operator_does_not_replace_osm():
    a, b = site("w1"), site("w2", "TIM")
    left = site_facts.attach([a, b], [row(), row(osm_id="w2"), row(osm_id="w9")])
    assert a["properties"]["operator"] == ""
    assert a["properties"]["operator_cited"] == {"value": "Eni", "source_url": "https://e.org/x", "source_title": "t",
                                                 "quote": "q", "read_at": "2026-12-25"}
    assert "operator_cited" not in b["properties"]                    # OSM ha già un gestore
    assert [x["osm_id"] for x in left] == ["w9"]


def test_the_opening_is_kept_even_when_osm_has_the_operator():
    b = site("w2", "TIM")
    site_facts.attach([b], [row(osm_id="w2", field="opening", value="2022-11")])
    assert b["properties"]["opening_cited"]["value"] == "2022-11"


@pytest.mark.parametrize("bad", [
    {"field": "it_mw"}, {"source_url": "http://e.org"}, {"quote": ""}, {"value": ""}, {"read_at": "ieri"},
    {"field": "opening", "value": "2022"}, {"field": "opening", "value": "2022-13"},
])
def test_a_row_without_source_or_with_a_wrong_value_is_refused(bad):
    with pytest.raises(ValueError, match="w1"):
        site_facts.attach([site("w1")], [row(**bad)])


def test_two_values_for_the_same_field_are_refused():
    with pytest.raises(ValueError, match="due volte"):
        site_facts.attach([site("w1")], [row(), row(value="Enel")])


def test_the_repository_file_is_valid_and_names_eni_at_ferrera():
    rows = site_facts.parse(FILE.read_text(encoding="utf-8"))
    sites = [site(i) for i in {r["osm_id"] for r in rows}]
    assert site_facts.attach(sites, rows) == []
    ferrera = next(s["properties"] for s in sites if s["properties"]["id"] == "w1361440709")
    assert ferrera["operator_cited"]["value"] == "Eni" and ferrera["opening_cited"]["value"] == "2013-10"
    # Aruba Roma: la fonte inaugura il primo dei due edifici e non dice quale sia
    assert not {"w1269297685", "w1269297686"} & {r["osm_id"] for r in rows}
    assert not any("baxtel" in r["source_url"] or "datacentermap" in r["source_url"] for r in rows)
