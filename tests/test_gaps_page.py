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


def ask(feats, chosen, place=None, pack="IT", lang="it"):
    return node("m.letters(a[0])", {"pack": PACKS[pack], "summary": SUMMARY, "feats": feats, "chosen": chosen, "place": place,
                                    "country": "Italia", "lang": lang})


SITES = [site("Lombardia", "Voghera", id="w1", name="Uno", operator="TIM", osm_url="https://www.openstreetmap.org/way/1"),
         site("Lombardia", "Siziano", id="w2", name="", operator="Aruba", osm_url="https://www.openstreetmap.org/way/2"),
         site("Lombardia", "Siziano", id="w3", name="Tre", operator=None, osm_url="https://www.openstreetmap.org/way/3")]


def test_each_datum_goes_to_its_recipient():
    got = ask(SITES, ["power", "energy", "generators"])
    assert [(x["recipient"], x["data"]) for x in got] == [("operator", ["power", "energy"]), ("authority", ["generators"])]
    one, two = (x["letters"][0]["text"] for x in got)
    assert "131/2024" in one and "195/2005" not in one and "potenza" in one
    assert "195/2005" in two and "131/2024" not in two and "potenza termica" in two
    assert "nel territorio di vostra competenza" in two and "Uno" not in one + two
    assert one.split("\n")[0] == two.split("\n")[0] and one.split("\n")[-1] == two.split("\n")[-1]


def test_with_an_area_each_operator_gets_only_its_own_sites():
    [x] = ask(SITES, ["power"], "Lombardia")
    assert [y["name"] for y in x["letters"]] == ["Aruba", "TIM"] and x["skipped"] == 1
    aruba, tim = (y["text"] for y in x["letters"])
    assert "way/2" in aruba and "way/1" not in aruba and "senza nome (Siziano)" in aruba
    assert "Uno (Voghera)" in tim and "way/3" not in aruba + tim


def test_a_municipality_is_asked_only_about_its_own_sites():
    [x] = ask(SITES, ["opening"], "Lombardia")
    assert [y["name"] for y in x["letters"]] == ["Siziano", "Voghera"] and x["skipped"] == 0
    assert "way/1" not in x["letters"][0]["text"]


