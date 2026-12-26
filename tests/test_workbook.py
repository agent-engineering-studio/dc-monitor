"""File Excel per regione (issue #129): stessi siti e valori della mappa, vuoto al posto di ciò che non si sa, niente ENTSO-E."""
import copy
import json
import re
import shutil
import subprocess
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from pipeline import workbook as wb

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "pages" / "data"
COLLECTION = json.loads((DATA / "sites_IT.geojson").read_text(encoding="utf-8"))
SUMMARY = json.loads((DATA / "summary_IT.json").read_text(encoding="utf-8"))
AREAS = wb.areas(COLLECTION)
SHEETS = wb.TEXTS["sheets"]


def book(code="IT-25", lang="it", collection=COLLECTION, summary=SUMMARY):
    return load_workbook(BytesIO(wb.workbook(code, collection, summary, lang)))


def table(sheet, key=0):
    rows = list(sheet.iter_rows(values_only=True))
    return rows[0], {r[key]: r for r in rows[1:]}


def in_area(code):
    return {f["properties"]["id"]: f for f in COLLECTION["features"] if (wb.area_of(f["properties"]) or {}).get("code") == code}


def node(module, expr, *args):
    exe = shutil.which("node")
    if not exe:
        pytest.skip("serve Node")
    script = ("import(process.argv[1]).then((m) => { let s = ''; process.stdin.on('data', (d) => { s += d; }).on('end', () => {"
              f" const a = JSON.parse(s); console.log(JSON.stringify({expr})); }}); }})")
    out = subprocess.run([exe, "--input-type=module", "-e", script, (ROOT / "web" / module).as_uri()],  # noqa: S603
                         input=json.dumps(args), capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


@pytest.mark.parametrize("code", AREAS)
def test_every_site_of_the_region_with_the_same_values_as_the_map(code):
    head, rows = table(book(code)["Siti"])
    sites, col = in_area(code), {c[0]: i for i, c in enumerate(wb.COLUMNS)}
    assert set(rows) == set(sites) and len(head) == len(wb.COLUMNS)
    for k, f in sites.items():
        for field in ("it_mw", "mwh_y", "tco2_y"):
            value = f["properties"][field]
            shown = [None] * 3 if wb.no_estimate(f["properties"]) else [value["low"], value["central"], value["high"]]     # vuoto, mai zero
            assert [rows[k][col[f"{field}_{x}"]] for x in ("low", "central", "high")] == shown
        assert (rows[k][col["confidence"]] is None) == wb.no_estimate(f["properties"])
        assert [rows[k][col["lon"]], rows[k][col["lat"]]] == f["geometry"]["coordinates"]


def test_a_refuted_site_has_no_estimate_not_a_zero():
    c = copy.deepcopy(COLLECTION)
    p = next(f["properties"] for f in c["features"] if f["properties"]["id"] == "w945724439")
    p["verification"]["status"], zero = "smentito", {"low": 0.0, "central": 0.0, "high": 0.0}
    p.update(it_mw=zero, mwh_y=zero, tco2_y=zero)
    col = {x[0]: i for i, x in enumerate(wb.COLUMNS)}
    row = table(book(collection=c)["Siti"])[1]["w945724439"]
    assert {row[i] for k, i in col.items() if k.startswith(("it_mw", "mwh_y", "tco2_y", "confidence"))} == {None}
    assert "fuori dal calcolo" in row[col["power_basis"]]


def test_the_file_says_when_the_power_is_scaled_to_the_national_total():
    col = {x[0]: i for i, x in enumerate(wb.COLUMNS)}
    for k, row in table(book()["Siti"])[1].items():
        p = in_area("IT-25")[k]["properties"]
        scaled = node("facts.js", "m.basis(a[0]).scaled", p)
        assert ("totale nazionale" in row[col["power_basis"]]) == scaled, k


def test_estimates_stand_next_to_their_range():
    keys = [c[0] for c in wb.COLUMNS]
    for field in ("it_mw", "mwh_y", "tco2_y"):
        i = keys.index(field + "_low")
        assert keys[i:i + 3] == [f"{field}_{x}" for x in ("low", "central", "high")]
    assert keys[keys.index("tco2_y_high") + 1] == "confidence"


def test_unknown_is_an_empty_cell_never_zero():
    col = {c[0]: i for i, c in enumerate(wb.COLUMNS)}
    for code in AREAS:
        for k, row in table(book(code)["Siti"])[1].items():
            p = in_area(code)[k]["properties"]
            assert (row[col["footprint_m2"]] is None) == (p["kind"] == "point")
            assert (row[col["declared_mw"]] is None) == (p.get("declared") is None)
            assert "" not in row and 0 not in [row[col[c]] for c in ("levels", "declared_mw", "declared_mwh", "air_station_no2")]


@pytest.mark.parametrize("lang", ["it", "en"])
def test_no_entsoe_means(lang):
    """Le medie per zona non sono sotto ODbL: né i valori né la fonte entrano nel file."""
    for code in AREAS:
        text = json.dumps([[c for r in s.iter_rows(values_only=True) for c in r] for s in book(code, lang)], default=str)
        assert "ENTSO" not in text and "ci_zone" not in text
    assert any("ENTSO-E" in s["name"] for s in SUMMARY["sources"]) and "ci_zone" in COLLECTION["features"][0]["properties"]


def test_missing_data_follow_the_same_rules_as_the_gaps_page():
    feats = [f["properties"] for f in COLLECTION["features"]]
    keys = wb.asked_data(SUMMARY)
    here = [[wb.datum_state(p, k, SUMMARY)[0] for k in keys] for p in feats]
    assert here == node("facts.js", "a[0].map((p) => a[1].map((k) => m.datumState(p, k, a[2])))", feats, keys, SUMMARY)
    assert keys == node("gaps.js", "m.shown(a[0])", SUMMARY)
    names = node("facts.js", "a[0].map((p) => [m.operatorOf(p).name, m.operatorOf(p).from])", feats)
    assert [list(wb.operator_of(p)) for p in feats] == names
    assert sorted(wb.EU) == node("facts.js", "[...m.EU].sort()")
    old = {k: v for k, v in SUMMARY.items() if k != "source_searches"}       # istantanea che non dice dove si è cercato
    assert {wb.datum_state(p, "generators", old)[0] for p in feats} <= {None, "partial"}
    assert None in {wb.datum_state(p, "generators", old)[0] for p in feats}


def test_missing_sheet_counts_what_the_gaps_page_counts():
    for code in AREAS:
        rows = list(book(code)["Dati mancanti"].iter_rows(values_only=True))[1:]
        gaps = node("gaps.js", "m.gaps(a[0], a[1]).data", list(in_area(code).values()), SUMMARY)
        tx = wb._texts("it")
        for k in wb.asked_data(SUMMARY):
            assert sum(r[2] == tx["datum." + k] for r in rows) == gaps[k]["missing"], (code, k)
        assert all(r[3] and r[4] for r in rows)


def test_sources_carry_the_exact_sentence_and_where_to_read_it():
    rows = list(book()["Fonti per dato"].iter_rows(values_only=True))[1:]
    row = next(r for r in rows if r[0] == "w945724439" and r[2] == "Potenza IT dichiarata")
    d = in_area("IT-25")["w945724439"]["properties"]["declared"]
    assert row[3] == "48 MW, obiettivo di progetto" and row[4] == d["quote"] and row[6] == d["source_url"]
    assert all(r[6].startswith("https://") for r in rows)


@pytest.mark.parametrize("lang", ["it", "en"])
def test_sheets_fields_and_readme(lang):
    b = book(lang=lang)
    assert b.sheetnames == SHEETS[lang]
    head, fields = table(b[SHEETS[lang][4]], key=1)
    assert list(fields) == [c[0] for c in wb.COLUMNS] and all(r[3] and r[4] for r in fields.values())
    assert [r[0] for r in fields.values()] == list(table(b[SHEETS[lang][1]])[0])
    text = " ".join(str(c) for r in b[SHEETS[lang][0]].iter_rows(values_only=True) for c in r if c)
    assert ("mai misurate" in text and "mai zero" in text) if lang == "it" else ("never measured" in text and "never zero" in text)
    assert "ODbL 1.0" in text and "Lombardia" in text


def test_both_languages_have_every_label():
    """Nessuna etichetta resta un codice, e nessun testo italiano finisce nel file inglese."""
    free = ("name", "operator", "osm_url", "air_station")
    for code in AREAS:
        it, en = (table(book(code, lang)[SHEETS[lang][1]])[1] for lang in ("it", "en"))
        for i, c in enumerate(wb.COLUMNS):
            for k in it:
                assert (it[k][i] is None) == (en[k][i] is None), (k, c[0])
                if isinstance(en[k][i], str) and c[0] not in free:
                    assert not re.search(r"_|\b(il|non|della|dichiarata)\b", en[k][i]), (k, c[0])


def test_text_from_openstreetmap_is_never_a_formula():
    c = copy.deepcopy(COLLECTION)
    f = next(x for x in c["features"] if x["properties"]["id"] == "w945724439")
    f["properties"]["name"], f["properties"]["operator"] = '=HYPERLINK("https://x.example","apri")', "a\x07b" + "c" * 40000
    sheet = book(collection=c)["Siti"]
    row = next(r for r in sheet.iter_rows() if r[0].value == "w945724439")
    assert row[1].data_type == "s" and row[1].value.startswith("'=")
    assert row[2].value.startswith("abc") and len(row[2].value) == wb.MAX_CELL


def test_file_name_is_the_same_in_the_page():
    names = {**AREAS, "IT-23": "Valle d'Aosta / Vallée d'Aoste", "GR-I": "Αττική"}
    assert [wb.file_name(k, v) for k, v in names.items()] == node(
        "territory.js", "a[0].map(([code, name]) => m.excelFile('IT', { code, name }, 'it').name)", list(names.items()))
    assert wb.file_name("IT-32", "Trentino-Alto Adige/Südtirol") == "dc-monitor_IT-32_Trentino-Alto-Adige-Sudtirol.xlsx"
    assert node("territory.js", "[m.excelFile('IT', null, 'it'), m.excelFile('IT', { code: '', name: 'X' }, 'it')]") == [None, None]


def test_region_of_the_chosen_territory():
    feats = COLLECTION["features"]
    p = in_area("IT-25")["w945724439"]["properties"]["place"]
    views = [{}, {"regione": "IT-25"}, {"regione": "IT-25", "comune": p["municipality"]["code"]}, {"regione": "IT-99"}]
    assert node("territory.js", "a[1].map((v) => (m.regionOf(a[0], v) || {}).code || null)", feats, views) == [None, "IT-25", "IT-25", None]


def test_a_country_without_its_own_pack_still_gets_a_file():
    """Paese dell'Unione senza regioni e paese fuori dall'Unione: la provincia fa da regione, i destinatari sono generici."""
    for cc in ("IE", "US"):
        c = copy.deepcopy(COLLECTION)
        for f in c["features"]:
            f["properties"]["place"] = {"region": None, "province": {"name": "Dublin", "code": f"{cc}-D"}, "municipality": None}
        c["features"] = c["features"][:3]
        b = book(f"{cc}-D", collection=c, summary={**SUMMARY, "country": cc})
        assert b["Siti"].max_row == 4 and b["Dati mancanti"].max_row > 1


def test_api_serves_the_file(monkeypatch):
    from api import main as api_main
    monkeypatch.setattr(api_main, "DATA", DATA)
    monkeypatch.setattr(api_main, "ZONE", None)
    c = TestClient(api_main.app)
    r = c.get("/api/countries/it/regions/IT-25/excel?lang=en")
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    assert 'filename="dc-monitor_IT-25_Lombardia.xlsx"' in r.headers["content-disposition"]
    assert load_workbook(BytesIO(r.content)).sheetnames == SHEETS["en"]
    assert c.get("/api/countries/IT/regions/IT-99/excel").status_code == 404
    assert c.get("/api/countries/IT/regions/xx/excel").status_code == 422


@pytest.mark.parametrize("lang, says", [("it", "contiene {n} dei {of} siti mappati in questo territorio"),
                                        ("en", "has {n} of the {of} sites mapped in this area")])
def test_a_region_cut_by_the_box_says_how_many_sites_are_in_the_file(lang, says):
    n = len(in_area("IT-25"))

    def first(**extra):
        rows = book(lang=lang, summary={**SUMMARY, **extra}).worksheets[0].iter_rows(values_only=True)
        return "\n".join(str(c) for r in rows for c in r if c)

    def box(total):
        return {"zone": {"name": "X", "areas": {"IT-25": {"sites": total, "municipalities": {}}}}}
    assert says.format(n=n, of=n + 3) in first(**box(n + 3))
    away = {"it": "la Regione o il Comune: 2.", "en": "region or municipality we do not know yet: 2."}[lang]
    assert away in first(zone={"name": "X", "unplaced_outside": 2}) and away not in first(**box(n + 3))
    assert all(says.split("{of}")[1] not in first(**x) for x in ({}, box(n), {"zone": {"name": "X"}}))
