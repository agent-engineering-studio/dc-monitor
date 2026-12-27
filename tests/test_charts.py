"""Grafici di «Cosa manca» e del riquadro della mappa (issue #177): funzioni pure provate con Node, anche sui dati pubblicati."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from pipeline import workbook

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SITES, IT = (json.loads((ROOT / "pages" / "data" / f).read_text(encoding="utf-8")) for f in ("sites_IT.geojson", "summary_IT.json"))
FEATS = SITES["features"]


def node(expr, *args):
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    script = ("import(process.argv[1]).then((m) => { let raw = ''; process.stdin.on('data', (d) => raw += d).on('end', () => {"
              f" const a = JSON.parse(raw); console.log(JSON.stringify({expr})); }}); }})")
    out = subprocess.run([exe, "--input-type=module", "-e", script, (WEB / "charts.js").as_uri()],  # noqa: S603
                         input=json.dumps(args), capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


def site(central=10, **p):
    return {"properties": {"id": "w1", "name": "Uno", "kind": "building", "operator": "X", "confidence": "media",
                           "it_mw": {"low": 1, "central": 2, "high": 3}, "mwh_y": {"low": 1, "central": 2, "high": 3},
                           "tco2_y": {"low": central / 2, "central": central, "high": central * 2}, **p}}


S = {"carbon_intensity_g_kwh": 300, "assumptions": {"load_factor": {"low": .3, "central": .5, "high": .7},
                                                   "pue": {"low": 1.2, "central": 1.5, "high": 1.8}}, "source_searches": []}
USED = {"status": "used"}


def test_each_bar_adds_up_to_the_sites():
    bars = node("m.datumBars(a[0], a[1])", FEATS, IT)
    assert len(bars) == 7 and all(sum(n for _, n in b["parts"]) == len(FEATS) for b in bars)
    assert [b["known"] for b in bars] == sorted((b["known"] for b in bars), reverse=True)
    assert all(dict(b["parts"]).get("known", 0) == b["known"] for b in bars)


def test_an_old_snapshot_says_missing_and_not_unsearched():
    bars = {b["datum"]: b["parts"] for b in node("m.datumBars(a[0], {})", [site(kind="point")])}
    assert bars["size"] == [["missing", 1]] and bars["operator"] == [["known", 1]]


def test_the_grid_has_the_same_counts_as_the_bars():
    grid, bars = node("[m.regionGrid(a[0], a[1]), m.datumBars(a[0], a[1])]", FEATS, IT)
    assert grid["data"] == [b["datum"] for b in bars] and sum(r["total"] for r in grid["rows"]) == len(FEATS)
    assert [sum(r["known"][i] for r in grid["rows"]) for i in range(7)] == [b["known"] for b in bars]


def test_boxes_say_where_each_value_comes_from():
    kinds = "((c) => c && [c.energy, c.boxes.map((b) => [b.box, b.from])])(m.calcBoxes(a[0], a[1]))"
    rest = [["cooling", "assumption"], ["grid", "published"]]
    assert node(kinds, [site()], S) == [0, [["power", "estimated"], ["servers", "assumption"], *rest]]
    assert node(kinds, [site(declared=USED)], S)[1][0] == ["power", "declared"]
    assert node(kinds, [site(), site(declared={**USED, "pue": 1.3})], S)[1][::2] == [["power", "mixed"], ["cooling", "mixed"]]
    # con il consumo dichiarato potenza, uso e raffreddamento non servono
    assert node(kinds, [site(declared=USED, declared_energy=USED)], S) == [1, [["energy", "declared"], ["grid", "published"]]]
    assert node(kinds, [site(service={"state": "aperto_dopo"})], S) is None
    grid = node("m.calcBoxes(a[0], a[1]).boxes.at(-1).span", [site(ci_g_kwh=50), site()], S)
    assert grid == {"low": 50, "high": 300}


def test_the_pair_is_the_estimated_site_closest_in_size():
    real = site(100, id="w1", name="Vero", declared_energy=USED)
    far, near, point = site(1000, name="Lontano"), site(130, name="Vicino"), site(100, name="Punto", kind="point")
    names = "((p) => p && [p.declared.name, p.estimated.name])(m.pair(a[0]))"
    assert node(names, [far, real, near, point, site(100, name="")]) == ["Vero", "Vicino"]
    assert node(names, [far, near]) is None and node(names, [real]) is None


def test_classes_of_the_map_follow_the_missing_data():
    got = node("a[0].map((f) => [m.knownCount(f.properties, a[1]), m.knownClass(f.properties, a[1])])", FEATS, IT)
    assert all(c == str(min(4, n)) for n, c in got) and len(got) == len(FEATS)
    assert sum(n for n, _ in got) == sum(b["known"] for b in node("m.datumBars(a[0], a[1])", FEATS, IT))


def test_region_totals_are_those_of_the_region():
    got = node("m.regionTotals(a[0], a[1])", FEATS, IT)
    assert sum(r["sites"] for r in got["rows"]) + got["lost"] == len(FEATS)
    assert [r["tco2"]["central"] for r in got["rows"]] == sorted((r["tco2"]["central"] for r in got["rows"]), reverse=True)
    top, exe = got["rows"][0], shutil.which("node")
    script = ("import(process.argv[1]).then((m) => { let raw = ''; process.stdin.on('data', (d) => raw += d).on('end', () => {"
              " const [f, s, k] = JSON.parse(raw); console.log(JSON.stringify(m.summaryOf(s, f, { regione: k }).total_mtco2_y)); }); })")
    out = subprocess.run([exe, "--input-type=module", "-e", script, (WEB / "territory.js").as_uri()],  # noqa: S603
                         input=json.dumps([FEATS, IT, top["key"]]), capture_output=True, text=True, check=True, timeout=30)
    assert {k: v / 1e6 for k, v in top["tco2"].items()} == pytest.approx(json.loads(out.stdout))


def test_a_region_without_an_estimate_is_not_zero():
    zero = {"low": 0, "central": 0, "high": 0}
    place = {"region": {"name": "R", "code": "IT-1"}}
    lost = site()
    got = node("m.regionTotals(a[0], a[1])", [site(tco2_y=zero, it_mw=zero, place=place, service={"state": "aperto_dopo"}), lost], S)
    assert got["rows"][0]["none"] and got["lost"] == 1


def test_a_span_stays_on_its_scale():
    assert node("m.spanAt({low: 25, central: 50, high: 100}, 200)") == {"left": 12.5, "width": 37.5, "mid": 25}
    assert node("m.spanAt({low: 0, central: 0, high: 0}, 0)") == {"left": 0, "width": 0, "mid": 0}


def test_the_no2_layer_is_only_with_the_air_view():
    js, html = ((WEB / f).read_text(encoding="utf-8") for f in ("app.js", "index.html"))
    assert node('[["country", "zone"], ["country", "known"], ["world", "zone"]].map((x) => m.showsNo2(...x))') == [True, False, False]
    assert js.count("!showsNo2(mode, tint)") == 2 and 'tint = "known";' in js and "setupTint();" in js
    assert re.search(r'id="no2-box"[^>]* hidden', html) and 'data-tint="known" aria-pressed="true"' in html
    for lang, no in {"it": "non quanto inquina", "en": "not how much it pollutes"}.items():
        assert no in json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))["known.hint"]


def test_excel_still_says_whom_the_data_belong_to():
    """R14: i file dei dati leggono ancora i titoli del pacchetto."""
    rows = workbook.missing_rows(FEATS, IT, "it")
    assert {r[4] for r in rows} >= {"Al gestore", "Al Comune"}