def test_every_region_with_a_site_says_who_to_write_to_and_where_we_looked():
    sites = json.loads((WEB.parent / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    codes = {f["properties"]["place"]["region"]["code"] for f in sites}
    assert codes <= set(PACKS["IT"]["registers"]) and codes <= set(PACKS["IT"]["recipients"]["authority"]["regions"])


def in_region(code, province, **p):
    f = site("R", "Comune", **p)
    f["properties"]["place"] |= {"region": {"name": "R", "code": code}, "province": province and {"name": province, "code": province}}
    return f


def test_the_authority_follows_the_rule_of_the_region():
    feats = [in_region("IT-25", "Milano", name="Uno"), in_region("IT-25", "Pavia", name="Due"), in_region("IT-25", None, name="Tre")]
    [x] = ask(feats, ["generators"], "Lombardia")
    assert (x["by"], [y["name"] for y in x["letters"]], x["skipped"]) == ("province", ["Milano", "Pavia"], 1)
    assert "Uno" in x["letters"][0]["text"] and "Due" not in x["letters"][0]["text"] and "273-bis" in x["letters"][0]["text"]
    for code, place in (("IT-45", "Emilia-Romagna"), ("IT-52", "Toscana"), ("IT-25", None)):      # Arpae, nessuna regola, paese intero
        [x] = ask([in_region(code, "A"), in_region(code, "B")], ["generators"], place)
        assert len(x["letters"]) == 1 and not x["letters"][0]["name"]
    rule = {"regions": {"IT-25": {"by": "province"}}}
    assert node("m.ruleFor(a[0], a[1])", rule, [in_region("IT-25", "A"), in_region("IT-45", "B")]) == {}


def test_only_what_is_missing_is_asked():
    known = site("Lombardia", "Voghera", id="w4", name="Quattro", operator="TIM", declared={"status": "used"})
    [x] = ask([known, SITES[0]], ["power", "energy"], "Lombardia")
    text = x["letters"][0]["text"]
    assert "1. Quattro (Voghera)" in text and "2. Uno (Voghera)" in text
    power, energy = (next(r for r in text.split("\n") if w in r) for w in ("potenza IT installata di", "consumo elettrico"))
    assert power.endswith("elenco qui sotto: 2)") and energy.endswith("dell'ultimo anno")     # a Quattro manca solo il consumo
    assert ask([known], ["power"], "Lombardia") == []
    assert ask(SITES, ["operator"], "Lombardia") == [] and ask(SITES, []) == []


def test_each_letter_carries_its_own_data():
    feats = [site("Lombardia", "Basiglio"), site("Lombardia", "Voghera", kind="point")]
    [x] = ask(feats, ["size", "opening"], "Lombardia")
    assert [(y["name"], y["data"]) for y in x["letters"]] == [("Basiglio", ["opening"]), ("Voghera", ["size", "opening"])]


def test_ready_lists_only_recipients_with_a_letter():
    nobody = [site("Veneto", "Padova", operator="")]
    got = ask(nobody, ["power", "opening"], "Veneto")
    assert [(x["recipient"], len(x["letters"]), x["skipped"]) for x in got] == [("operator", 0, 1), ("municipality", 1, 0)]
    assert node("m.ready(a[0])", got) == ["municipality"] and node("m.ready(a[0])", got[:1]) == []


def test_the_chosen_recipient_is_kept_if_still_there():
    x = [{"key": "aruba"}, {"key": "tim"}]
    assert node("[m.pickLetter(a[0], 'tim'), m.pickLetter(a[0], 'eni'), m.pickLetter(a[0]), m.pickLetter([], 'tim')]", x) == [1, 0, 0, 0]


def test_a_site_with_two_certain_operators_writes_to_both():
    def both(a, b):
        return site("Emilia", "Bologna", name="Tecnopolo", operator="", cited={"operator": {
            "value": "ECMWF", "site_link": a, "others": [{"value": "INFN-CNAF", "site_link": b}]}})
    [x] = ask([both("certo", "certo")], ["power"], "Emilia")
    assert [y["name"] for y in x["letters"]] == ["ECMWF", "INFN-CNAF"] and x["skipped"] == 0
    assert all("Tecnopolo" in y["text"] for y in x["letters"])
    [x] = ask([both("certo", "probabile")], ["power"], "Emilia")
    assert [y["name"] for y in x["letters"]] == ["ECMWF"]


def test_the_same_operator_written_in_two_ways_gets_one_letter():
    feats = [site("Lombardia", "Voghera", operator="Noovle S.p.A"), site("Lombardia", "Siziano", operator="Noovle S.p.A.")]
    [x] = ask(feats, ["power"], "Lombardia")
    assert len(x["letters"]) == 1 and "Voghera" in x["letters"][0]["text"] and "Siziano" in x["letters"][0]["text"]


def test_municipalities_with_the_same_name_stay_apart():
    feats = [site("Lombardia", "Samone", id=i, osm_url=f"https://o.org/{i}") for i in ("w1", "w2")]
    for f, code in zip(feats, ("001235", "022165"), strict=True):
        f["properties"]["place"]["municipality"]["code"] = code
    [x] = ask(feats, ["opening"], "Lombardia")
    assert len(x["letters"]) == 2 and "o.org/w2" not in x["letters"][0]["text"]


def test_a_datum_the_page_does_not_show_is_never_asked():
    old = {"pack": PACKS["IT"], "summary": {}, "feats": SITES, "chosen": ["opening", "ground_air"],
           "place": None, "country": "Italia", "lang": "it"}
    assert node("m.letters(a[0])", old) == []


def test_the_register_is_cited_only_when_generators_are_asked():
    air, both = (ask(SITES, x, None, "EU")[0]["letters"][0]["text"] for x in (["ground_air"], ["ground_air", "generators"]))
    assert "2015/2193" not in air and "2003/4/CE" in air and "2015/2193" in both


def test_a_cited_operator_can_be_written_to():
    f = site("Lombardia", "Voghera", operator="", cited={"operator": {"value": "Eni", "site_link": "certo"}})
    [x] = ask([f], ["power"], "Lombardia")
    assert x["letters"][0]["name"] == "Eni" and x["skipped"] == 0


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


@pytest.mark.parametrize("pack", sorted(PACKS))
@pytest.mark.parametrize("lang", LANGS)
def test_a_letter_about_a_cut_territory_says_the_list_is_partial(pack, lang):
    part = PACKS[pack]["request"]["part"]
    part, data = part if isinstance(part, str) else part[lang], list(PACKS[pack]["data"])

    def said(region, town="", feats=SITES, zone=BOX, place="Lombardia"):
        got = node("m.letters(a[0])", {"pack": PACKS[pack], "summary": {**SUMMARY, **zone}, "feats": feats, "chosen": data, "place": place,
                                       "country": "Italia", "lang": lang, "area": {"region": region, "municipality": town}})
        # solo le lettere che elencano siti: chi riceve la domanda sull'elenco ufficiale non ha una lista da completare
        return {(x["recipient"], y["name"]): part in y["text"] for x in got for y in x["letters"]
                if "openstreetmap.org/way" in y["text"]}
    cut = said("IT-Lombardia")
    assert len(cut) > 1 and all(cut.values())                                # ogni destinatario, Comuni compresi
    assert not any(said("IT-Lombardia", zone={}).values())
    whole = said("IT-Lombardia", "Siziano", SITES[1:])
    assert whole and not any(whole.values())
    assert said("", place=None) == {}                                        # senza territorio la lettera è generale


def test_the_page_never_says_not_mapped_of_what_is_outside_the_box():
    js, html = ((WEB / f).read_text(encoding="utf-8") for f in ("lacune.js", "lacune.html"))
    assert 't(s.zone ? "gaps.othersZone" : "gaps.others")' in js and all(f'id="{i}"' in html for i in ("gaps-box", "gaps-part"))
    assert "area: siteId ? {} : place" in js and "gaps.partMore" in js
    for lang, hint in {"it": "possono averne fuori", "en": "some outside it"}.items():
        assert hint in json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))["gaps.othersZone"]


