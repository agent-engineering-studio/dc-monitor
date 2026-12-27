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


def test_card_sentences():
    """Il confronto prima e dopo l'apertura si dice solo dove è riuscito (issue #172)."""
    cases = [(check("compatibile", "nessuna_anomalia"), {"building": "seen.building.compatibile", "air": "seen.air.nessuna_anomalia"}),
             (check("non_verificabile", "non_verificabile"), {"building": "seen.building.non_verificabile", "air": None}),
             (check("non_costruito", "anomalia"), {"building": "seen.building.non_costruito", "air": "seen.air.anomalia"}), (None, None)]
    got = run("a.map(m.seenBy)", *[{"verification": v} for v, _ in cases])
    assert got == [want for _, want in cases]
    for want in filter(None, got):
        assert {k for k in want.values() if k} <= set(IT) & set(EN)
    assert "seen.air.non_verificabile" not in IT
    # Excel e registro open data hanno le loro frasi, che la scheda non cambia
    assert IT["say.air.non_verificabile"] and IT["say.building.compatibile"].startswith("Terreno")


def test_missing_data_of_a_site():
    """Il numero sulla scheda: solo ciò che l'istantanea ha cercato, e un dato non usato resta mancante."""
    def lacks(p, s):
        return run("m.missingOf(a[0], a[1])", p, s)
    assert lacks(FULL, {}) == ["energy", "generators"]
    assert lacks({"kind": "point", "declared": {"status": "excluded"}}, {}) == ["power", "energy", "generators", "size", "operator"]
    assert lacks(FULL, SEARCHES) == ["energy", "generators", "ground_air", "opening"]


def test_answers_about_the_satellite():
    """Le due domande di chi guarda la mappa: l'NO₂ non si attribuisce al sito e la CO₂ non si misura."""
    assert "non può dirlo" in IT["say.zone.cause"] and "cannot tell" in EN["say.zone.cause"]
    assert "non la CO₂" in IT["say.notProof"] and "not CO₂" in EN["say.notProof"]
    assert "centrali elettriche" in IT["say.notProof"] and "power plants" in EN["say.notProof"]
    for page in ("metodologia.html", "methodology.html"):
        assert 'id="co2"' in (WEB / page).read_text(encoding="utf-8")


def test_cell_on_the_map_is_the_one_the_pipeline_read():
    from pipeline.config import CRITICALITY
    from pipeline.criticality import cell_of
    step = CRITICALITY["air_cell_deg"]
    assert run("m.AIR_CELL_DEG") == step
    for lon, lat in ((9.1184, 45.4461), (11.8412, 43.4629), (12.65, 37.501), (7.6499, 45.0501), (14.2501, 40.8499)):
        w, s, e, n = run("m.airCell(a[0])", [lon, lat])
        y, x = cell_of(lat, lon, step)
        assert (w, s, e, n) == pytest.approx((x - step / 2, y - step / 2, x + step / 2, y + step / 2), abs=1e-4)
        assert w <= lon <= e and s <= lat <= n
    # la larghezza scritta nei testi dipende dalla latitudine: Milano, Parigi, Helsinki
    assert run("a.map((y) => m.airCellKm(y))", 45.45, 48.86, 60.17) == [{"h": 11, "w": 8}, {"h": 11, "w": 7}, {"h": 11, "w": 6}]
    assert all("{h} × {w} km" in d[k] for d in (IT, EN) for k in ("air.cell", "say.zone.cause"))


def test_every_check_result_has_a_sentence_and_none_confirms_the_estimate():
    src = (WEB.parent / "pipeline" / "verify.py").read_text(encoding="utf-8")
    for prefix, values in (("seen.building.", ("compatibile", "non_costruito", "non_verificabile")),
                           ("seen.air.", ("nessuna_anomalia", "anomalia"))):
        for v in values:
            assert f'"{v}"' in src and prefix + v in IT and prefix + v in EN
    # NDVI basso vuol dire costruito o suolo nudo: la frase non può promettere un edificio finito
    assert "cantiere" in IT["seen.building.compatibile"] and "construction site" in EN["seen.building.compatibile"]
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
    assert {"operator", "power"} <= set(run("m.missingOf(a[0], {})", ENI))
    # la superficie di Eni dà meno di 30 MW: a superarli è il calcolo riportato al totale nazionale
    assert "totale nazionale" in IT["say.how.capped"] and "national total" in EN["say.how.capped"]
    assert run("a.map((p) => m.basis(p).scaled)", {"calibration": {"factor": 3.3}}, {"calibration": {"factor": 1}}, {}) == [
        True, False, False]
    electric = {**ENI, "declared": {**ENI["declared"], "power_kind": "elettrica", "bound_kind": "puntuale"}}      # issue #195
    assert run("[m.basis(a[0]).key, m.declaredRole(a[0])]", electric) == ["say.how.cappedElectric", "say.declared.maxElectric"]
    for site, key in ((ENI, "say.how.scaledCap"), (electric, "say.how.scaledCapElectric")):                       # issue #197
        assert run("m.basis(a[0])", {**site, "calibration": {**site["calibration"], "range_scale": 0.3}}) == {
            "key": key, "mw": 30, "scaled": False}
    old = {**ENI, "declared": {**ENI["declared"], "bound_kind": None}}
    assert run("[m.basis(a[0]).key, m.declaredRole(a[0])]", old) == ["say.how.cappedOld", "say.declared.old"]
    for key in ("building", "campus", "point", "capped", "cappedElectric", "scaledCap", "scaledCapElectric",
                "cappedOld", "declared", "scaled"):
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
    assert "energy" not in run("m.missingOf(a[0], {})", known)
    assert "energy" in run("m.missingOf(a[0], {})", {**ENI, "declared_energy": {"status": "excluded"}})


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
    unknown = run("a.map((p) => m.missingOf(p, {}).includes('operator'))", cited("certo"), cited("probabile"))
    assert unknown == [False, True]
    keys = ["site.operator." + k for k in ("osm", "cited", "probable")] + ["cited.operator", "cited.probable"]
    keys += ["cited.in_service" + k for k in ("", ".entro", ".prevista")]
    assert set(keys) <= set(IT) & set(EN)
