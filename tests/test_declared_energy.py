"""Consumi dichiarati (issue #126): quando descrivono davvero il sito, e perché oggi nessuno cambia la stima."""
import json
from pathlib import Path

import pytest

from pipeline import declared
from pipeline.config import DECLARED

REF = Path(__file__).resolve().parent.parent / "data_reference"
SCEN = "2025-12-31"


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
    assert site["w1"]["energy_mwh"] == 1000.0 and site["w1"]["status"] == "eligible" and site["w1"]["reason"] is None
    assert [x["osm_id"] for x in left] == ["w9"]


def test_cineca_is_shown_but_not_eligible_until_a_person_checks_it():
    rows = declared.parse_energy((REF / "declared_energy.csv").read_text(encoding="utf-8"))
    site, _ = declared.attach_energy({"n10648561696": "point"}, rows, SCEN)
    d = site["n10648561696"]
    assert "17.631.071" in d["quote"]
    assert (d["energy_mwh"], d["pue"], d["status"], d["reason"]) == (
        17631.071, 1.4309, "excluded", "applicabilita_non_verificata")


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
    assert {"declaredReason.potenza_non_specificata", "declaredKind.non_indicata"} <= set(texts)
