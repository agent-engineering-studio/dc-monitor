"""Pagina «Cosa manca» per territorio (issue #113 e #177): conteggi con Node, pacchetti per paese, testi e indirizzi."""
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


SUMMARY = {"cited": {}, "air_stations": {"performed": True}, "source_searches": [
    {"scope": "*", "datum": "energy", "status": "pubblico_non_riusabile", "url": "https://e.org/e", "note": "n"},
    {"scope": "w1", "datum": "energy", "status": "non_trovato", "url": "https://e.org/t", "note": "t"},
    {"scope": "w2", "datum": "energy", "status": "non_trovato", "url": "https://e.org/t", "note": "t"},
    {"scope": "*", "datum": "list", "status": "non_trovato", "url": "https://e.org/l", "note": "l"}],
    "sources": [{"url": "https://www.openstreetmap.org/copyright", "name": "OSM", "read_at": "2026-12-25"},
                {"url": "https://example.org/data_reference/declared_power.csv", "name": "P", "read_at": "2026-12-25"}]}


def test_gaps_are_counted_from_the_sites():
    feats = [site(checks=("non_verificabile", "non_verificabile"), kind="point", operator=None),
             site(checks=("compatibile", "non_verificabile"), declared={"status": "used"},
                  onsite_generation={"by_class": {"combustione": 1}}),
             site(id="w1", declared={"status": "excluded", "source_url": "https://e.org/p"})]
    g = node("m.gaps(a[0], a[1])", feats, SUMMARY)
    assert (g["sites"], g["checked"], g["building"], g["air"]) == (3, 2, 1, 2)
    assert {k: v["missing"] for k, v in g["data"].items()} == {
        "power": 2, "energy": 3, "generators": 3, "ground_air": 3, "size": 1, "opening": 3, "operator": 1, "list": 1}
    assert g["data"]["power"]["states"] == {"partial": 1, "unsearched": 1}
    assert g["data"]["energy"]["states"] == {"closed": 2, "notfound": 1}
    assert g["data"]["list"]["states"] == {"notfound": 1}


def test_an_old_snapshot_says_neither_searched_nor_missing_what_it_never_read():
    g = node("m.gaps(a[0], {})", [site(kind="point")])
    assert set(g["data"]) == {"power", "energy", "generators", "size", "operator", "list"}
    assert all(v["states"] == {} for v in g["data"].values())


def test_where_we_looked_counts_only_the_sites_whose_state_comes_from_there():
    feats = [site("Lombardia", "Voghera", id="w1", name="Uno"), site(id="w2", name=""), site(id="w9"),
             site(id="w8", declared_energy={"status": "excluded", "source_url": "https://e.org/x"})]
    got = node("m.searchesFor(a[1], 'energy', a[0]).map((r) => [r.url, r.n, r.names])", feats, SUMMARY)
    assert got == [["https://e.org/t", 2, ["Uno (Voghera)", "w2"]], ["https://e.org/e", 1, []]]
    assert node("m.searchesFor(a[1], 'list', a[0]).map((r) => [r.url, r.n])", feats, SUMMARY) == [["https://e.org/l", 0]]


def test_a_station_without_a_mean_is_never_denied():
    """Melegnano: la centralina c'è, a 1,5 km, ma senza media valida. La nota «nessuna entro 10 km» vale per altri siti."""
    s = {**SUMMARY, "source_searches": [{"scope": "IT-Lombardia", "datum": "ground_air", "status": "non_trovato", "url": "u", "note": "n"}]}
    assert node("m.searchesFor(a[1], 'ground_air', [a[0]])", site("Lombardia", air_station={"no2_ug_m3": None}), s) == []
    assert node("m.searchesFor(a[1], 'ground_air', [a[0]])[0].n", site("Lombardia"), s) == 1