@pytest.mark.parametrize("pack", sorted(PACKS))
@pytest.mark.parametrize("place", [None, "Lombardia"])
def test_no_letter_has_anything_left_to_fill_in(pack, place):
    data = list(PACKS[pack]["data"])
    for lang in LANGS:
        got = ask(SITES, data, place, pack, lang)
        assert got and all(not re.search(r"[\[\]{}]|undefined|null", y["text"]) for x in got for y in x["letters"])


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
    """Issue #172: stesso numero della scheda, stessa stima della scheda, una richiesta che nomina solo quel sito."""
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
    got = node("m.letters({pack: a[0], summary: a[1], feats: [a[2]], chosen: ['power'], place: 'Uno (Milano)', "
               "country: 'Italia', lang: 'it', one: true})",
               PACKS["IT"], SUMMARY, p)
    text = got[0]["letters"][0]["text"]
    assert "centri dati elencati qui sotto chiedo" in text and "way/12" in text and "{" not in text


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
    js = (WEB / "lacune.js").read_text(encoding="utf-8")
    assert '(unused(p) || {}).limits' in js and '"gaps.cap" : "gaps.unused"' in js      # un massimo usato non è «non usato»


def test_french_letters_are_in_french_and_go_to_each_department():
    feats = [site("Île-de-France", "Nozay", id="w1", name="Un"), site("Île-de-France", "Pantin", id="w2", name="Deux")]
    for f, (code, name) in zip(feats, (("FR-91", "Essonne"), ("FR-93", "Seine-Saint-Denis")), strict=True):
        f["properties"]["place"]["province"] = {"code": code, "name": name}
    got = {x["recipient"]: x["letters"] for x in ask(feats, ["power", "generators", "list"], "Île-de-France", "FR")}
    assert set(got) == {"operator", "authority", "ministry"}
    assert sorted(y["name"] for y in got["authority"]) == ["Essonne", "Seine-Saint-Denis"]
    text = next(y["text"] for y in got["authority"] if y["name"] == "Essonne")
    assert text.startswith("Bonjour,") and "centres de données situés sur ce territoire, Île-de-France, je demande :" in text
    assert "L. 124-1" in text and "Un (Nozay)" in text and "Deux" not in text and "{" not in text
    country = {x["recipient"]: x["letters"][0]["text"] for x in ask(feats, ["power", "list"], None, "FR")}
    assert "exception prévue par cet article" in country["operator"]      # la legge esclude alcuni gestori
    assert "que vous exploitez en France, je demande :" in country["operator"] and "L. 236-1" in country["operator"]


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
    # testo della richiesta: nella lingua dell'ente, o nelle due lingue dove il paese non ha un pacchetto proprio
    asked = [*p["request"].values(), *(d[k] for d in p["data"].values() for k in ("ask", "basis") if k in d),
             *(r[k] for r in p["recipients"].values() for k in ("everywhere", "basis") if k in r)]
    assert all(isinstance(x, str) for x in asked) if p.get("lang") else all(set(x) == set(LANGS) for x in asked)


