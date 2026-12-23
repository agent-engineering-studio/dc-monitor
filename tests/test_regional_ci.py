"""Intensità della rete per regione (issue #14, metodo A): fattori ISPRA come rapporto sulla media nazionale Ember."""
import json
from pathlib import Path

import pytest

from pipeline import analysis, carbon
from pipeline.config import Assumptions, Range
from pipeline.estimate import total_emissions

ROOT = Path(__file__).resolve().parent.parent
TEXT = (ROOT / "data_reference" / "regional_ci_IT.csv").read_text(encoding="utf-8")


def test_file_carries_source_licence_and_all_regions():
    assert "Rapporti n. 430/26" in TEXT and "Riproduzione autorizzata citando la fonte" in TEXT and "Tabella 2.3" in TEXT
    ratios = carbon.regional_ratios(TEXT)
    assert len(ratios) == 20                                            # tutte le regioni italiane
    assert ratios["IT-25"] == pytest.approx(186.1 / 192.6, abs=1e-4)    # Lombardia
    assert ratios["IT-88"] == pytest.approx(519.2 / 192.6, abs=1e-4)    # Sardegna
    assert ratios["IT-32"] < 0.2                                        # Trentino-Alto Adige: idroelettrico


def test_site_intensity_is_national_times_ratio_and_falls_back_to_national():
    ratios = carbon.regional_ratios(TEXT)
    ci = carbon.site_intensities(284.78, ratios, {"w1": "IT-25", "w2": "", "w3": "FR-IDF"})
    assert ci == {"w1": pytest.approx(284.78 * 186.1 / 192.6, rel=1e-3)}  # w2, w3 restano alla media nazionale


def test_region_codes_match_the_boundaries_file():
    regions = json.loads((ROOT / "pipeline" / "boundaries" / "regions_IT.geojson").read_text())
    codes = {f["properties"]["region_code"] for f in regions["features"]}
    assert codes == set(carbon.regional_ratios(TEXT))
    assert analysis.region_code_of(9.19, 45.46, regions) == "IT-25"      # Milano
    assert analysis.region_code_of(12.50, 41.90, regions) == "IT-62"     # Roma
    assert analysis.region_code_of(10.0, 40.0, regions) == ""             # mare


def test_total_emissions_uses_each_site_intensity():
    a = Assumptions()
    powers = {"a": Range(10, 10, 10), "b": Range(10, 10, 10)}
    both = total_emissions(powers, {}, a, True, {"a": 100.0, "b": 300.0})
    same = total_emissions(powers, {}, a, True, {"a": 200.0, "b": 200.0})
    assert both.central == pytest.approx(same.central)                  # media pesata uguale, stesso totale
    only_a = total_emissions({"a": powers["a"]}, {}, a, True, {"a": 100.0})
    assert both.central == pytest.approx(4 * only_a.central)


def test_country_without_regional_file_keeps_national():
    assert carbon.regional_file("FR") is None and carbon.regional_file("it") is not None