def test_available_data_carry_their_source():
    feats = [site(declared={"status": "used"}), site(kind="point", operator=None)]
    got = {x["datum"]: (x["n"], [s["name"] for s in x["sources"]]) for x in node("m.available(a[0], a[1])", feats, SUMMARY)}
    cal = {"url": "https://example.org/data_reference/calibration_sites.csv", "name": "C"}
    both = {**SUMMARY, "sources": [*SUMMARY["sources"], cal]}
    who = "m.available(a[0], a[1]).find((x) => x.datum === 'operator').sources.map((x) => x.name)"
    assert node(who, feats, both) == ["OSM"]                     # nessun nome viene da una fonte citata
    assert node(who, [site(operator="", cited={"operator": {"value": "Eni", "site_link": "certo"}})], both) == ["C"]
    assert got == {"position": (2, ["OSM"]), "size": (1, ["OSM"]), "operator": (1, ["OSM"]), "power": (1, ["P"])}


def test_every_region_with_a_site_says_who_authorises_and_where_we_looked():
    sites = json.loads((WEB.parent / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    codes = {f["properties"]["place"]["region"]["code"] for f in sites}
    assert codes <= set(PACKS["IT"]["registers"]) and codes <= set(PACKS["IT"]["recipients"]["authority"]["regions"])


# Un riquadro che di Voghera vede un sito su tre e di Siziano tutti e due: la regione è tagliata, un Comune sì e uno no.
BOX = {"zone": {"areas": {"IT-Lombardia": {"sites": 5, "municipalities": {"Voghera": 3, "Siziano": 2}},
                          "IT-Liguria": {"sites": 1, "municipalities": {}}}}}


def test_a_territory_cut_by_the_box_says_how_many_sites_it_shows():
    cover = "a[1].map((x) => m.coverage(a[0], ...x))"
    assert node(cover, BOX, [[3, "IT-Lombardia"], [1, "IT-Lombardia", "Voghera"], [2, "IT-Lombardia", "Siziano"],
                             [1, "IT-Liguria"], [1, "IT-Altrove"], [3, ""]]) == [
        {"n": 3, "of": 5}, {"n": 1, "of": 3}, None, None, None, None]
    # senza riquadro, o con un riepilogo di prima, la pagina resta com'era
    assert node("a.map((s) => m.coverage(s, 1, 'IT-Lombardia'))", {}, {"zone": None}, {"zone": {}}) == [None] * 3


def test_the_page_never_says_not_mapped_of_what_is_outside_the_box():
    js, html = ((WEB / f).read_text(encoding="utf-8") for f in ("cosa-manca.js", "cosa-manca.html"))
    assert 't(s.zone ? "gaps.othersZone" : "gaps.others")' in js and all(f'id="{i}"' in html for i in ("gaps-box", "gaps-part"))
    assert "gaps.partMore" in js
    for lang, hint in {"it": "possono averne fuori", "en": "some outside it"}.items():
        assert hint in json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))["gaps.othersZone"]


def test_areas_are_grouped_by_code_or_name():
    feats = [site("B", "z"), site("A", "x"), site("A", "y"), site("A", "x"), site(), {"properties": {}}]
    got = node("[m.regions(a[0]).map((r) => [r.key, r.feats.length]),"
               " m.municipalities(m.regions(a[0])[0].feats).map((r) => [r.key, r.feats.length]),"
               " m.unplaced(a[0]).length]", feats)
    assert got == [[["IT-A", 3], ["IT-B", 1]], [["x", 2], ["y", 1]], 2]


def test_without_a_region_the_province_is_the_area():
    f = {"properties": {"place": {"region": None, "province": {"name": "County Dublin", "code": "IE-D"},
                                  "municipality": {"name": "South Dublin"}}}}
    assert node("[m.regions([a[0]])[0].key, m.unplaced([a[0]]).length, m.placeHash(a[0].properties, 'IE')]", f) == [
        "IE-D", 0, "#IE/IE-D/South%20Dublin"]