def test_a_public_register_always_has_its_proof():
    for p in PACKS.values():
        for code, r in p.get("registers", {}).items():
            assert re.fullmatch(p["country"] + r"-\w+", code)
            assert r["status"] in ("public", "unverified") and r["url"].startswith("https://")
            assert date.fromisoformat(r["checked_at"]) and r["note"]
            if r["status"] == "unverified":                 # dove si è cercato, mai che il registro non c'è
                assert "non esist" not in r["note"]["it"] and re.search("Abbiamo cercato|In quella pagina", r["note"]["it"])
        for code, r in p["recipients"].get("authority", {}).get("regions", {}).items():
            assert re.fullmatch(p["country"] + r"-\w+", code) and r.get("by", "province") == "province"
            assert r["who"] and r["url"].startswith("https://") and date.fromisoformat(r["checked_at"])


def test_an_unverified_register_is_never_called_absent():
    for lang in LANGS:
        d = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert ("Non vuol dire che non ci sia" if lang == "it" else "does not mean there is none") in d["gaps.regUnknownText"]


def test_page_is_linked_from_map_and_card():
    assert 'href="lacune.html"' in (WEB / "index.html").read_text(encoding="utf-8")
    assert '"lacune.html" + siteHash(p' in (WEB / "app.js").read_text(encoding="utf-8")


def test_every_datum_and_state_has_its_texts():
    for lang in LANGS:
        d = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for k in [*node("m.DATA"), "list"]:
            assert {"datum." + k, "gaps.weight." + k} <= set(d)
        assert "datum.position" in d
        states = " ".join(d["state.datum." + x] for x in ("partial", "closed", "notfound", "unsearched")).lower()
        assert "esist" not in states and "exist" not in states


def test_the_repealed_air_quality_decree_is_no_longer_cited():
    """Il D.Lgs 229/2026 abroga il D.Lgs 155/2010 dal 29 dicembre 2026."""
    for f in [*WEB.glob("*.html"), *(WEB / "countries").glob("*.json")]:
        assert "2010-08-13;155" not in f.read_text(encoding="utf-8"), f.name
