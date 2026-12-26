"""Confini delle regioni ricavati da Natural Earth (issue #22 e #158)."""
import json
import re
from pathlib import Path

import pycountry
import pytest

from pipeline import analysis
from pipeline.boundaries.genera import extract

FOLDER = Path(analysis.__file__).parent / "boundaries"


def unit(**p):
    return {"properties": {"iso_a2": "FR", **p}, "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}}


def test_codes_are_cleaned_and_brought_to_iso():
    fc = extract({"features": [unit(region_cod="FR-IDF\t", name="Paris"), unit(region_cod="FR-COR", name="Haute-Corse"),
                               unit(region_cod="FR-MAY", name="Mayotte"), unit(iso_a2="IT", region_cod="IT-25")]}, "FR")
    assert [(f["properties"]["region_code"], f["properties"]["region"]) for f in fc["features"]] == [
        ("FR-20R", "Corse"), ("FR-976", "Mayotte"), ("FR-IDF", "Île-de-France")]


@pytest.mark.parametrize("country, regions", [("IT", 20), ("FR", 18)])
def test_every_region_code_is_an_iso_code(country, regions):
    fc = json.loads((FOLDER / f"regions_{country}.geojson").read_text(encoding="utf-8"))
    codes = {f["properties"]["region_code"] for f in fc["features"]}
    assert len(codes) == regions and all(re.fullmatch(country + r"-\w+", c) and pycountry.subdivisions.get(code=c) for c in codes)


@pytest.mark.parametrize("lon, lat, code", [(2.35, 48.86, "FR-IDF"), (5.37, 43.30, "FR-PAC"), (2.13, 50.99, "FR-HDF"),
                                            (9.15, 42.31, "FR-20R"), (-61.50, 16.27, "FR-971"), (-4.0, 45.0, "")])
def test_french_points_fall_in_their_region(lon, lat, code):
    fc = json.loads((FOLDER / "regions_FR.geojson").read_text(encoding="utf-8"))
    assert analysis.region_code_of(lon, lat, fc) == code
