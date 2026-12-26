"""Stima e dati dichiarati dai gestori (issue #167): il calcolo in Python, il confronto della pagina con Node."""
import copy
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from pipeline import analysis, carbon, osm, run, zone
from pipeline.config import Assumptions
from pipeline.estimate import estimate
from pipeline.publish import content_errors

ROOT = Path(__file__).resolve().parent.parent
A = Assumptions()
CINECA, IT1, IT2 = "n10648561696", "w182828550", "w45840658"


def site(i, m2):
    return osm.Site(osm_id=i, lat=45.0, lon=9.0, kind="building", footprint_m2=m2, levels=1, name="", operator="")


def dec(mw, status="used", pue=None):
    return {"it_mw": mw, "status": status, "pue": pue, "cap": False}


SITES = [site("w1", 1000), site("w2", 2000), site("w3", 5000), site("w4", 2000)]
DECLARED = {"w1": dec(1.0), "w2": dec(2.0, pue=1.2), "w3": dec(48.0, "excluded")}
ENERGY = {"w2": 15000.0}


def compare(**kw):
    feats, summary = estimate(SITES, 300, A, 20, declared=DECLARED, energy=ENERGY, **kw)
    before = copy.deepcopy((feats, summary))
    analysis.without_declared(SITES, feats, 300, A, 20, declared=DECLARED, energy=ENERGY, **kw)
    return before, feats, summary, {f["properties"]["id"]: f["properties"] for f in feats}


def test_only_used_values_are_compared_and_the_estimate_does_not_change():
    (old, total), feats, summary, p = compare()
    assert {i: list(x.get("estimate_without_declared", {})) for i, x in p.items()} == {
        "w1": ["it_mw", "confidence"], "w2": ["it_mw", "mwh_y", "confidence"], "w3": [], "w4": []}
    for f in feats:
        f["properties"].pop("estimate_without_declared", None)
    assert (feats, summary) == (old, total)


def test_one_site_at_a_time():
    _, _, _, p = compare()
    assert (p["w1"]["confidence"], p["w1"]["estimate_without_declared"]["confidence"]) == ("alta", "media")
    # senza w1 restano i 2 MW di w2: 18 MW su 8000 m2, di cui 1000 sono di w1
    assert p["w1"]["estimate_without_declared"]["it_mw"]["central"] == pytest.approx(18 * 1000 / 8000)
    # senza w2 resta 1 MW di w1: 19 MW su 9000 m2. Il consumo usa carico e PUE ipotizzati, non il PUE dichiarato
    mw = 19 * 2000 / 9000
    w2 = p["w2"]["estimate_without_declared"]
    assert w2["it_mw"]["central"] == pytest.approx(mw, abs=1e-3)
    assert w2["mwh_y"]["central"] == pytest.approx(mw * A.load_factor.central * A.pue.central * 8760, abs=1)


@pytest.mark.parametrize("out", ["excluded", "idle"])
def test_a_site_out_of_the_estimate_has_no_comparison(out):
    _, _, _, p = compare(**{out: frozenset({"w2"})})
    assert "estimate_without_declared" not in p["w2"] and "estimate_without_declared" in p["w1"]


def test_run_for_italy_and_publish_check(tmp_path, monkeypatch):
    monkeypatch.setattr(carbon, "carbon_intensity", lambda c, d: (300.0, 2025))
    s = run.run("IT", 609, tmp_path, overpass_json=ROOT / "tests/fixtures/overpass_IT_2026-12-13.json")
    sites, an = (json.loads((tmp_path / n).read_text(encoding="utf-8")) for n in ("sites_IT.geojson", "analysis_IT.json"))
    got = {f["properties"]["id"]: f["properties"]["estimate_without_declared"] for f in sites["features"]
           if "estimate_without_declared" in f["properties"]}
    assert s["declared_comparison"] == {"performed": True} and {CINECA, IT1, IT2} <= set(got)
    assert set(got[CINECA]) == {"it_mw", "mwh_y", "confidence"} and set(got[IT1]) == {"it_mw", "confidence"}
    assert content_errors("IT", sites, s, an) == []
    w = next(f for f in sites["features"] if f["properties"]["id"] == IT1)["properties"]["estimate_without_declared"]
    w["it_mw"].pop("low")      # mai senza forbice né affidabilità
    w.pop("confidence")
    assert len([e for e in content_errors("IT", sites, s, an) if "senza il dato dichiarato" in e]) == 2


# ---------- pagina ----------

