"""Consumi dichiarati (issue #126): quando descrivono davvero il sito e come entrano nella stima."""
import csv
import io
import json
from pathlib import Path

import pytest

from pipeline import analysis, declared, export
from pipeline.config import DECLARED, Assumptions
from pipeline.estimate import estimate
from pipeline.osm import Site

REF = Path(__file__).resolve().parent.parent / "data_reference"
SCEN = "2025-12-31"
A = Assumptions()


def erow(**kw):
    return {"osm_id": "w1", "year": 2024, "energy_mwh": 1000.0, "pue": 1.3, "perimeter": "edificio",
            "source_url": "https://example.org/x", "source_title": "t", "quote": "q", "read_at": "2026-12-25",
            "scope_check": "verificato", "scope_note": "n", "scope_note_en": "n", **kw}


@pytest.mark.parametrize(("changes", "kind", "reason"), [
    ({}, "building", ""), ({"year": 2025}, "building", ""), ({"pue": None}, "building", ""),
    ({"year": 2023}, "building", "anno_troppo_vecchio"), ({"year": 2026}, "building", "anno_successivo"),
    ({"year": None}, "building", "data_non_indicata"),
    ({"energy_mwh": None}, "building", "valore_non_valido"), ({"energy_mwh": 0.0}, "building", "valore_non_valido"),
    ({"source_url": "http://x.org"}, "building", "fonte_non_valida"),
    ({"quote": ""}, "building", "fonte_non_valida"), ({"read_at": ""}, "building", "fonte_non_valida"),
    ({"perimeter": "campus"}, "building", "perimetro_diverso"), ({"perimeter": ""}, "building", "perimetro_non_indicato"),
    ({"pue": 0.9}, "building", "pue_non_valido"), ({"scope_check": ""}, "building", "applicabilita_non_verificata"),
    ({}, None, "sito_non_trovato"),
])
def test_energy_eligibility(changes, kind, reason):
    assert declared.energy_eligibility(erow(**changes), kind, SCEN) == reason


def test_attach_energy_prefers_the_eligible_row_and_returns_the_unmatched():
    rows = [erow(year=2023, energy_mwh=9.0), erow(), erow(osm_id="w9")]
    site, left = declared.attach_energy({"w1": "building"}, rows, SCEN)
    assert site["w1"]["energy_mwh"] == 1000.0 and site["w1"]["status"] == "used" and site["w1"]["reason"] is None
    assert [x["osm_id"] for x in left] == ["w9"]


def test_cineca_is_used_by_decision_of_the_maintainer():
    rows = declared.parse_energy((REF / "declared_energy.csv").read_text(encoding="utf-8"))
    site, _ = declared.attach_energy({"n10648561696": "point"}, rows, SCEN)
    d = site["n10648561696"]
    assert "17.631.071" in d["quote"]
    assert (d["energy_mwh"], d["pue"], d["status"], d["reason"]) == (17631.071, 1.4309, "used", None)
    assert "maintainer" in d["scope_note"] and "Leonardo" in d["scope_note"] and "Leonardo" in d["scope_note_en"]


def points(*ids):
    return [Site(i, 45.0, 9.0, "point", 0.0, None, "", "") for i in ids]


def test_a_declared_consumption_replaces_the_computed_energy_only():
    sites = points("n1", "n2")
    base, s0 = estimate(sites, 200, A, 10, site_ci={"n1": 300})
    got, s = estimate(sites, 200, A, 10, site_ci={"n1": 300}, energy={"n1": 1000.0})
    a, b, a0, b0 = got[0]["properties"], got[1]["properties"], base[0]["properties"], base[1]["properties"]
    assert a["mwh_y"] == {"low": 900.0, "central": 1000.0, "high": 1100.0}
    assert a["tco2_y"] == {"low": 270.0, "central": 300.0, "high": 330.0}
    assert (a["it_mw"], a["confidence"], b) == (a0["it_mw"], a0["confidence"], b0)
    for k in ("low", "central", "high"):          # nel totale l'altro sito porta potenza centrale, carico e PUE
        other = 5 * getattr(A.load_factor, k) * getattr(A.pue, k) * 8760
        assert s["total_twh_y"][k] == round((other + a["mwh_y"][k]) / 1e6, 2)
        assert s["total_mtco2_y"][k] == round((other * 0.2 + a["tco2_y"][k]) / 1e6, 2)
    assert s["total_it_mw"] == s0["total_it_mw"]


