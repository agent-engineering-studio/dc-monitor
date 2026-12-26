"""Consumo nazionale di fonte ufficiale (issue #158): si mostra accanto alla stima e non entra nel calcolo."""
import json
import re
from pathlib import Path

import pytest

from pipeline import carbon, national, run

ROOT = Path(__file__).resolve().parent.parent
HEAD = ("country,twh_low,twh_high,year,perimeter,perimeter_en,"
        "source_title,source_title_en,source_url,license,license_en,license_url,read_at,quote\n")
GOOD = "FR,4,6,2023,p,p,s,s,https://example.org/,l,l,https://example.org/l,2026-12-26,q\n"


def test_the_repository_file_has_france_with_its_source():
    c = national.consumption("fr")
    assert c["twh"] == {"low": 4.0, "high": 6.0} and c["year"] == "2023" and "entre 4 et 6 TWh" in c["quote"]
    assert national.consumption("IT") is None


@pytest.mark.parametrize("line", [GOOD.replace("https://example.org/,", ",", 1), GOOD.replace("4,6", "6,4"),
                                  GOOD.replace("4,6", ",6"), GOOD.replace("2026-12-26", ""), GOOD.replace(",q", ",")])
def test_an_incomplete_row_is_not_shown(line):
    assert "FR" in national.parse_consumption(HEAD + GOOD) and national.parse_consumption(HEAD + line) == {}


def test_france_stays_uncalibrated_and_says_where_we_looked():
    row = national.load()["FR"]
    assert row["it_mw"] is None and row["read_at"] and "Arcep" in row["note"] and "SDES" in row["note"]


def test_only_a_country_with_a_figure_gets_it_and_the_estimate_ignores_it(tmp_path, monkeypatch):
    monkeypatch.setattr(carbon, "carbon_intensity", lambda c, d: (41.0, 2024))
    osm = ROOT / "tests" / "fixtures" / "overpass_IT_2026-12-13.json"
    fr = run.run("FR", None, tmp_path / "a", overpass_json=osm)
    monkeypatch.setattr(national, "consumption", lambda c: None)
    without = run.run("FR", None, tmp_path / "b", overpass_json=osm)
    assert fr["national_consumption"]["twh"] == {"low": 4.0, "high": 6.0} and "national_consumption" not in without
    assert {k for k in fr if fr[k] != without.get(k)} <= {"national_consumption", "generated_at"}
    assert fr["national_it_mw_reference"] is None and fr["carbon_intensity_regional"]["performed"] is False


@pytest.mark.parametrize("lang, says", [("it", ("Non entra nel calcolo", "non conferma")),
                                        ("en", ("not part of the calculation", "does not confirm"))])
def test_the_text_never_says_that_it_confirms_the_estimate(lang, says):
    d = json.loads((ROOT / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    assert all(x in d["facts.officialNote"] for x in says)
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert re.search(r"const oc = part \? null : s\.national_consumption", app)      # una parte del paese non si confronta
