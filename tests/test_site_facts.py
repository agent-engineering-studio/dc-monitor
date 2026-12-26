"""Frasi della scheda (issue #113): esegue web/facts.js con Node e controlla che ogni chiave abbia un testo."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
IT, EN = (json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("it", "en"))


def check(building, air):
    return {"building": {"result": building}, "no2": {"result": air}}


FULL = {"kind": "building", "operator": "X", "onsite_generation": {"by_class": {"combustione": 1}}, "declared": {"status": "used"}}
CASES = [
    ({**FULL, "verification": check("compatibile", "nessuna_anomalia")},
     ["say.building.compatibile", "say.air.nessuna_anomalia", "say.notProof"], ["say.unknown.energy", "say.unknown.generatorsUse"]),
    # un punto senza gestore, con una potenza dichiarata che non è usata nella stima
    ({"kind": "point", "operator": None, "onsite_generation": None, "declared": {"status": "excluded"},
      "verification": check("non_verificabile", "non_verificabile")},
     ["say.building.non_verificabile", "say.air.non_verificabile", "say.notProof"],
     ["say.unknown.power", "say.unknown.energy", "say.unknown.size", "say.unknown.operator", "say.unknown.generators"]),
    ({**FULL, "verification": check("non_costruito", "anomalia")},
     ["say.building.non_costruito", "say.air.anomalia", "say.notProof"], ["say.unknown.energy", "say.unknown.generatorsUse"]),
    # accanto c'è solo una centrale di rete: dei generatori del sito non si sa nulla
    ({**FULL, "onsite_generation": {"by_class": {}, "nearby_grid_plants": [{}]}, "verification": None},
     ["say.notRun"], ["say.unknown.energy", "say.unknown.generators"]),
    ({**FULL, "verification": None}, ["say.notRun"], ["say.unknown.energy", "say.unknown.generatorsUse"]),
]


def test_card_sentences():
    node = shutil.which("node")
    if not node:
        pytest.skip("serve Node")
    script = ("import(process.argv[1]).then((m) => console.log(JSON.stringify("
              "JSON.parse(process.argv[2]).map((p) => m.siteFacts(p, 'IT')).concat([m.siteFacts({}, 'GB')]))))")
    r = subprocess.run([node, "-e", script, (WEB / "facts.js").as_uri(), json.dumps([c[0] for c in CASES])],  # noqa: S603
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    *site, abroad = json.loads(r.stdout)
    assert abroad["who"] == "say.whoElsewhere" and "say.whoElsewhere" in IT      # fuori dall'UE l'obbligo non vale
    for got, (_, seen, unknown) in zip(site, CASES, strict=True):
        assert got == {"seen": seen, "unknown": unknown, "who": "say.who", "states": []}      # istantanea senza ricerche
        assert set(seen + unknown) <= set(IT) & set(EN)


def test_every_check_result_has_a_sentence_and_none_confirms_the_estimate():
    src = (WEB.parent / "pipeline" / "verify.py").read_text(encoding="utf-8")
    for prefix, values in (("say.building.", ("compatibile", "non_costruito", "non_verificabile")),
                           ("say.air.", ("nessuna_anomalia", "anomalia", "non_verificabile"))):
        for v in values:
            assert f'"{v}"' in src and prefix + v in IT and prefix + v in EN
    # NDVI basso vuol dire costruito o suolo nudo: la frase non può promettere un edificio finito
    assert "cantiere" in IT["say.building.compatibile"] and "construction site" in EN["say.building.compatibile"]
    assert "non conferma la stima" in IT["say.notProof"] and "does not confirm the estimate" in EN["say.notProof"]


def test_total_says_estimate():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    top = html[:html.index('<details id="more"')]
    assert 'data-i18n="headline.estimate"' in top and 'id="mt-range"' in top
    assert 'data-i18n="purpose.values"' in top and 'data-i18n="no2.note"' in top
    assert "colorby" not in html        # una lettura sola: grandezza dalla stima, colore dall'NO2 misurato


def test_measured_air_of_the_area():
    """L'NO2 della zona è una misura e si dice per ogni sito, con o senza confronto prima e dopo l'apertura."""
    def site(umol, *codes):
        return {"criticality": {"air_umol_m2": umol, "signals": [{"code": c} for c in codes]},
                "verification": check("non_verificabile", "non_verificabile")}
    high, low, none = site(126.1, "aria"), site(17.9, "cieco"), site(None)
    assert run("a.map(m.airZone)", high, low, none, {}) == [{"umol": 126.1, "high": True}, {"umol": 17.9, "high": False}, None, None]
    assert run("a.map(m.satellite)", high, none) == ["air", "nomeas"]
    assert run("[m.airSpan(a), m.airSpan(a.slice(1))]", high, low, none) == [{"low": 17.9, "high": 126.1}, None]
    # la causa si dice sempre: l'inquinamento è reale, ma non si può attribuire al sito
    assert "somma di tutte le cause" in IT["say.zone.cause"] and "sum of all causes" in EN["say.zone.cause"]


def run(expr, *args):
    node = shutil.which("node")
    if not node:
        pytest.skip("serve Node")
    script = f"import(process.argv[1]).then((m) => {{ const a = JSON.parse(process.argv[2]); console.log(JSON.stringify({expr})); }})"
    r = subprocess.run([node, "-e", script, (WEB / "facts.js").as_uri(), json.dumps(args)],  # noqa: S603
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


ENI = {"kind": "building", "operator": None, "calibration": {"factor": 3.339, "capped_at_mw": 30, "range_limit_mw": 30},
       "declared": {"status": "excluded", "reason": "potenza_a_regime", "value_type": "a_regime", "cap": True,
                    "bound_kind": "superiore", "it_mw": 30, "source_url": "https://example.org"}}


def test_estimate_says_where_the_power_comes_from():
    """Stimato e dichiarato restano distinti: un massimo della fonte ferma il calcolo, non diventa un dato installato."""
    assert run("m.basis(a[0])", ENI) == {"key": "say.how.capped", "mw": 30, "scaled": False}
    assert run("m.declaredRole(a[0])", ENI) == "say.declared.max"
    target = {**ENI, "calibration": None, "declared": {**ENI["declared"], "cap": False, "bound_kind": "inferiore",
                                                       "value_type": "obiettivo", "reason": "obiettivo_di_progetto"}}
    assert run("[m.basis(a[0]).key, m.declaredRole(a[0])]", target) == ["say.how.building", "say.declared.target"]
    assert run("a.map((p) => m.basis(p).key)", {"kind": "point"}, {"kind": "campus"}, FULL) == [
        "say.how.point", "say.how.campus", "say.how.declared"]
    # la fonte di una potenza non dice da sola chi gestisce il sito: serve il campo citato (issue #126)
    unknown = run("m.siteFacts(a[0], 'IT').unknown", ENI)
    assert "say.unknown.operator" in unknown and "say.unknown.power" in unknown
    # la superficie di Eni dà meno di 30 MW: a superarli è il calcolo riportato al totale nazionale
    assert "totale nazionale" in IT["say.how.capped"] and "national total" in EN["say.how.capped"]
    assert run("a.map((p) => m.basis(p).scaled)", {"calibration": {"factor": 3.3}}, {"calibration": {"factor": 1}}, {}) == [
        True, False, False]
    old = {**ENI, "declared": {**ENI["declared"], "bound_kind": None}}
    assert run("[m.basis(a[0]).key, m.declaredRole(a[0])]", old) == ["say.how.cappedOld", "say.declared.old"]
    for key in ("building", "campus", "point", "capped", "cappedOld", "declared", "scaled"):
        assert "say.how." + key in IT and "say.how." + key in EN
    for key in ("used", "max", "target", "other", "old"):
        assert "say.declared." + key in IT and "say.declared." + key in EN


def test_nothing_useful_from_the_satellite_is_not_called_measured():
    cases = [("non_verificabile", "non_verificabile"), ("compatibile", "non_verificabile"),
             ("non_verificabile", "nessuna_anomalia"), ("compatibile", "anomalia")]
    got = run("a.map(m.satellite)", {}, *[{"verification": check(*c)} for c in cases])
    assert got == ["nomeas", "nomeas", "ground", "air", "meas"]
    for key in set(got) - {"nomeas"}:
        assert "say.copernicus." + key in IT and "say.copernicus." + key in EN


def test_history_is_unchanged_only_if_value_and_range_are():
    def rows(*v):
        return [{"tco2_y": dict(zip(("low", "central", "high"), x, strict=True))} for x in v]
    a, b, wide = (1, 2, 3), (1, 4, 5), (0, 2, 9)
    got = run("a.map(m.historyKey)", rows(a, a), rows(wide, a), rows(a, b, a), rows(a, wide, a))
    assert got == ["history.same", "history.range", "history.caption", "history.range"]
    assert set(got) <= set(IT) & set(EN)


def test_every_origin_has_a_label_and_the_page_says_its_purpose():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    used = set(re.findall(r'(?:heading|say)\([^,()]+(?:\([^)]*\))?, "(\w+)"', js)) | {"meas", "ground", "air", "nomeas"}
    assert {"est", "decl", "open"} <= used and all("origin." + k in IT and "origin." + k in EN for k in used)
    assert 'data-i18n="purpose.text"' in (WEB / "index.html").read_text(encoding="utf-8")
    assert "stime, non misure" in IT["purpose.values"] and "estimates, not measurements" in EN["purpose.values"]


def test_a_used_consumption_is_no_longer_unknown():
    known = {**ENI, "declared_energy": {"status": "used"}}
    assert "say.unknown.energy" not in run("m.siteFacts(a[0], 'IT').unknown", known)
    assert "say.unknown.energy" in run("m.siteFacts(a[0], 'IT').unknown", {**ENI, "declared_energy": {"status": "excluded"}})


SEARCHES = {"cited": {}, "air_stations": {"performed": True}, "source_searches": [
    {"scope": "*", "datum": "energy", "status": "pubblico_non_riusabile"}, {"scope": "*", "datum": "generators", "status": "non_trovato"},
    {"scope": "w1", "datum": "energy", "status": "non_trovato"}, {"scope": "IT-25", "datum": "ground_air", "status": "non_trovato"}]}
SRC = {"source_url": "https://example.org/x"}
CITED = {**SRC, "value": "X", "site_link": "certo", "precision": "esatta"}


@pytest.mark.parametrize(("site", "datum", "state"), [
    ({"declared": {"status": "used"}}, "power", "known"),
    ({"declared": {"status": "excluded", **SRC}}, "power", "partial"),
    ({"declared": {"status": "excluded"}}, "power", "unsearched"),                  # senza una fonte da mostrare non è pubblicato
    ({"declared_energy": {"status": "used"}}, "energy", "known"),
    ({"declared_energy": {"status": "excluded", **SRC}}, "energy", "partial"),
    ({}, "energy", "closed"), ({"id": "w1"}, "energy", "notfound"),                  # la ricerca sul sito vale più di quella generale
    ({"onsite_generation": {"by_class": {"combustione": 1}}}, "generators", "partial"),
    ({"onsite_generation": {"by_class": {"rinnovabile": 1}}}, "generators", "notfound"),
    ({"air_station": {"no2_ug_m3": 20.1}}, "ground_air", "known"), ({"air_station": {"no2_ug_m3": None}}, "ground_air", "partial"),
    ({"place": {"region": {"code": "IT-25"}}}, "ground_air", "notfound"),
    ({"place": {"region": {"code": "IT-62"}}}, "ground_air", "unsearched"),
    ({"kind": "building"}, "size", "known"), ({"kind": "point"}, "size", "unsearched"),
    ({"cited": {"in_service": CITED}}, "opening", "known"),
    ({"cited": {"in_service": {**CITED, "precision": "prevista"}}}, "opening", "partial"),
    ({"cited": {"in_service": {**CITED, "site_link": "probabile"}}}, "opening", "partial"), ({}, "opening", "unsearched"),
    ({"operator": "X"}, "operator", "known"), ({"cited": {"operator": CITED}}, "operator", "known"),
    ({"cited": {"operator": {**CITED, "site_link": "probabile"}}}, "operator", "partial"),
    ({}, "operator", "unsearched"),
])
def test_state_of_each_datum(site, datum, state):
    assert run("m.datumState(a[0], a[1], a[2])", site, datum, SEARCHES) == state
    old = run("m.datumState(a[0], a[1], {})", site, datum)            # istantanea vecchia: mai «non ancora cercato»
    assert old == (state if state in ("known", "partial") else None)


def test_the_card_uses_the_same_states_and_the_cited_operator():
    p = {"kind": "building", "cited": {"operator": CITED}, "declared": {"status": "excluded", **SRC}}
    got = run("m.siteFacts(a[0], 'IT', a[1])", p, SEARCHES)
    assert got["states"] == [["say.unknown.power", "partial"], ["say.unknown.energy", "closed"], ["say.unknown.generators", "notfound"],
                             ["say.unknown.opening", "unsearched"]]
    assert got["unknown"] == [k for k, _ in got["states"]]
    for texts in (IT, EN):
        assert {"state.datum." + x for x in ("partial", "closed", "notfound", "unsearched")} | set(got["unknown"]) <= set(texts)


def test_operator_from_a_source_never_replaces_the_one_on_osm():
    def cited(link):
        return {"cited": {"operator": {"value": "Eni", "site_link": link}}}
    got = run("a.map(m.operatorOf)", {"operator": "X", **cited("certo")}, cited("certo"), cited("probabile"), {}, {"cited": None})
    none = {"name": "", "from": None}
    assert got == [{"name": "X", "from": "osm"}, {"name": "Eni", "from": "cited"}, {"name": "Eni", "from": "probable"}, none, none]
    # più gestori: contano quelli certi, e un nome probabile non passa per certo
    def two(a, b):
        return {"cited": {"operator": {"value": "A", "site_link": a, "others": [{"value": "B", "site_link": b}]}}}
    assert run("a.map(m.operatorOf)", two("certo", "probabile"), two("probabile", "certo"), two("probabile", "probabile")) == [
        {"name": "A", "from": "cited"}, {"name": "B", "from": "cited"}, {"name": "A, B", "from": "probable"}]
    # un legame solo probabile non fa sparire la lacuna
    unknown = run("a.map((p) => m.siteFacts(p, 'IT').unknown.includes('say.unknown.operator'))", cited("certo"), cited("probabile"))
    assert unknown == [False, True]
    keys = ["site.operator." + k for k in ("osm", "cited", "probable")] + ["cited.operator", "cited.probable"]
    keys += ["cited.in_service" + k for k in ("", ".entro", ".prevista")]
    assert set(keys) <= set(IT) & set(EN)
