"""Taratura delle soglie di verifica (issue #4): riferimenti, esiti attesi, controlli negativi, data di apertura.
Usa le serie reali registrate in tests/fixtures/; nessun test usa la rete."""
import json
from pathlib import Path

import pytest

from pipeline import calibration, verify

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
REF_TEXT = (ROOT / "data_reference" / "calibration_sites.csv").read_text(encoding="utf-8")
REFS = calibration.load_reference(REF_TEXT)
S2 = json.loads((FIX / "cdse_s2_taratura_2026-12-22.json").read_text())["sites"]
NEG = json.loads((FIX / "cdse_s2_controlli_negativi_2026-12-23.json").read_text())["controls"]
RULES = verify.Rules()


def test_every_reference_row_has_source_quote_and_read_date():
    import csv
    import io
    rows = list(csv.DictReader(io.StringIO("\n".join(x for x in REF_TEXT.splitlines() if not x.startswith("#")))))
    assert len(rows) >= 40
    for r in rows:
        assert r["source_url"].startswith("https://") and r["quote"] and r["read_at"] in ("2026-12-23", "2026-12-25", "2026-12-26"), r
        if r["field"] in ("works_start", "in_service"):
            assert r["precision"] in ("esatta", "entro", "prevista") and len(r["value"]) == 7, r
    # almeno 15 siti con una storia documentata
    assert len({r["osm_id"] for r in rows}) >= 15


def test_noviglio_opening_is_the_documented_one():
    assert calibration.declared_openings(REF_TEXT)["w945724439"] == "2026-09"
    openings = calibration.declared_openings(REF_TEXT)
    assert openings["w1269297686"] == "2024-10"               # Aruba Roma, Data Center A
    assert "w1269297685" not in openings                      # Data Center B: era in costruzione, nessuna apertura documentata
    assert "w1482049978" not in calibration.declared_openings(REF_TEXT)           # Equinix ML5: solo data prevista


def test_sentinel2_on_known_sites_matches_the_documented_history():
    rows = {i: calibration.evaluate_building(S2[i]["series"], REFS[i], RULES) for i in S2 if S2[i]["series"] and i in REFS}
    judged = {i: r for i, r in rows.items() if r["ok"] is not None}
    assert sum(r["ok"] for r in judged.values()) == 13 and len(judged) == 14
    # dove la data si ricava, la vegetazione sparisce prima dell'entrata in esercizio, di 11-39 mesi
    leads = [r["lead_before_service_months"] for r in judged.values() if r["lead_before_service_months"] is not None]
    assert leads and min(leads) == 11 and max(leads) == 39
    assert rows["w945724439"]["built_since"] == "2023-11" and rows["w945724439"]["lead_before_service_months"] == 34
    # il caso che non torna: Avalon 3, lavori dal 2021 su un lotto già senza vegetazione nel 2018 (NDVI 0,07)
    assert rows["w86005985"]["ok"] is False and rows["w86005985"]["built_since"] is None


def test_negative_controls():
    res = calibration.evaluate_negatives(NEG, RULES)
    farm = [r for r in res if r["class"] == "farmland"]
    # nessun campo risulta costruito; uno, con NDVI 0,39, resta «non verificabile»
    assert all(r["got"] != "compatibile" for r in farm)
    assert sum(r["got"] == "non_costruito" for r in farm) == 3
    # parcheggi e capannoni risultano costruiti: l'NDVI non distingue un data center da un capannone
    assert sum(r["got"] == "compatibile" for r in res if r["class"] != "farmland") == 7


def test_thresholds_sit_in_a_stable_interval():
    """Le soglie scelte (0,40 e 0,25) danno gli stessi esiti sui siti noti di tutto l'intervallo 0,35-0,40 per 0,25-0,30."""
    sites = {i: v["series"] for i, v in S2.items() if v["series"]}
    sw = {(s["ndvi_vegetated"], s["ndvi_built"]): s for s in calibration.sweep(sites, REFS, NEG, RULES)}
    assert {sw[(v, b)]["sites_ok"] for v in (0.35, 0.40) for b in (0.25, 0.30)} == {13}
    assert sw[(0.40, 0.25)]["farmland_built"] == 0 or sw[(0.40, 0.25)]["farmland_built"] == 1
    assert sw[(0.50, 0.25)]["farmland_built"] == 3                             # alzando la soglia i campi si perdono


def test_opening_prefers_declared_date_and_skips_too_recent_sites():
    assert verify.opening("w1", {"built_since": "2023-11"}, {"w1": "2026-09"}) == ("2026-09", "dichiarata")
    assert verify.opening("w1", {"built_since": "2023-11"}, {}) == ("2023-11", "sentinel2")
    assert verify.opening("w1", {}, None) == (None, None)
    assert verify.too_recent("2026-09", "2026-12-01", RULES) is True
    assert verify.too_recent("2024-10", "2026-12-01", RULES) is False


def test_check_no2_uses_declared_opening_and_does_not_call_the_service_when_too_recent():
    feats = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [9.09, 45.34]},
              "properties": {"id": "w945724439", "it_mw": {"central": 48.0}}}]

    def no_call(*a, **k):
        raise AssertionError("nessuna richiesta: i mesi dopo l'avvio non ci sono ancora")
    out = verify.check_no2(None, feats, {"w945724439": {"built_since": "2023-11"}}, "2018-07-01", "2026-12-01", RULES,
                           fetch=no_call, opened_dates={"w945724439": "2026-09"})
    n = out["w945724439"]
    assert n["result"] == "non_verificabile" and n["opened"] == "2026-09" and n["opened_source"] == "dichiarata"
    assert "2026-09" in n["reason"] and n["reason_en"]


@pytest.mark.skipif(not list(FIX.glob("cdse_s5p_taratura_*.json")), reason="serie NO2 di taratura non registrate")
def test_no2_around_documented_openings_shows_no_anomaly():
    """Con le date di esercizio documentate nessun sito supera la soglia di anomalia: il segnale di un data center
    alimentato dalla rete non si distingue dallo sfondo alla scala di TROPOMI."""
    data = json.loads(sorted(FIX.glob("cdse_s5p_taratura_*.json"))[-1].read_text())["sites"]
    changes = [calibration.evaluate_no2(v["series"], v["in_service"], None, RULES)["change_by_service"] for v in data.values()]
    measured = [c for c in changes if c is not None]
    assert len(measured) == 9 and all(c < RULES.no2_increase for c in measured)
    # rumore del segnale: fra -8% e +3%, ben sotto la soglia del 20%
    assert min(measured) == pytest.approx(0.92, abs=0.005) and max(measured) == pytest.approx(1.026, abs=0.005)
