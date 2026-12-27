"""Passi della stima e aria della zona sulla scheda (issue #172): esegue web/steps.js con Node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
IT, EN = (json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("it", "en"))
SUMMARY = {"assumptions": {"density_kw_m2": {"low": 0.3, "central": 0.8, "high": 1.5},
                           "point_mw": {"low": 0.1, "central": 0.5, "high": 2.0}}}
SRC = {"source_url": "https://example.org/x"}
# Avalon 3, dati del 26 dicembre 2026
AVALON = {"kind": "building", "footprint_m2": 3814, "it_mw": {"low": 3.896, "central": 10.39, "high": 19.481},
          "mwh_y": {"low": 14335, "central": 68261, "high": 215023}, "tco2_y": {"low": 3945, "central": 18784, "high": 59171},
          "calibration": {"geometry_mw": 3.051, "factor": 3.405, "calibrated_mw": 10.39, "capped_at_mw": None, "range_limit_mw": None},
          "declared": {"status": "excluded", "it_mw": 3.2, "bound_kind": "puntuale", "reason": "potenza_non_indicata", **SRC}}


def run(expr, *args):
    node = shutil.which("node")
    if not node:
        pytest.skip("serve Node")
    script = f"import(process.argv[1]).then((m) => {{ const a = JSON.parse(process.argv[2]); console.log(JSON.stringify({expr})); }})"
    r = subprocess.run([node, "-e", script, (WEB / "steps.js").as_uri(), json.dumps(args)],  # noqa: S603
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def steps(p, summary=SUMMARY):
    got = run("m.steps(a[0], a[1])", p, summary)
    for s in got:
        assert "steps." + s["key"] in IT and "steps." + s["key"] in EN
        assert not s["how"] or (s["how"] in IT and s["how"] in EN)
    return got


def test_building_scaled_to_the_national_total():
    got = steps(AVALON)
    assert [s["key"] for s in got] == ["area", "geometry", "power", "energy", "co2"]
    assert [s["origin"] for s in got] == [None, "est", "est", "est", "est"]
    assert got[0]["m2"] == 3814 and got[2]["how"] == "say.how.scaled"
    # la forbice della potenza dalla superficie, per il fattore nazionale, è quella scritta dalla pipeline
    for k, v in AVALON["it_mw"].items():
        assert got[1]["value"][k] * 3.405 == pytest.approx(v, rel=1e-3)
    assert all(set(s["value"]) == {"low", "central", "high"} for s in got[1:])            # mai un numero senza forbice (P2)
    assert "geometry" not in [s["key"] for s in steps(AVALON, {})]                        # senza ipotesi il passo non si mostra


def test_other_ways_to_get_the_power():
    plain = {**AVALON, "calibration": None, "declared": None}
    assert [s["key"] for s in steps(plain)] == ["area", "power", "energy", "co2"]
    point = steps({**AVALON, "kind": "point", "footprint_m2": None, "calibration": {"geometry_mw": 0.5, "factor": 3.4}})
    assert point[0]["key"] == "point" and point[0]["how"] == "say.how.point" and point[0]["m2"] is None
    assert point[1]["value"] == {"low": 0.1, "central": 0.5, "high": 2.0}
    campus = steps({**AVALON, "kind": "campus"})
    assert campus[0]["how"] == "say.how.campus"
    used = steps({**AVALON, "declared": {"status": "used", "it_mw": 3}, "declared_energy": {"status": "used"}, "calibration": None})
    assert [(s["key"], s["origin"]) for s in used] == [("power", "decl"), ("energy", "decl"), ("co2", "est")]
    capped = {**AVALON, "calibration": {**AVALON["calibration"], "capped_at_mw": 30},
              "declared": {"status": "excluded", "cap": True, "bound_kind": "superiore", "it_mw": 30, **SRC}}
    power = steps(capped)[2]
    assert (power["how"], power["mw"]) == ("say.how.capped", 30)
    reduced = steps({**capped, "calibration": {**capped["calibration"], "range_limit_mw": 30, "range_scale": 0.3}})[2]
    assert (reduced["how"], reduced["mw"]) == ("say.how.scaledCap", 30)
    assert run("m.unused(a[0])", capped)["limits"] is True                                 # un massimo non è «non usato»


def test_a_site_out_of_the_estimate_has_no_steps():
    assert steps({**AVALON, "service": {"state": "aperto_dopo"}}) == []
    assert steps({**AVALON, "verification": {"status": "smentito"}}) == []


def test_unused_declared_power_stays_visible_on_the_same_scale():
    other = run("m.unused(a[0])", AVALON)
    assert other == {"mw": 3.2, "value": "declared.plain", "limits": False}
    assert run("m.megawattScale(m.steps(a[0], a[1]), m.unused(a[0]))", AVALON, SUMMARY) == 19.481
    assert run("m.megawattScale(m.steps(a[0], a[1]), a[2])", AVALON, SUMMARY, {"mw": 48}) == 48
    assert run("a.map(m.unused)", {}, {"declared": {"status": "used", "it_mw": 3}}) == [None, None]


def test_air_scale_goes_from_the_lowest_to_the_highest_site_and_holds_the_threshold():
    s = run("m.airScale(76, {low: 18, high: 126}, 100)")
    assert (s["low"], s["high"]) == (18, 126) and s["site"] == pytest.approx(100 * 58 / 108)
    far = run("m.airScale(20, {low: 18, high: 40}, 100)")
    assert (far["high"], far["limit"]) == (100, 100)
    assert run("[m.airScale(null, {low: 1, high: 2}, 100), m.airScale(5, null, 100), m.airScale(5, {low: 5, high: 6}, 0)]") == [None] * 3
