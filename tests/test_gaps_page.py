"""Pagina delle lacune per territorio (issue #113): conteggi con Node, pacchetti per paese, testi e indirizzi."""
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
PACKS = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (WEB / "countries").glob("*.json")}
LANGS = ("it", "en")


def node(expr: str, *args):
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    script = ("import(process.argv[1]).then((m) => { const a = JSON.parse(process.argv[2]);"
              f" console.log(JSON.stringify({expr})); }})")
    out = subprocess.run([exe, "--input-type=module", "-e", script, (WEB / "gaps.js").as_uri(), json.dumps(args)],  # noqa: S603
                         capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


def site(region=None, town=None, checks=None, **p):
    area = {"region": region and {"name": region, "code": "IT-" + region}, "province": None,
            "municipality": town and {"name": town, "code": None}}
    v = checks and {"building": {"result": checks[0]}, "no2": {"result": checks[1]}}
    return {"properties": {"kind": "building", "operator": "X", "onsite_generation": None, "declared": None,
                           "place": area if region else None, "verification": v, **p}}


def test_gaps_are_counted_from_the_sites():
    feats = [site(checks=("non_verificabile", "non_verificabile"), kind="point", operator=None),
             site(checks=("compatibile", "non_verificabile"), declared={"status": "used"},
                  onsite_generation={"by_class": {"combustione": 1}}),
             site(declared={"status": "excluded"})]
    assert node("m.gaps(a[0], 'IT')", feats) == {
        "sites": 3, "checked": 2, "n": {"power": 2, "energy": 3, "operator": 1, "size": 1, "generators": 2, "building": 1, "air": 2}}


def test_areas_are_grouped_by_code_or_name():
    feats = [site("B", "z"), site("A", "x"), site("A", "y"), site("A", "x"), site(), {"properties": {}}]
    got = node("[m.regions(a[0]).map((r) => [r.key, r.feats.length]),"
               " m.municipalities(m.regions(a[0])[0].feats).map((r) => [r.key, r.feats.length]),"
               " m.unplaced(a[0]).length]", feats)
    assert got == [[["IT-A", 3], ["IT-B", 1]], [["x", 2], ["y", 1]], 2]


def test_without_a_region_the_province_is_the_area():
    f = {"properties": {"place": {"region": None, "province": {"name": "County Dublin", "code": "IE-D"},
                                  "municipality": {"name": "South Dublin"}}}}
    assert node("[m.regions([a[0]])[0].key, m.unplaced([a[0]]).length, m.siteHash(a[0].properties, 'IE')]", f) == [
        "IE-D", 0, "#IE/IE-D/South%20Dublin"]


def test_estimate_says_what_it_includes_and_never_reads_as_zero():
    """Il totale del paese comprende potenza non attribuita; un territorio di soli siti smentiti non ha una stima."""
    zero = {"low": 0, "central": 0, "high": 0}
    ok = {"properties": {"it_mw": {"low": 1, "central": 2, "high": 3}, "tco2_y": {"low": 10, "central": 20, "high": 30}}}
    no = {"properties": {"it_mw": zero, "tco2_y": zero, "verification": {"status": "smentito"}}}
    s = {"total_mtco2_y": {"low": 1, "central": 2, "high": 3}, "unattributed_it_mw": 5}
    whole, one, denied = node("[m.estimate(a[0], a[0], a[1], false), m.estimate([a[0][0]], a[0], a[1], true),"
                              " m.estimate([a[0][1]], a[0], a[1], true)]", [ok, no], s)
    assert whole == {"low": 1e6, "central": 2e6, "high": 3e6, "excluded": 1, "none": False, "extra": True}
    assert one == {"low": 10, "central": 20, "high": 30, "excluded": 0, "none": False, "extra": False}
    assert denied["none"] and denied["excluded"] == 1


def test_address_round_trip_and_bad_values():
    assert node("m.parseHash(m.makeHash('IT', 'IT-32', 'San Donà/x'))") == {
        "country": "IT", "region": "IT-32", "municipality": "San Donà/x"}
    assert node("[m.makeHash('IT', '', 'x'), m.siteHash({}, 'FR')]") == ["#IT", "#FR"]
    assert node("m.parseHash('#%E0%A4%A')") == {"country": None, "region": "", "municipality": ""}
    assert node("m.parseHash('#constructor')")["country"] is None


def test_every_country_has_a_pack():
    assert node("['IT', 'FR', 'US'].map(m.packFor)") == ["IT", "EU", "other"]
    assert set(PACKS) == set(node("m.PACKS")) | {"EU", "other"}


def _texts(x):
    if isinstance(x, dict):
        if set(x) == set(LANGS):
            yield x
        else:
            for v in x.values():
                yield from _texts(v)
    elif isinstance(x, list):
        for v in x:
            yield from _texts(v)


@pytest.mark.parametrize("name", sorted(PACKS))
def test_pack_is_complete_and_cites_official_texts(name):
    p = PACKS[name]
    assert p["country"] == name and date.fromisoformat(p["checked_at"])
    assert all(v.strip() and "<" not in v for t in _texts(p) for v in t.values())
    for lang, no in {"it": ("non ", "nessun"), "en": ("not ", "cannot", "no ", "never")}.items():
        for text in (t[lang].lower() for t in _texts(p)):
            for m in re.finditer(r"conferm|misur|confirm|measur", text):
                assert any(n in text[max(0, m.start() - 40):m.start()] for n in no), text
    laws = [law for h in p["holders"] for law in h.get("request_laws", []) + [x for i in h["items"] for x in i.get("laws", [])]]
    official = r"https://(www\.normattiva\.it|eur-lex\.europa\.eu|va\.mite\.gov\.it)/"
    for law in laws:
        for url in [law["url"]] if isinstance(law["url"], str) else law["url"].values():
            assert re.match(official, url), url
    assert bool(laws) == (name != "other")
    for h in p["holders"]:
        r = h["request"]
        if isinstance(r, str):
            assert p["lang"] and p["country"] not in ("EU", "other")          # testo nella lingua dell'ente
        else:
            assert set(re.findall(r"\{\w+\}", r["it"])) == set(re.findall(r"\{\w+\}", r["en"]))
        for text in [r] if isinstance(r, str) else r.values():
            assert set(re.findall(r"\{(\w+)\}", text)) <= {"region", "municipality", "country"}


def test_a_public_register_always_has_its_proof():
    for p in PACKS.values():
        for code, r in p.get("registers", {}).items():
            assert re.fullmatch(p["country"] + r"-\w+", code)
            assert r["status"] == "public" and r["url"].startswith("https://") and date.fromisoformat(r["checked_at"]) and r["note"]


def test_an_unverified_register_is_never_called_absent():
    for lang in LANGS:
        d = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert ("Non vuol dire che non ci sia" if lang == "it" else "does not mean there is none") in d["gaps.regUnknownText"]


def test_page_is_linked_from_map_and_card():
    assert 'href="lacune.html"' in (WEB / "index.html").read_text(encoding="utf-8")
    assert '"lacune.html" + siteHash(p' in (WEB / "app.js").read_text(encoding="utf-8")