def node(expr, *args):
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    script = (f"import(process.argv[1]).then((m) => {{ const a = JSON.parse(process.argv[2]); "
              f"Promise.resolve({expr}).then((v) => console.log(JSON.stringify(v))); }})")
    r = subprocess.run([exe, "-e", script, (ROOT / "web" / "compare.js").as_uri(), json.dumps(args)],  # noqa: S603
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def props(i, mw, low, central, high, status="used"):
    return {"id": i, "declared": {"status": status, "it_mw": mw},
            "estimate_without_declared": {"it_mw": {"low": low, "central": central, "high": high}}}


@pytest.mark.parametrize("p, inside, change", [
    (props("a", 1.2, 0.913, 2.4, 4.567), True, 1.0),
    (props("b", 3.0, 3.902, 10.5, 19.512), False, 2.5),
    (props("c", 2.0, 2.002, 5.0, 10.011), True, 1.5),        # la pagina mostra 2,0 e 2,0: non può dire «fuori»
    (props("d", 10.0, 1.0, 5.0, 9.96), True, -0.5),
    (props("e", 10.1, 1.0, 5.05, 9.96), False, -0.5)])
def test_inside_or_outside_follows_the_figures_shown(p, inside, change):
    [r] = node("m.comparisons(a[0])", p)
    assert (r["what"], r["inside"]) == ("power", inside) and r["change"] == pytest.approx(change)


def test_sites_without_usable_data_are_left_out_and_the_farthest_comes_first():
    both = {**props("near", 1.85, 0.3, 1.7, 6.8), "declared_energy": {"status": "used", "energy_mwh": 15725}}
    both["estimate_without_declared"]["mwh_y"] = {"low": 1253, "central": 11188, "high": 75183}
    feats = [{"properties": p} for p in (both, props("far", 3.0, 3.9, 10.4, 19.5), props("half", 4.0, 0.5, 1.0, 2.0),
                                         props("target", 48.0, 40, 100, 200, "excluded"), {"id": "none", "declared": None})]
    got = node("m.compared(a[0]).map((x) => [x.p.id, x.rows.map((r) => r.what)])", feats)
    assert got == [["half", ["power"]], ["far", ["power"]], ["near", ["energy", "power"]]]
    assert node("m.compared(a[0])", []) == []


def test_the_section_follows_the_territory_and_the_age_of_the_data():
    def feat(p, region):
        return {"properties": {**p, "place": {"region": {"name": region, "code": region}}}}

    feats = [feat(props("w1", 2.0, 2, 5, 10), "IT-52"), feat(props("w2", 3.0, 4, 10, 20), "IT-62"), feat({"id": "w3"}, "IT-25")]
    done = {"declared_comparison": {"performed": True}}
    at = """(async () => { const T = await import(process.argv[1].replace("compare.js", "territory.js"));
        const s = m.section(a[0], T.inside(a[1], { ...T.NOWHERE, regione: a[2] }));
        return s && [s.total, s.sites.map((x) => x.p.id)]; })()"""
    assert node(at, done, feats, "") == [3, ["w2", "w1"]]
    assert node(at, done, feats, "IT-52") == [1, ["w1"]]
    assert node(at, done, feats, "IT-25") == [1, []]                  # la pagina scrive «non abbiamo trovato»
    assert node(at, {}, feats, "") is None                            # dati pubblicati prima: niente sezione


def test_the_page_filters_by_territory_and_hides_the_section_in_the_world_view():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert "section(s, scope())" in app
    panel = app[app.index("function setPanel("):]
    assert '"compare-box"' in panel[:panel.index("\n  }\n")]


def test_a_zone_keeps_the_section():
    feats, summary = estimate(SITES, 300, A, 20, declared=DECLARED, energy=ENERGY)
    s = {**summary, "country": "IT", "carbon_intensity_g_kwh": 300, "assumptions": A.to_dict(), "declared_comparison": {"performed": True}}
    z = zone.from_env({"DC_MONITOR_COUNTRY": "IT", "DC_MONITOR_BBOX": "8.5,44.7,11.4,46.6"})
    assert zone.summary(s, feats, z)["declared_comparison"] == {"performed": True}


@pytest.mark.parametrize("lang, says", [
    ("it", ("dichiarati dai gestori, non misurati", "troppo pochi", "Non vuol dire che non esistano", "non dimostra")),
    ("en", ("declared by operators, not measured", "too few", "does not mean none exist", "does not prove"))])
def test_the_texts_do_not_present_the_comparison_as_proof(lang, says):
    d = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    text = " ".join(v for k, v in d.items() if k.startswith("compare."))
    assert all(x in text for x in says)
    used = set(re.findall(r'"(compare\.[a-zA-Z]+)"', (ROOT / "web/app.js").read_text(encoding="utf-8")
                          + (ROOT / "web/index.html").read_text(encoding="utf-8")))
    assert used | {"compare.power", "compare.energy"} == {k for k in d if k.startswith("compare.")}
