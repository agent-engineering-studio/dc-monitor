"""Ripartizione della potenza nazionale fra i siti mappati, con tetti e fattore massimo (Fase A). Funzioni pure."""
import pytest

from pipeline import declared
from pipeline.config import CALIBRATION, Range
from pipeline.estimate import allocate

RAW = {"a": Range(5, 10, 20), "b": Range(10, 20, 40), "c": Range(15, 30, 60)}      # 60 MW dalla geometria


def test_without_caps_every_site_gets_k_and_nothing_is_left_out():
    p, b, left = allocate(RAW, {}, 3.0, {}, None)
    assert {i: x.central for i, x in p.items()} == {"a": 30, "b": 60, "c": 90} and sum(left.values()) == 0
    assert b["a"] == {"geometry_mw": 10, "factor": 3.0, "calibrated_mw": 30, "capped_at_mw": None, "cap_value_type": None,
                      "range_limit_mw": None, "range_scale": None}


def test_a_maximum_is_the_top_of_the_range_and_the_excess_is_not_redistributed():
    dec = {"c": {"it_mw": 48, "cap": True, "value_type": "a_regime"}}
    p, b, left = allocate(RAW, {}, 3.0, dec, None)
    # 45–90–180 (issue #197): il massimo è il valore alto, gli altri scendono in proporzione
    assert (p["c"].low, p["c"].central, p["c"].high) == pytest.approx((12, 24, 48))
    assert p["a"].central == 30 and p["b"].central == 60     # gli altri non cambiano
    assert left == {"documented_limits": pytest.approx(66), "max_site_factor": 0, "scenario_assumption": 0}
    assert sum(x.central for x in p.values()) + sum(left.values()) == pytest.approx(180)          # il totale non cambia
    assert (b["c"]["capped_at_mw"], b["c"]["range_limit_mw"], b["c"]["calibrated_mw"]) == (48, 48, 90)
    assert b["c"]["range_scale"] == pytest.approx(48 / 180, abs=1e-4)


def test_a_maximum_below_the_whole_range_keeps_a_range():
    p, _, left = allocate(RAW, {}, 3.0, {"c": {"it_mw": 20, "cap": True, "value_type": "a_regime"}}, None)
    assert (p["c"].low, p["c"].central, p["c"].high) == pytest.approx((5, 10, 20))
    assert left["documented_limits"] == pytest.approx(80)


def test_a_maximum_above_the_central_value_reduces_it_without_jumps():
    p, b, left = allocate(RAW, {}, 3.0, {"c": {"it_mw": 100, "cap": True, "value_type": "a_regime"}}, None)
    assert (p["c"].low, p["c"].central, p["c"].high) == pytest.approx((25, 50, 100)) and sum(left.values()) == pytest.approx(40)
    assert b["c"]["capped_at_mw"] is None and b["c"]["range_limit_mw"] == 100
    p, b, _ = allocate(RAW, {}, 3.0, {"c": {"it_mw": 200, "cap": True, "value_type": "a_regime"}}, None)
    assert p["c"] == Range(45, 90, 180) and b["c"]["range_limit_mw"] is None and b["c"]["range_scale"] is None

    def central(mw):
        return allocate(RAW, {}, 3.0, {"c": {"it_mw": mw, "cap": True, "value_type": "a_regime"}}, None)[0]["c"].central
    assert central(180) == 90                                                  # il massimo uguale al valore alto non cambia nulla
    for mw in (89.9, 90, 90.1, 179.9, 180, 180.1):                             # né salti attorno al centrale e al valore alto
        assert abs(central(mw + 0.1) - central(mw)) < 0.1


def test_excluded_value_without_cap_flag_is_not_a_cap():
    p, _, left = allocate(RAW, {}, 3.0, {"c": {"it_mw": 10, "cap": False, "value_type": "installata"}}, None)
    assert p["c"].central == 90 and sum(left.values()) == 0


def test_an_assumed_power_moves_the_centre_and_keeps_the_shape_of_the_range():
    p, b, left = allocate(RAW, {}, 3.0, {}, None, assumed={"c": 45, "a": 500})
    assert p["c"] == Range(22.5, 45, 90) and p["a"].central == 30            # un'ipotesi più alta non aumenta la stima
    assert left == {"documented_limits": 0, "max_site_factor": 0, "scenario_assumption": 45}
    assert b["c"]["capped_at_mw"] is None and b["c"]["range_limit_mw"] is None    # non è un massimo della fonte