def test_estimate_says_what_it_includes_and_never_reads_as_zero():
    """Il totale del paese comprende potenza non attribuita; un territorio di soli siti smentiti non ha una stima."""
    zero = {"low": 0, "central": 0, "high": 0}
    ok = {"properties": {"it_mw": {"low": 1, "central": 2, "high": 3}, "tco2_y": {"low": 10, "central": 20, "high": 30}}}
    no = {"properties": {"it_mw": zero, "tco2_y": zero, "verification": {"status": "smentito"}}}
    s = {"total_mtco2_y": {"low": 1, "central": 2, "high": 3}, "unattributed_it_mw": 5}
    whole, one, denied = node("[m.estimate(a[0], a[0], a[1], false), m.estimate([a[0][0]], a[0], a[1], true),"
                              " m.estimate([a[0][1]], a[0], a[1], true)]", [ok, no], s)
    assert whole == {"low": 1e6, "central": 2e6, "high": 3e6, "excluded": 1, "idle": 0, "none": False, "extra": True}
    assert one == {"low": 10, "central": 20, "high": 30, "excluded": 0, "idle": 0, "none": False, "extra": False}
    assert denied["none"] and denied["excluded"] == 1
    later = {"properties": {"it_mw": zero, "tco2_y": zero, "service": {"state": "aperto_dopo"}}}
    e = node("m.estimate(a[0], a[0], a[1], true)", [later], s)
    assert e["none"] and (e["idle"], e["excluded"]) == (1, 0)


def test_address_round_trip_and_bad_values():
    assert node("m.parseHash(m.makeHash('IT', 'IT-32', 'San Donà/x'))") == {
        "country": "IT", "region": "IT-32", "municipality": "San Donà/x"}
    assert node("[m.makeHash('IT', '', 'x'), m.siteHash({}, 'FR')]") == ["#IT", "#FR"]
    assert node("m.parseHash('#%E0%A4%A')") == {"country": None, "region": "", "municipality": ""}
    assert node("m.parseHash('#constructor')")["country"] is None


def test_page_can_open_on_one_site():
    """Issue #172: stesso numero della scheda, stessa stima della scheda."""
    assert node("m.parseHash(m.siteHash({id: 'w12'}, 'IT'))") == {"country": "IT", "region": "", "municipality": "", "site": "w12"}
    p = site("Lombardia", "Milano", id="w12", name="Uno", operator="Rete", osm_url="https://www.openstreetmap.org/way/12",
             tco2_y={"low": 1, "central": 2, "high": 9}, declared={"status": "excluded", "source_url": "https://e.org/p"})
    g = node("m.gaps([a[0]], a[1]).data", p, SUMMARY)
    script = "import(process.argv[1]).then((m) => console.log(JSON.stringify(m.missingOf(...JSON.parse(process.argv[2])))))"
    args = [shutil.which("node"), "-e", script, (WEB / "facts.js").as_uri(), json.dumps([p["properties"], SUMMARY])]
    card = json.loads(subprocess.run(args, capture_output=True, text=True, check=True).stdout)  # noqa: S603
    assert [k for k, v in g.items() if v["missing"] and k != "list"] == card and "power" in card
    assert node("m.siteEstimate(a[0])", p["properties"]) == {
        "low": 1, "central": 2, "high": 9, "excluded": 0, "idle": 0, "none": False, "extra": False}
    idle = {**p["properties"], "service": {"state": "aperto_dopo"}, "tco2_y": {"low": 0, "central": 0, "high": 0}}
    assert node("m.siteEstimate(a[0])", idle)["none"]