def test_a_refuted_site_stays_at_zero_even_with_a_declared_consumption():
    got, s = estimate(points("n1", "n2"), 200, A, 10, excluded={"n1"}, energy={"n1": 1e9})
    assert got[0]["properties"]["mwh_y"]["high"] == 0 and s["total_twh_y"]["high"] < 1
    off = declared.refute_energy({"n1": {"status": "used", "reason": None}, "n2": {"status": "used", "reason": None}}, {"n1"})
    assert off["n1"] == {"status": "excluded", "reason": "sito_smentito"} and off["n2"]["status"] == "used"


def test_sums_and_sensitivity_use_the_declared_consumption():
    got, _ = estimate(points("n1"), 200, A, None, energy={"n1": 1000.0})
    got[0]["properties"]["declared_energy"] = {"status": "used"}
    assert analysis.subtotal(got, A, 200, False)["tco2_y"] == {"low": 180.0, "central": 200.0, "high": 220.0}
    rows = analysis.sensitivity(points("n1"), 200, A, None, energy={"n1": 1000.0})
    assert {r["uncalibrated"][k]["tco2_y"] for r in rows for k in ("low", "central", "high")} == {200}


def test_the_powers_added_from_known_sources_do_not_change_the_estimate():
    kinds = {"w524879451": "building", "w86005985": "building", "w79191279": "building", "w1269297685": "building",
             "w1269297686": "building", "w1274052719": "building"}
    rows = declared.parse((REF / "declared_power.csv").read_text(encoding="utf-8"))
    site, _ = declared.attach(kinds, rows, DECLARED["reference_date"], DECLARED["max_age_days"])
    assert set(site) == set(kinds)
    assert all(d["status"] == "excluded" and not d["cap"] and d["quote"] and d["read_at"] for d in site.values())
    assert all(d["scope_note"] and d["scope_note_en"] for d in site.values())      # la scheda mostra queste, non `note`
    # la fonte non dice se sia potenza IT: la scheda non deve affermare che non lo è
    assert site["w86005985"]["reason"] == site["w1274052719"]["reason"] == "potenza_non_specificata"


@pytest.mark.parametrize("lang", ["it", "en"])
def test_every_reason_has_its_text(lang):
    texts = json.loads((REF.parent / "web" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    assert {"declaredReason.potenza_non_specificata", "declaredKind.non_indicata", "energy.used",
            "energy.excluded", "say.how.energy"} <= set(texts)
    reasons = {declared.energy_eligibility(erow(**c), k, SCEN) for c, k in [
        ({"year": 2023}, "building"), ({"year": 2026}, "building"), ({"year": None}, "building"), ({"energy_mwh": None}, "building"),
        ({"quote": ""}, "building"), ({"perimeter": "campus"}, "building"), ({"perimeter": ""}, "building"),
        ({"pue": 0.9}, "building"), ({"scope_check": ""}, "building")]} | {"sito_smentito"}
    assert len(reasons) == 10 and {"declaredReason." + r for r in reasons} <= set(texts)


@pytest.mark.parametrize(("d", "expected"), [
    ({"energy_mwh": 1000.0, "status": "used"}, ("1000.0", "sostituisce")),
    ({"energy_mwh": 1000.0, "status": "excluded"}, ("1000.0", "nessuno")), (None, ("", "")),
])
def test_the_csv_says_whether_the_consumption_is_declared(d, expected):
    [f], _ = estimate(points("n1"), 200, A)
    f["properties"]["declared_energy"] = d
    [r] = csv.DictReader(io.StringIO(export.sites_csv({"features": [f]})))
    assert (r["consumo_dichiarato_mwh"], r["consumo_dichiarato_uso"]) == expected
