"""Ripartizione della potenza nazionale fra i siti mappati, con tetti e fattore massimo (Fase A). Funzioni pure."""
import pytest

from pipeline import declared
from pipeline.config import CALIBRATION, Range
from pipeline.estimate import allocate

RAW = {"a": Range(5, 10, 20), "b": Range(10, 20, 40), "c": Range(15, 30, 60)}      # 60 MW dalla geometria


def test_without_caps_every_site_gets_k_and_nothing_is_left_out():
    p, b, u = allocate(RAW, {}, 3.0, {}, None)
    assert {i: x.central for i, x in p.items()} == {"a": 30, "b": 60, "c": 90} and u == 0
    assert b["a"] == {"geometry_mw": 10, "factor": 3.0, "calibrated_mw": 30, "capped_at_mw": None, "cap_value_type": None}


def test_cap_limits_one_site_and_the_excess_is_not_redistributed():
    dec = {"c": {"it_mw": 48, "cap": True, "value_type": "obiettivo"}}
    p, b, u = allocate(RAW, {}, 3.0, dec, None)
    assert p["c"].central == 48 and p["c"].high / p["c"].central == pytest.approx(2.0)      # forbice in proporzione
    assert p["a"].central == 30 and p["b"].central == 60                                  # gli altri non cambiano
    assert u == pytest.approx(90 - 48)
    assert b["c"]["capped_at_mw"] == 48 and b["c"]["calibrated_mw"] == 90 and b["c"]["cap_value_type"] == "obiettivo"


def test_cap_above_the_estimate_changes_nothing():
    p, b, u = allocate(RAW, {}, 3.0, {"c": {"it_mw": 200, "cap": True, "value_type": "a_regime"}}, None)
    assert p["c"].central == 90 and u == 0 and b["c"]["capped_at_mw"] is None


def test_excluded_value_without_cap_flag_is_not_a_cap():
    p, _, u = allocate(RAW, {}, 3.0, {"c": {"it_mw": 10, "cap": False, "value_type": "installata"}}, None)
    assert p["c"].central == 90 and u == 0


def test_max_factor_leaves_the_rest_unattributed():
    p, b, u = allocate(RAW, {}, 3.0, {}, 1.5)
    assert {i: x.central for i, x in p.items()} == {"a": 15, "b": 30, "c": 45}
    assert u == pytest.approx(60 * 1.5) and b["a"]["factor"] == 1.5
    # sotto 1 il fattore non si limita: un k minore di 1 riduce le stime, non lascia potenza fuori
    p, _, u = allocate(RAW, {}, 0.5, {}, 1.5)
    assert p["a"].central == 5 and u == 0


def test_declared_installed_sites_are_fixed_and_not_in_breakdown():
    fixed = {"a": Range(27, 30, 33)}
    p, b, u = allocate(RAW, fixed, 3.0, {}, None)
    assert p["a"] is fixed["a"] and "a" not in b and u == 0


def row(**kw):
    base = {"osm_id": "w1", "it_mw": 48.0, "power_kind": "it", "value_type": "obiettivo", "perimeter": "campus",
            "source_url": "https://esempio.org/x"}
    return {**base, **kw}


@pytest.mark.parametrize("kw, kind, ok", [
    ({}, "campus", True),
    ({"value_type": "a_regime"}, "campus", True),
    ({"value_type": "autorizzata"}, "campus", True),
    ({"value_type": "installata"}, "campus", False),       # una potenza installata non è un massimo
    ({"perimeter": "fase"}, "campus", False),              # una fase non limita l'intero campus
    ({"perimeter": "edificio"}, "campus", False),
    ({"power_kind": "elettrica"}, "campus", False),
    ({"source_url": "http://esempio.org"}, "campus", False),
    ({"it_mw": 0.0}, "campus", False),
    ({}, None, False),
])
def test_cap_eligibility(kw, kind, ok):
    assert declared.cap_eligible(row(**kw), kind, CALIBRATION["cap_value_types"]) is ok


def test_max_site_factor_is_off_until_chosen():
    assert CALIBRATION["max_site_factor"] is None