def test_published_sites_have_the_same_count_on_card_and_page():
    data = WEB.parent / "pages" / "data"
    feats, summary = (json.loads((data / f).read_text(encoding="utf-8")) for f in ("sites_IT.geojson", "summary_IT.json"))
    # gaps.js riesporta `shown`: qui serve missingOf, la funzione della scheda, sugli stessi siti
    script = ("Promise.all(process.argv.slice(1, 3).map((x) => import(x))).then(([G, F]) => { let raw = '';"
              " process.stdin.on('data', (d) => raw += d)"
              ".on('end', () => { const [f, s] = JSON.parse(raw); console.log(JSON.stringify(f.map((x) => [F.missingOf(x.properties, s),"
              " Object.entries(G.gaps([x], s).data).filter(([k, d]) => d.missing && k !== 'list').map(([k]) => k)]))); }); })")
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    out = subprocess.run([exe, "-e", script, (WEB / "gaps.js").as_uri(), (WEB / "facts.js").as_uri()],  # noqa: S603
                         input=json.dumps([feats["features"], summary]), capture_output=True, text=True, check=True, timeout=30)
    pairs = json.loads(out.stdout)
    assert len(pairs) == len(feats["features"]) > 0 and all(card == page for card, page in pairs)


def test_unknown_site_and_what_would_narrow_the_range():
    f = [site("Lombardia", "Milano", id="w12")]
    assert node("[m.siteOf(a[0], 'w999'), m.siteOf(a[0], ''), m.siteOf(a[0], 'w12').properties.id]", f) == [None, None, "w12"]
    used = {"status": "used"}
    assert node("a.map(m.narrowing)", {}, {"declared": used}, {"declared_energy": used}, {"declared": used, "declared_energy": used}) == [
        "gaps.narrow.both", "gaps.narrow.energy", "gaps.narrow.power", None]
    js = (WEB / "cosa-manca.js").read_text(encoding="utf-8")
    assert '(unused(p) || {}).limits' in js and '"gaps.cap" : "gaps.unused"' in js      # un massimo usato non è «non usato»


def test_every_country_has_a_pack():
    assert node("['IT', 'FR', 'DE', 'US'].map(m.packFor)") == ["IT", "FR", "EU", "other"]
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
    laws = [x for part in ("recipients", "data") for h in p[part].values() for x in h.get("laws", [])]
    # aida.ineris.fr è il sito delle norme ambientali dell'ente pubblico francese Ineris
    official = (r"https://(www\.normattiva\.it|eur-lex\.europa\.eu|va\.mite\.gov\.it|aida\.ineris\.fr|www\.data\.gouv\.fr"
                r"|www\.service-public\.gouv\.fr|www\.ecologie\.gouv\.fr|www\.drieat\.ile-de-france\.developpement-durable\.gouv\.fr)/")
    for law in laws:
        for url in [law["url"]] if isinstance(law["url"], str) else law["url"].values():
            assert re.match(official, url), url
    assert bool(laws) == (name != "other")
    known = set(node("m.DATA")) | {"list"}
    assert set(p["data"]) <= known - {"operator"} and {d["recipient"] for d in p["data"].values()} == set(p["recipients"])
    # niente lettere (issue #177): di ogni dato si dice chi lo ha, non come chiederlo
    assert "request" not in p and all(set(r["holder"]) == set(LANGS) for r in p["recipients"].values())
    assert not {"ask", "basis"} & {k for d in p["data"].values() for k in d}


def test_a_public_register_always_has_its_proof():
    for p in PACKS.values():
        for code, r in p.get("registers", {}).items():
            assert re.fullmatch(p["country"] + r"-\w+", code)
            assert r["status"] in ("public", "unverified") and r["url"].startswith("https://")
            assert date.fromisoformat(r["checked_at"]) and r["note"]
            if r["status"] == "unverified":                 # dove si è cercato, mai che il registro non c'è
                assert "non esist" not in r["note"]["it"] and re.search("Abbiamo cercato|In quella pagina", r["note"]["it"])
        for code, r in p["recipients"].get("authority", {}).get("regions", {}).items():
            assert re.fullmatch(p["country"] + r"-\w+", code)
            assert r["who"] and r["url"].startswith("https://") and date.fromisoformat(r["checked_at"])


def test_an_unverified_register_is_never_called_absent():
    for lang in LANGS:
        d = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert ("Non vuol dire che non ci sia" if lang == "it" else "does not mean there is none") in d["gaps.regUnknownText"]


