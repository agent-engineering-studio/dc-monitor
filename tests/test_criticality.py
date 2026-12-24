"""Criticità dei siti (issue #82): segnali su valori noti, senza rete."""
from pipeline import criticality
from pipeline.config import CRITICALITY

MIN_M2 = 1000


def site(status="coerente", building="compatibile", no2="non_verificabile", mw=1.0, combustion=False, sid="w1", m2=500):
    return {"id": sid, "footprint_m2": m2, "it_mw": {"low": mw / 2, "central": mw, "high": mw * 2},
            "onsite_generation": {"combustion": combustion} if combustion else None,
            "verification": {"status": status, "building": {"result": building}, "no2": {"result": no2}}}


def codes(p, air=None, no2_min_mw=20):
    return [s["code"] for s in criticality.signals(p, air, no2_min_mw, MIN_M2)]


def test_esiti_del_satellite():
    assert codes(site("sottostimato", no2="anomalia", mw=30)) == ["sottostimato"]
    assert codes(site("smentito", building="non_costruito")) == ["smentito"]


def test_coerente_piccolo_senza_segnali():
    assert codes(site()) == []


def test_combustione_senza_verifica():
    # generatori mappati e nessun confronto NO2
    s = criticality.signals(site(combustion=True), None, 20, MIN_M2)
    assert s == [{"code": "combustione", "mapped": True, "it_mw": 1.0}]
    # nessun generatore mappato ma potenza sopra la soglia NO2, confronto non riuscito
    assert codes(site(mw=25)) == ["combustione"]
    # confronto NO2 riuscito e compatibile: nessun segnale di combustione
    assert codes(site(no2="nessuna_anomalia", mw=25, combustion=True)) == []
    # sottostimato: il segnale di combustione è già quello
    assert codes(site("sottostimato", no2="anomalia", mw=25, combustion=True)) == ["sottostimato"]


def test_aria_gia_carica_sopra_soglia():
    soglia = CRITICALITY["air_loaded_mol_m2"]
    s = criticality.signals(site(), {"no2_mol_m2": soglia * 1.2, "months": 12}, 20, MIN_M2)
    assert [x["code"] for x in s] == ["aria"] and s[0]["months"] == 12
    assert codes(site(), {"no2_mol_m2": soglia * 0.8, "months": 12}) == []


def test_punto_cieco():
    big = CRITICALITY["blind_min_mw"]
    assert codes(site("non verificabile", building="non_verificabile", mw=big)) == ["cieco"]
    assert codes(site("non verificabile", building="non_verificabile", mw=big - 0.1)) == []
    # un'impronta osservabile senza esito (nubi, superficie mista, servizio fermo) non è un limite fisico
    assert codes(site("non verificabile", building="non_verificabile", mw=big, m2=MIN_M2)) == []
    # un punto è sempre cieco: la sua potenza è l'ipotesi uguale per tutti, la dimensione vera non si conosce
    pt = {**site("non verificabile", building="non_verificabile", mw=1.7), "kind": "point"}
    assert criticality.signals(pt, None, 20, MIN_M2) == [{"code": "cieco", "it_mw": 1.7, "point": True}]


def test_ordine_di_priorita():
    p = site("non verificabile", building="non_verificabile", mw=25, combustion=True)
    air = {"no2_mol_m2": 1e-4, "months": 12}
    assert codes(p, air) == ["combustione", "aria", "cieco"]


def test_air_mean_esclude_mesi_poco_osservati():
    series = [{"month": f"2026-{m:02d}", "no2_mol_m2": 1e-4, "days": 10} for m in range(1, 7)]
    series.append({"month": "2026-07", "no2_mol_m2": 9e-4, "days": 2})
    assert criticality.air_mean(series, min_days=5, min_months=6) == {"no2_mol_m2": 1e-4, "months": 6}
    assert criticality.air_mean(series[:5], min_days=5, min_months=6) is None


def test_air_window_dodici_mesi_interi():
    assert criticality.air_window("2026-12-01", 12) == ("2025-12-01", "2026-12-01")
    assert criticality.air_window("2026-01-01", 12) == ("2025-01-01", "2026-01-01")


def test_assess_scrive_il_sito_e_il_riepilogo():
    feats = [{"properties": site(sid="a", mw=25)}, {"properties": site(sid="b")}]
    out = criticality.assess(feats, {"a": {"no2_mol_m2": 1.1e-4, "months": 12}}, 20, MIN_M2)
    assert feats[0]["properties"]["criticality"] == {
        "signals": [{"code": "combustione", "mapped": False, "it_mw": 25.0},
                    {"code": "aria", "umol_m2": 110.0, "months": 12}],
        "main": "combustione", "air_umol_m2": 110.0}
    assert feats[1]["properties"]["criticality"]["main"] is None
    assert out["by_signal"]["combustione"] == 1 and out["by_signal"]["aria"] == 1 and out["none"] == 1


def test_air_levels_una_lettura_per_cella(tmp_path):
    from pipeline import verify
    calls = []

    def fetch(lat, lon, a, b):
        calls.append((a, b))
        return [{"month": f"2026-0{m}", "no2_mol_m2": 9e-5, "days": 12} for m in range(1, 10)]
    feats = [{"geometry": {"coordinates": [9.10, 45.40]}, "properties": {"id": "a"}},
             {"geometry": {"coordinates": [9.101, 45.401]}, "properties": {"id": "b"}}]
    out = criticality.air_levels(None, feats, "2026-12-01", verify.FileCache(tmp_path), min_days=5, fetch=fetch)
    assert len(calls) == 1
    assert out["a"]["months"] == 9 and out["b"]["no2_mol_m2"] == 9e-5
    # seconda esecuzione: tutto dal registro, nessuna richiesta
    criticality.air_levels(None, feats, "2026-12-01", verify.FileCache(tmp_path), min_days=5, offline=True)
    assert len(calls) == 1
