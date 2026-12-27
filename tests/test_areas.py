"""Contorni più grandi del data center (issue #199): il verde di un terreno non smentisce un campus, e la superficie di una
fonte prende il posto del contorno solo con il sì di una persona."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from pipeline import analysis, areas, verify
from pipeline import run as run_mod
from pipeline import verification_bundle as vb
from pipeline import workbook as wb
from pipeline.config import Assumptions
from pipeline.estimate import estimate, raw_power_mw
from pipeline.osm import Site

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OVH = json.loads((ROOT / "tests" / "fixtures" / "cdse_ndvi_ovh_mil1_2026-12-27.json").read_text(encoding="utf-8"))["series"]
ROW = {"osm_id": "a", "area_m2": 2500.0, "source_url": "https://example.org/x", "source_title": "X", "published_date": "2022-04-07",
       "quote": "2.500 metri quadrati", "read_at": "2026-12-27", "checked_at": "2026-12-27", "note": "nota", "note_en": "note"}
RULES = verify.Rules()
A = Assumptions()


def site(i="a", kind="building", m2=10_000.0, levels=None):
    return Site(osm_id=i, name=i, operator="", kind=kind, lon=9.0, lat=45.0, footprint_m2=m2, levels=levels)


# ---------- il verde di un campus ----------

def test_greenery_refutes_a_building_but_not_a_campus():
    field = verify.building_check(OVH, RULES)
    lot = verify.building_check(OVH, RULES, "campus")
    assert field["result"] == "non_costruito" and field["ndvi_recent"] >= RULES.ndvi_vegetated
    assert (lot["result"], lot["ndvi_recent"]) == ("non_verificabile", field["ndvi_recent"])
    assert "terreno" in lot["reason"] and "plot of land" in lot["reason_en"]
    assert verify.status(lot, {"result": "non_verificabile"}) == "non verificabile"


@pytest.mark.parametrize("ndvi, result", [(0.1, "compatibile"), (0.32, "non_verificabile")])
def test_the_other_outcomes_of_a_campus_do_not_change(ndvi, result):
    series = [{"month": f"2025-{m:02d}", "ndvi": ndvi, "valid_fraction": 1.0} for m in range(1, 13)]
    campus = verify.building_check(series, RULES, "campus")
    assert campus == verify.building_check(series, RULES) and campus["result"] == result


def test_a_bundle_read_elsewhere_gives_the_same_outcome(tmp_path):
    mine, other = verify.FileCache(tmp_path / "a"), verify.FileCache(tmp_path / "b")
    months = verify.months_between("2018-07-01", "2026-12-01")
    mine.put_months("w9", "ndvi", months, [{**p, "read_at": "2026-12-27"} for p in OVH], "2026-12-27")
    b = vb.build("IT", ["w9"], mine, {"from": "2018-07-01", "to": "2026-12-01"}, created_at="2026-12-27T03:00:00+00:00")
    vb.load_into(vb.validate(b), other)
    s = site("w9", "campus", 51_337.0)
    s.rings = [[{"lat": 45.0, "lon": 9.0}, {"lat": 45.0, "lon": 9.001}, {"lat": 45.001, "lon": 9.0}, {"lat": 45.0, "lon": 9.0}]]
    out = verify.check_buildings(None, [s], "2018-07-01", "2026-12-01", RULES, cache=other, offline=True)["w9"]
    assert out == verify.building_check(OVH, RULES, "campus")
    s.kind = "building"
    again = verify.check_buildings(None, [s], "2018-07-01", "2026-12-01", RULES, cache=other, offline=True)["w9"]
    assert again["result"] == "non_costruito"


# ---------- la superficie di una fonte ----------

@pytest.mark.parametrize("change, why", [
    ({}, ""), ({"checked_at": ""}, "non_verificata"), ({"area_m2": 10_000.0}, "non_piu_piccola"), ({"area_m2": None}, "valore_non_valido"),
    ({"area_m2": -1.0}, "valore_non_valido"), ({"quote": ""}, "fonte_non_valida"),
    ({"source_url": "http://example.org"}, "fonte_non_valida"),
    ({"read_at": ""}, "fonte_non_valida")])
def test_only_an_approved_and_smaller_area_is_used(change, why):
    s = site()
    per_site, unmatched = areas.attach([s], [{**ROW, **change}])
    assert (per_site["a"]["status"], per_site["a"]["reason"], unmatched) == ("excluded" if why else "used", why or None, [])
    areas.apply([s], per_site)
    # 0,8 kW/m²: 2.500 m² fanno 2 MW, 10.000 m² ne fanno 8
    assert raw_power_mw(s, A).central == pytest.approx(8.0 if why else 2.0)
    assert s.footprint_m2 == 10_000.0


def test_points_conflicts_and_unknown_sites_change_nothing():
    assert areas.attach([site(kind="point", m2=0.0)], [ROW])[0]["a"]["reason"] == "senza_contorno"
    assert areas.attach([site()], [ROW, {**ROW, "area_m2": 3000.0}])[0]["a"]["reason"] == "fonti_in_conflitto"
    assert areas.attach([site("b")], [ROW]) == ({}, ["a"])


@pytest.mark.parametrize("other", [{"area_m2": 1000.0, "checked_at": ""}, {"area_m2": None}])
@pytest.mark.parametrize("first", [True, False])
def test_a_row_without_effect_does_not_cancel_an_approved_one(other, first):
    rows = [ROW, {**ROW, **other}]
    d = areas.attach([site()], rows if first else rows[::-1])[0]["a"]
    assert (d["status"], d["area_m2"]) == ("used", 2500.0)


def test_floors_and_the_built_share_still_apply():
    b, c = site(levels=2), site("c", "campus")
    b.area_m2 = c.area_m2 = 2500.0
    assert raw_power_mw(b, A).central == pytest.approx(4.0) and raw_power_mw(c, A).central == pytest.approx(0.6)


def test_every_calculation_uses_the_same_area():
    sites = [site(), site("b")]
    per_site, _ = areas.attach(sites, [ROW])
    areas.apply(sites, per_site)
    said = {"a": {"status": "used", "it_mw": 5.0, "pue": None}}
    feats, _ = estimate(sites, 300.0, A, 10.0)
    p = {f["properties"]["id"]: f["properties"] for f in feats}
    assert (p["a"]["it_mw"]["central"], p["b"]["it_mw"]["central"]) == (2.0, 8.0) and p["a"]["footprint_m2"] == 10_000
    with_said, _ = estimate(sites, 300.0, A, 10.0, declared=said)
    analysis.without_declared(sites, with_said, 300.0, A, 10.0, frozenset(), said)
    alone = next(f["properties"] for f in with_said if f["properties"]["id"] == "a")
    assert alone["estimate_without_declared"]["it_mw"]["central"] == 2.0


def test_the_real_file_has_tim_acilia_with_its_exact_sentence():
    rows = areas.parse(run_mod.AREAS_FILE.read_text(encoding="utf-8"))
    acilia = site("r7129758", m2=30_162.0)
    per_site, _ = areas.attach([acilia], rows)
    d = per_site["r7129758"]
    assert (d["status"], d["area_m2"]) == ("used", 7900) and "7.900 metri quadrati" in d["quote"] and d["note_en"]
    power = (ROOT / "data_reference" / "declared_power.csv").read_text(encoding="utf-8")
    assert d["quote"] in power                       # la stessa frase della potenza, che resta mostrata e non usata


def test_the_run_publishes_the_area_and_its_source(tmp_path, monkeypatch):
    from pipeline import carbon
    monkeypatch.setattr(carbon, "carbon_intensity", lambda *a, **k: (300.0, 2025))
    ring = [{"lat": 41.75, "lon": 12.35}, {"lat": 41.75, "lon": 12.352}, {"lat": 41.752, "lon": 12.352}, {"lat": 41.752, "lon": 12.35},
            {"lat": 41.75, "lon": 12.35}]
    dump = tmp_path / "osm.json"
    way = {"type": "way", "id": 1, "tags": {"building": "data_center"}, "geometry": ring}
    dump.write_text(json.dumps({"elements": [way]}), encoding="utf-8")
    csv = tmp_path / "aree.csv"
    csv.write_text(",".join(areas.COLUMNS) + "\n" + ",".join(["w1", "2500", *[ROW[k] for k in areas.COLUMNS[2:]]]) + "\n", encoding="utf-8")
    monkeypatch.setattr(run_mod, "AREAS_FILE", csv)
    s = run_mod.run("IT", None, tmp_path / "out", overpass_json=dump)
    p = json.loads((tmp_path / "out" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"][0]["properties"]
    assert p["documented_area"]["status"] == "used" and p["it_mw"]["central"] == 2.0 and p["footprint_m2"] > 30_000
    assert any("site_areas.csv" in x["url"] and x["read_at"] == "2026-12-27" for x in s["sources"])


def test_a_green_campus_receives_power_in_the_run(tmp_path, monkeypatch):
    from pipeline import air_stations, built, carbon, criticality, places, views
    monkeypatch.setattr(carbon, "carbon_intensity", lambda *a, **k: (300.0, 2025))
    monkeypatch.setenv("CDSE_CLIENT_ID", "id-di-prova")
    monkeypatch.setenv("CDSE_CLIENT_SECRET", "segreto-di-prova")
    monkeypatch.setattr(verify.sentinel2, "site_ndvi_series", lambda *a, **k: OVH)
    monkeypatch.setattr(verify, "check_no2", lambda *a, **k: {})
    monkeypatch.setattr(criticality, "air_levels", lambda *a, **k: {})
    for mod in (air_stations, built, places, views):
        monkeypatch.setattr(mod, "attach", lambda *a, **k: {"performed": False})
    dump = ROOT / "tests" / "fixtures" / "overpass_relazioni_IT_2026-12-27.json"
    s = run_mod.run("IT", 609, tmp_path, overpass_json=dump, with_verify=True, verify_from="2018-07-01", verify_to="2026-12-01")
    feats = json.loads((tmp_path / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    p = {f["properties"]["id"]: f["properties"] for f in feats}
    ovh = p["r19065757"]
    assert ovh["verification"]["status"] == "non verificabile" and ovh["it_mw"]["central"] > 0
    assert p["r14662947"]["verification"]["status"] == "smentito" and p["r14662947"]["it_mw"]["central"] == 0     # un edificio sì
    assert s["verification"]["by_status"]["smentito"] == 2


def test_sensitivity_uses_the_documented_area():
    def spread(m2):
        s = [site(), site("b")]
        s[0].area_m2 = m2
        feats, summary = estimate(s, 300.0, A)
        return summary["raw_it_mw_from_geometry"], json.dumps(analysis.sensitivity(s, 300.0, A, None))
    assert spread(2500.0) != spread(None) and spread(2500.0)[0] == 10.0


def test_adding_facts_stops_when_an_area_would_change_the_estimate():
    from pipeline import cited
    d = areas.attach([site()], [ROW])[0]["a"]
    assert (cited._area_used(None), cited._area_used(d), cited._area_used({**d, "status": "excluded"})) == (None, 2500.0, None)


# ---------- pagina e foglio ----------

def node(file, expr, *args):
    if not shutil.which("node"):
        pytest.skip("Node non installato")
    code = f"import * as m from '{(WEB / file).as_uri()}'; const a = {json.dumps(args)}; console.log(JSON.stringify({expr}));"
    done = subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True, check=True)  # noqa: S603, S607
    return json.loads(done.stdout)


PAGE = {"id": "a", "kind": "building", "footprint_m2": 10000, "it_mw": {"low": 1, "central": 2, "high": 4}, "mwh_y": {}, "tco2_y": {},
        "calibration": {"geometry_mw": 2, "factor": 1}, "documented_area": {**ROW, "status": "used", "reason": None}}


def test_the_first_step_shows_the_area_that_the_estimate_uses():
    first = node("steps.js", "m.steps(a[0], {})", PAGE)[0]
    assert first == {"key": "areaDoc", "m2": 2500, "origin": "decl", "how": "say.how.areaDoc"}
    off = {**PAGE, "documented_area": {**PAGE["documented_area"], "status": "excluded", "reason": "non_verificata"}}
    assert node("steps.js", "m.steps(a[0], {})", off)[0]["key"] == "area"
    assert node("facts.js", "m.basis(a[0]).key", off) == "say.how.building"


def test_every_reason_has_its_words_in_both_languages():
    for lang in ("it", "en"):
        words = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for r in ("valore_non_valido", "fonte_non_valida", "senza_contorno", "non_piu_piccola", "non_verificata", "fonti_in_conflitto"):
            assert words["area.reason." + r]
        assert all(words[k] for k in ("area.title", "area.used", "area.none", "area.out", "area.declared", "area.unknown",
                                      "confidenceHelp.mediaArea", "steps.areaDoc", "say.how.areaDoc", "calib.breakdownArea",
                                      "datum.area", "gaps.cause.building.lot", "gaps.close.building.lot"))


@pytest.mark.parametrize("lang, says", [("it", "indicata da una fonte"), ("en", "given by a source")])
def test_the_sheet_says_where_the_area_comes_from(lang, says):
    assert says in wb._basis(PAGE, lang)
    p = {**PAGE, "name": "A"}
    row = next(r for r in wb.source_rows([{"properties": p}], lang) if r[3] == "2500 m²")
    assert row[4] == ROW["quote"] and ROW["note_en" if lang == "en" else "note"] in row[-1]


@pytest.mark.parametrize("extra, key", [({}, "area.used"), ({"verification": {"status": "smentito"}}, "area.out"),
                                        ({"declared": {"status": "used", "it_mw": 3}}, "area.declared"),
                                        ({"documented_area": {**ROW, "area_m2": None, "status": "excluded", "reason": "valore_non_valido"}},
                                         "area.reason.valore_non_valido")])
def test_page_and_sheet_say_the_same_about_the_area(extra, key):
    p = {**PAGE, "name": "A", "mwh_y": None, **extra}
    if p.get("declared"):
        p["declared"] = {**ROW, "value_type": "installata", **p["declared"]}
    assert node("facts.js", "m.areaRole(a[0])", p) == key
    words = json.loads((WEB / "i18n" / "it.json").read_text(encoding="utf-8"))
    assert any(str(r[-1]).startswith(words[key]) for r in wb.source_rows([{"properties": p}], "it"))


def test_the_reliability_sentence_does_not_say_that_the_mapped_area_is_right():
    p = {**PAGE, "confidence": "media"}
    assert node("facts.js", "[m.confidenceHelp(a[0]), m.confidenceHelp(a[1])]", p, {**p, "documented_area": None}) == [
        "confidenceHelp.mediaArea", "confidenceHelp.media"]


def test_the_reason_written_by_the_check_names_its_cause():
    v = verify.building_check(OVH, RULES, "campus")
    assert node("gaps.js", "m.blindCause(a[0], 'building')", {"verification": {"building": v}}) == "lot"