def test_page_is_linked_from_map_and_card():
    assert 'href="cosa-manca.html"' in (WEB / "index.html").read_text(encoding="utf-8")
    assert '"cosa-manca.html" + siteHash(p' in (WEB / "app.js").read_text(encoding="utf-8")


def test_every_datum_and_state_has_its_texts():
    for lang in LANGS:
        d = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for k in [*node("m.DATA"), "list"]:
            assert {"datum." + k, "gaps.weight." + k} <= set(d)
        assert "datum.position" in d
        states = " ".join(d["state.datum." + x] for x in ("partial", "closed", "notfound", "unsearched", "missing")).lower()
        assert "esist" not in states and "exist" not in states


def test_the_repealed_air_quality_decree_is_no_longer_cited():
    """Il D.Lgs 229/2026 abroga il D.Lgs 155/2010 dal 29 dicembre 2026."""
    for f in [*WEB.glob("*.html"), *(WEB / "countries").glob("*.json")]:
        assert "2010-08-13;155" not in f.read_text(encoding="utf-8"), f.name


def test_the_old_address_keeps_language_territory_and_site():
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    for tail in ("", "?lang=en#IT/IT-25/015146", "?lang=it#IT/sito/w86005985"):
        q, h = tail.split("#")[0], "#" + tail.split("#")[1] if "#" in tail else ""
        js = f"const location={{search:{json.dumps(q)},hash:{json.dumps(h)},replace:(u)=>console.log(u)}};"
        out = subprocess.run([exe, "-e", js + (WEB / "lacune.js").read_text(encoding="utf-8")],  # noqa: S603
                             capture_output=True, text=True, check=True, timeout=30)
        assert out.stdout.strip() == "cosa-manca.html" + tail
    page = (WEB / "lacune.html").read_text(encoding="utf-8")
    assert 'src="lacune.js"' in page and 'href="cosa-manca.html?lang=it"' in page and 'href="cosa-manca.html?lang=en"' in page


def test_no_page_mentions_letters_or_the_word_template():
    """Issue #177: restano il file Excel, il registro open data e la segnalazione di una fonte."""
    root = WEB.parent
    files = [*WEB.glob("*.html"), *WEB.glob("*.js"), *(WEB / "i18n").glob("*.json"), *(root / "docs").rglob("*.md"),
             *root.glob("README*.md"), *(root / "pipeline").glob("*.py")]
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"richiesta-dati|data-request|request_template|\.docx|modello Word|Word template", text), f
        if f.name not in ("lacune.html", "lacune.js"):
            assert "lacune.html" not in text, f
    page = (WEB / "cosa-manca.html").read_text(encoding="utf-8")
    assert all(f'id="{x}"' in page for x in ("excel", "report")) and "gaps.registerHref" in page


@pytest.mark.parametrize("lang", ["it", "en"])
def test_explanations_hold_for_known_values_too(lang):
    """La riga di un dato si apre anche dove il dato è noto: la spiegazione non può dire che non si conosce."""
    d = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    for k in ("size", "power", "energy", "operator", "opening", "ground_air"):
        assert not re.search("non si conosce|is unknown|oggi la potenza|today power", d["gaps.weight." + k]), k
    # la potenza uguale per tutti vale solo senza superficie e senza potenza dichiarata (es. Leonardo, un punto con 1,85 MW)
    assert ("mancano tutte e due" if lang == "it" else "both are missing") in d["gaps.weight.size"]


# ---------- limiti del satellite e OpenStreetMap (issue #183) ----------

