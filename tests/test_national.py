"""Consumo nazionale di fonte ufficiale (issue #158): si mostra accanto alla stima e non entra nel calcolo."""
import json
import re
from pathlib import Path

import pytest

from pipeline import carbon, national, osm, run, zone

ROOT = Path(__file__).resolve().parent.parent
HEAD = ("country,twh_low,twh_high,year,perimeter,perimeter_en,"
        "source_title,source_title_en,source_url,license,license_en,license_url,read_at,quote\n")
GOOD = "FR,4,6,2023,p,p,s,s,https://example.org/,l,l,https://example.org/l,2026-12-26,q\n"


def test_france_has_two_official_figures_that_disagree_and_shows_both():
    sdes, ademe = national.consumption("fr")
    assert sdes["twh"] == {"low": 4.0, "high": 6.0} and sdes["year"] == "2023" and "entre 4 et 6 TWh" in sdes["quote"]
    assert ademe["twh"] == {"low": 8.16, "high": 8.16} and ademe["year"] == "2024" and "8,16 TWh" in ademe["quote"]
    assert national.consumption("IT") == []


@pytest.mark.parametrize("line", [GOOD.replace("https://example.org/,", ",", 1), GOOD.replace("4,6", "6,4"),
                                  GOOD.replace("4,6", ",6"), GOOD.replace("2026-12-26", ""), GOOD.replace(",q", ","),
                                  GOOD.replace(",q", ",q,x"), GOOD.replace("4,6", "4,inf")])
def test_an_incomplete_row_is_not_shown(line):
    assert "FR" in national.parse_consumption(HEAD + GOOD) and national.parse_consumption(HEAD + line) == {}


def test_france_stays_uncalibrated_and_says_where_we_looked():
    row = national.load()["FR"]
    assert row["it_mw"] is None and row["read_at"] and "Arcep" in row["note"] and "SDES" in row["note"]


def test_only_a_country_with_a_figure_gets_it_and_the_estimate_ignores_it(tmp_path, monkeypatch):
    monkeypatch.setattr(carbon, "carbon_intensity", lambda c, d: (41.0, 2024))
    osm = ROOT / "tests" / "fixtures" / "overpass_IT_2026-12-13.json"
    fr = run.run("FR", None, tmp_path / "a", overpass_json=osm)
    monkeypatch.setattr(national, "consumption", lambda c: [])
    without = run.run("FR", None, tmp_path / "b", overpass_json=osm)
    assert len(fr["national_consumption"]) == 2 and "national_consumption" not in without
    assert {k for k in fr if fr[k] != without.get(k)} <= {"national_consumption", "generated_at"}
    assert fr["national_it_mw_reference"] is None and fr["carbon_intensity_regional"]["performed"] is False


def site(i, lon, lat):
    return osm.Site(osm_id=i, lat=lat, lon=lon, kind="building", footprint_m2=10_000.0, levels=1, name="", operator="")


def test_overseas_sites_are_left_out_and_counted():
    corsica, guadeloupe, noumea = site("n1", 9.45, 42.7), site("n2", -61.72, 16.32), site("n3", 166.46, -22.27)
    assert osm.mainland([corsica, guadeloupe, noumea], "FR") == ([corsica], 2)
    assert osm.mainland([guadeloupe], "IT") == ([guadeloupe], 0)


def test_run_and_zone(tmp_path, monkeypatch):
    monkeypatch.setattr(carbon, "carbon_intensity", lambda c, d: (41.0, 2025))
    dump = tmp_path / "fr.json"
    dump.write_text(json.dumps({"elements": [
        {"type": "node", "id": i, "lat": lat, "lon": lon, "tags": {"telecom": "data_center"}}
        for i, lat, lon in ((1, 48.8, 2.3), (2, 43.3, 5.4), (3, 16.32, -61.72))]}), encoding="utf-8")
    s = run.run("FR", None, tmp_path / "out", overpass_json=dump)
    feats = json.loads((tmp_path / "out" / "sites_FR.geojson").read_text(encoding="utf-8"))["features"]
    assert (s["sites"], s["outside_mainland"], len(feats)) == (2, 1, 2)
    # in un riquadro il consumo di tutto il paese starebbe accanto a una stima parziale
    z = zone.from_env({"DC_MONITOR_COUNTRY": "FR", "DC_MONITOR_BBOX": "1.4,48.1,3.6,49.3"})
    cut = zone.summary(s, feats, z)
    assert cut["sites"] == 1 and "national_consumption" not in cut and "outside_mainland" not in cut


@pytest.mark.parametrize("lang, says", [
    ("it", ("Non entra nel calcolo", "non conferma", "stimato da fonti ufficiali", "uguale per tutti i siti")),
    ("en", ("not part of the calculation", "does not confirm", "estimated by official sources", "the same for every site"))])
def test_the_page_says_what_the_figures_are_and_are_not(lang, says):
    d = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    text = " ".join(d[k] for k in ("facts.official", "facts.officialNote", "facts.ciSame"))
    assert all(x in text for x in says)
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert re.search(r"const official = part \? \[\] : s\.national_consumption", app)      # una parte del paese non si confronta
    assert 't("facts.ciRegional", { year: rc.reference_year }) : t("facts.ciSame")' in app
