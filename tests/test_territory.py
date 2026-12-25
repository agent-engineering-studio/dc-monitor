"""Territorio scelto sulla mappa (issue #115): regole di web/territory.js, provate con Node sull'istantanea pubblicata."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from pipeline import analysis
from pipeline.config import Assumptions

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DATA = ROOT / "pages" / "data"
SITES = json.loads((DATA / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
SUMMARY = json.loads((DATA / "summary_IT.json").read_text(encoding="utf-8"))
NOWHERE = {"regione": "", "provincia": "", "comune": ""}


def node(expr: str, *args):
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    script = ("let s = ''; process.stdin.on('data', (d) => { s += d; }).on('end', () => import(process.argv[1]).then((m) => {"
              f" const a = JSON.parse(s); console.log(JSON.stringify({expr})); }}));")
    out = subprocess.run([exe, "--input-type=module", "-e", script, (WEB / "territory.js").as_uri()],  # noqa: S603
                         input=json.dumps(args), capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


def code(f, level):
    return f["properties"]["place"][level]["code"]


def place(region=None, province=None, town=None):
    area = lambda n: n and {"name": n, "code": None}  # noqa: E731
    return {"properties": {"kind": "point", "place": {"region": area(region), "province": area(province), "municipality": area(town)}}}


def test_choices_follow_what_is_picked():
    regions = {code(f, "region") for f in SITES}
    start = node("m.choices(a[0], a[1])", SITES, NOWHERE)
    assert {x["key"] for x in start["regione"]} == regions and sum(x["n"] for x in start["regione"]) == len(SITES)
    assert start["provincia"] == [] == start["comune"]
    inside = [f for f in SITES if code(f, "region") == "IT-25"]
    got = node("m.choices(a[0], a[1])", SITES, {**NOWHERE, "regione": "IT-25"})
    assert len(got["regione"]) == len(regions)                                    # si può sempre cambiare regione
    assert {x["key"] for x in got["provincia"]} == {code(f, "province") for f in inside}
    assert {x["key"] for x in got["comune"]} == {code(f, "municipality") for f in inside}


def test_a_municipality_brings_its_province_and_region():
    f = SITES[0]
    full = {"regione": code(f, "region"), "provincia": code(f, "province"), "comune": code(f, "municipality")}
    assert node("m.clean(a[0], a[1])", SITES, {**NOWHERE, "comune": full["comune"]}) == full
    assert node("m.choose(a[0], a[1], 'comune', a[2])", SITES, {**NOWHERE, "regione": full["regione"]}, full["comune"]) == full
    assert node("m.choose(a[0], a[1], 'provincia', '')", SITES, full) == {**NOWHERE, "regione": full["regione"]}
    assert node("m.choose(a[0], a[1], 'regione', '')", SITES, full) == NOWHERE


@pytest.mark.parametrize("bad, kept", [({"regione": "XX"}, ""), ({"regione": "IT-25", "comune": "inventato"}, "IT-25"),
                                       ({"regione": "<b>", "provincia": "constructor"}, "")])
def test_unknown_values_in_the_address_are_ignored(bad, kept):
    assert node("m.clean(a[0], a[1])", SITES, {**NOWHERE, **bad}) == {**NOWHERE, "regione": kept}


def test_countries_without_a_level_or_without_places():
    irish = [place(None, "Dublin", "Tallaght"), place(None, "Cork", "Cork")]
    start = node("m.choices(a[0], a[1])", irish, NOWHERE)
    assert start["regione"] == [] == start["comune"] and [x["key"] for x in start["provincia"]] == ["Cork", "Dublin"]
    dublin = node("m.clean(a[0], a[1])", irish, {**NOWHERE, "comune": "Tallaght"})
    assert dublin == {"regione": "", "provincia": "Dublin", "comune": "Tallaght"}
    assert node("m.forGaps(a[0])", dublin) == ["Dublin", "Tallaght"]
    bare = [{"properties": {"kind": "point"}}]
    assert node("[m.choices(a[0], a[1]), m.clean(a[0], { regione: 'x' })]", bare, NOWHERE) == [
        {"regione": [], "provincia": [], "comune": []}, NOWHERE]


def test_total_of_a_territory_is_the_one_of_the_pipeline():
    lomb = [f for f in SITES if code(f, "region") == "IT-25"]
    rest = [f for f in SITES if code(f, "region") != "IT-25"]
    got = node("m.summaryOf(a[0], a[1], a[2])", SUMMARY, SITES, {**NOWHERE, "regione": "IT-25"})
    want = analysis.subtotal(lomb, Assumptions(), SUMMARY["carbon_intensity_g_kwh"], True, rest)
    for k in ("low", "central", "high"):
        assert got["total_mtco2_y"][k] * 1e6 == pytest.approx(want["tco2_y"][k], abs=1)
        assert got["total_it_mw"][k] == pytest.approx(want["it_mw"][k], abs=0.1)
    assert got["sites"] == len(lomb) == sum(got["sites_by_kind"].values())
    assert got["total_twh_y"]["central"] * 1e6 == pytest.approx(sum(f["properties"]["mwh_y"]["central"] for f in lomb), rel=1e-3)
    assert got["territory"]["name"] == lomb[0]["properties"]["place"]["region"]["name"]
    assert got["territory"]["level"] == "regione"
    assert got["territory"]["share"] == pytest.approx(want["tco2_y"]["central"] / 1e6 / SUMMARY["total_mtco2_y"]["central"], rel=1e-3)
    assert got["coverage"] is None and got["changes"] is None and got["unattributed_it_mw"] == 0   # valgono solo per il paese


def test_page_has_the_choice_and_its_texts():
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert all(f'id="p-{k}"' in page for k in NOWHERE) and 'id="place-box"' in page
    for lang in ("it", "en"):
        texts = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert all(k in texts for k in re.findall(r'data-i18n(?:-aria)?="(place\.[\w.]+)"', page))
        assert all(f"place.all.{k}" in texts for k in NOWHERE) and "place.allZone" in texts