def test_max_factor_leaves_the_rest_unattributed():
    p, b, left = allocate(RAW, {}, 3.0, {}, 1.5)
    assert {i: x.central for i, x in p.items()} == {"a": 15, "b": 30, "c": 45}
    assert left["max_site_factor"] == pytest.approx(60 * 1.5) and b["a"]["factor"] == 1.5
    # un k minore di 1 riduce le stime, non lascia potenza fuori
    p, _, left = allocate(RAW, {}, 0.5, {}, 1.5)
    assert p["a"].central == 5 and sum(left.values()) == 0


def test_declared_installed_sites_are_fixed_and_not_in_breakdown():
    fixed = {"a": Range(27, 30, 33)}
    p, b, left = allocate(RAW, fixed, 3.0, {}, None, assumed={"a": 1})
    assert p["a"] is fixed["a"] and "a" not in b and sum(left.values()) == 0


def row(**kw):
    base = {"osm_id": "w1", "it_mw": 30.0, "power_kind": "it", "value_type": "a_regime", "perimeter": "campus",
            "source_url": "https://esempio.org/x", "bound_kind": "superiore", "scope_check": "verificato",
            "scope_note": "stesso centro", "scope_note_en": "same centre", "scope_source_url": "https://esempio.org/y"}
    return {**base, **kw}


@pytest.mark.parametrize("kw, kind, reason", [
    ({}, "campus", ""),
    ({}, "building", ""),                                  # il massimo del centro intero vale per un suo edificio
    ({"value_type": "autorizzata"}, "campus", ""),
    ({"bound_kind": "inferiore"}, "campus", "minimo_annunciato"),
    ({"bound_kind": "puntuale"}, "campus", "massimo_non_dichiarato"),
    ({"bound_kind": "non_noto"}, "campus", "massimo_non_dichiarato"),
    ({"value_type": "obiettivo"}, "campus", "tipo_non_ammesso"),
    ({"value_type": "installata"}, "campus", "tipo_non_ammesso"),
    ({"perimeter": "fase"}, "campus", "perimetro_diverso"),              # una fase non limita l'intero campus
    ({"perimeter": "edificio"}, "campus", "perimetro_diverso"),
    ({"perimeter": "fase"}, "building", "perimetro_diverso"),
    ({"scope_check": ""}, "campus", "applicabilita_non_verificata"),
    ({"scope_note": ""}, "campus", "applicabilita_non_verificata"),
    ({"scope_source_url": ""}, "campus", "applicabilita_non_verificata"),
    # potenza elettrica totale: quella IT ne è una parte (issue #195)
    ({"power_kind": "elettrica"}, "campus", ""),
    ({"power_kind": "elettrica", "bound_kind": "puntuale", "value_type": "installata"}, "campus", ""),
    ({"power_kind": "elettrica", "bound_kind": "inferiore"}, "campus", "minimo_annunciato"),
    ({"power_kind": "elettrica", "bound_kind": "non_noto"}, "campus", "massimo_non_dichiarato"),
    ({"power_kind": "elettrica", "value_type": "obiettivo"}, "campus", "tipo_non_ammesso"),
    ({"power_kind": "elettrica", "value_type": "non_indicato"}, "campus", "tipo_non_indicato"),
    ({"power_kind": "elettrica", "perimeter": "fase"}, "campus", "perimetro_diverso"),
    ({"power_kind": "elettrica", "scope_check": ""}, "campus", "applicabilita_non_verificata"),
    ({"power_kind": "non_indicata"}, "campus", "potenza_non_indicata"),
    ({"source_url": "http://esempio.org"}, "campus", "fonte_non_valida"),
    ({"it_mw": 0.0}, "campus", "valore_non_valido"),
    ({}, None, "sito_non_trovato"),
])
def test_what_can_limit_the_estimate(kw, kind, reason):
    assert declared.cap_reason(row(**kw), kind, CALIBRATION["cap_value_types"]) == reason


def test_max_site_factor_is_off_until_chosen():
    assert CALIBRATION["max_site_factor"] is None