def test_published_causes_add_up_to_the_limits():
    feats = json.loads((WEB.parent / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    slim = [{"properties": {"verification": f["properties"]["verification"]}} for f in feats]
    b, a, g = node("[m.blindCauses(a[0], 'building'), m.blindCauses(a[0], 'air'), m.gaps(a[0], {})]", slim)
    assert sum(x["n"] for x in b) == g["building"] and sum(x["n"] for x in a) == g["air"]
    blind = [f["properties"] for f in feats if f["properties"]["verification"]["building"]["result"] == "non_verificabile"]
    assert {x["cause"]: x["n"] for x in b}["point"] == sum(p["kind"] == "point" for p in blind)
    for lang in LANGS:
        words = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for k, rows in (("building", b), ("air", a)):
            assert all(words[f"gaps.{w}.{k}.{x['cause']}"] for x in rows for w in ("cause", "close"))


@pytest.mark.parametrize("kind, reason, cause", [
    ("building", "site mapped as a point, without footprint", "point"), ("building", "footprint below 1000 m²", "small"),
    ("building", "mixed surface, neither vegetated nor built", "other"), ("building", "Copernicus service unavailable: 503", "other"),
    ("air", "estimated power below 20 MW: signal below sensitivity", "weak"),
    ("air", "opening date cannot be derived from the observed period", "time"),
    ("air", "not enough months before or after opening", "time"),
    ("air", "in service since 2016-12: there are no observed months before start-up", "time"),
    ("air", "outside the 25 largest sites observed", "other"), ("air", "site refuted", "refuted"), ("air", None, "other")])
def test_every_reason_has_its_cause(kind, reason, cause):
    p = {"verification": {{"air": "no2"}.get(kind, kind): {"result": "non_verificabile", "reason_en": reason}}}
    assert node("m.blindCause(a[0], a[1])", p, kind) == cause
    seen = {"verification": {"building": {"result": "compatibile"}, "no2": {"result": "anomalia"}}}
    assert node("m.blindCause(a[0], a[1])", seen, kind) is None


def test_the_reasons_tested_are_those_the_check_writes():
    text = (WEB.parent / "pipeline" / "verify.py").read_text(encoding="utf-8")
    for words in ("site mapped as a point", "footprint below", "signal below sensitivity", "opening date cannot be derived",
                  "not enough months"):
        assert words in text


def test_built_and_osm_counts_stay_silent_on_an_old_snapshot():
    assert node("[m.builtCounts(a), m.osmGaps(a)]", site()) == [None, None]
    r = {"result": "presente", "year": 2020}
    fs = [site(built={"land_cover": r, "height": {"result": "non_coperto", "year": 2021}}, osm_missing=["outline", "levels"],
               osm_candidates=[{"contains": True}, {"contains": False}]),
          site(built={"land_cover": {**r, "result": "non_letto"}}, osm_missing=["outline"], osm_candidates=[{"contains": False}]),
          site(osm_missing=["outline"], osm_candidates=[]), site(osm_missing=["outline"]), site(osm_missing=[])]
    b, o = node("[m.builtCounts(a), m.osmGaps(a)]", *fs)
    assert b["land_cover"] == {"of": 2, "year": 2020, "n": {"presente": 1, "non_letto": 1}} and b["height"]["n"] == {"non_coperto": 1}
    assert (o["of"], len(o["sites"]), o["looked"], o["inside"], o["near"]) == (5, 4, 3, 1, 1)
    assert o["items"] == [{"item": "outline", "n": 4}, {"item": "levels", "n": 1}]


def test_edit_link_opens_the_object_and_refuses_other_ids():
    links = node("a.map(m.osmLinks)", "n12", "w3", "r4", "x5", "w3&x=1", None)
    good = [f"https://www.openstreetmap.org/edit?{k}" for k in ("node=12", "way=3", "relation=4")]
    assert [x and x["edit"] for x in links] == good + [None] * 3
    page, js = ((WEB / f).read_text(encoding="utf-8") for f in ("cosa-manca.html", "cosa-manca.js"))
    assert 'data-i18n="gaps.osm.rules"' in page and "own.edit" in js


@pytest.mark.parametrize("lang", LANGS)
def test_weak_air_signal_says_what_can_be_looked_at_instead(lang):
    text = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))["gaps.close.air.weak"]
    assert all(w in text for w in {"it": ("Copernicus", "non si può", "centralina", "dichiarati", "registri"),
                                   "en": ("Copernicus", "cannot", "ground station", "declared", "registers")}[lang])
