"""Collaudo Copernicus (issue #3): lettura delle risposte reali registrate il 22/12/2026, rinnovo del token,
ripetizione delle richieste, finestra NO2, filtri di qualità e cache. Nessun test usa la rete."""
import json
from pathlib import Path

import pytest

from pipeline import s5p, sentinel2, verify

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class Resp:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body or {}, headers or {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


# ---------- risposte reali ----------

def test_s5p_real_daily_response_gives_monthly_means_with_days():
    """Noviglio 2024, intervalli giornalieri: dodici mesi tutti presenti, con il ciclo stagionale atteso."""
    series = s5p.parse_response(load("cdse_s5p_noviglio_2024_giornaliero_2026-12-22.json"))
    assert [m["month"] for m in series] == [f"2024-{i:02d}" for i in range(1, 13)]
    assert [m["days"] for m in series] == [16, 13, 16, 21, 18, 17, 28, 27, 16, 12, 14, 24]
    values = {m["month"]: m["no2_mol_m2"] for m in series}
    assert all(1e-5 < v < 1e-3 for v in values.values())     # ordine di grandezza atteso per l'NO2 troposferico
    assert values["2024-01"] == pytest.approx(1.7604e-4, rel=1e-3)
    assert values["2024-07"] < values["2024-01"] / 3            # d'estate l'NO2 è molto più basso


def test_s5p_request_asks_daily_intervals():
    req = s5p.build_request(45.5, 9.2, 0.05, "2026-01-01", "2026-03-01")
    assert req["input"]["data"][0]["type"] == "sentinel-5p-l2"
    assert req["input"]["bounds"]["bbox"] == pytest.approx([9.15, 45.45, 9.25, 45.55])
    assert req["aggregation"]["aggregationInterval"] == {"of": "P1D"}
    assert req["aggregation"]["resx"] == 0.025


def test_s5p_request_has_no_timeliness_filter():
    """Con OFFL il catalogo parte da luglio 2022 (osservato il 22/12/2026): senza filtro c'è anche RPRO."""
    req = s5p.build_request(45.5, 9.2, 0.05, "2019-03-01", "2019-04-01")
    assert "dataFilter" not in req["input"]["data"][0]


def test_s5p_year_chunks():
    assert s5p.year_chunks("2021-11-01", "2024-05-01") == [
        ("2021-11-01", "2022-01-01"), ("2022-01-01", "2023-01-01"), ("2023-01-01", "2024-01-01"), ("2024-01-01", "2024-05-01")]
    assert s5p.year_chunks("2024-03-01", "2024-04-01") == [("2024-03-01", "2024-04-01")]


def test_s5p_site_series_joins_chunks(monkeypatch):
    calls = []

    def fake_post(token, body, **kw):
        tr = body["aggregation"]["timeRange"]
        calls.append((tr["from"][:10], tr["to"][:10]))
        half = body["input"]["bounds"]["bbox"][2] - 9.0
        day = {"interval": {"from": tr["from"]},
               "outputs": {"no2": {"bands": {"B0": {"stats": {"mean": 1e-4 if half < 0.1 else 5e-5,
                                                               "sampleCount": 16, "noDataCount": 0}}}}}}
        return {"data": [day]}

    monkeypatch.setattr(s5p, "post_statistics", fake_post)
    out = s5p.site_series("t", 45.0, 9.0, "2022-11-01", "2024-02-01")
    assert len(calls) == 6                                      # 3 tratti per il sito e 3 per lo sfondo
    assert [m["month"] for m in out["series"]] == ["2022-11", "2023-01", "2024-01"]
    assert out["site_over_background"] == pytest.approx(2.0)


def test_s5p_nan_as_string_and_empty_days_are_skipped():
    def day(d, mean, n, nodata):
        return {"interval": {"from": f"2026-01-{d:02d}T00:00:00Z"},
                "outputs": {"no2": {"bands": {"B0": {"stats": {"mean": mean, "sampleCount": n, "noDataCount": nodata}}}}}}
    payload = {"data": [day(1, 1.0e-4, 16, 0), day(2, "NaN", 16, 16), day(3, 3.0e-4, 16, 4)]}
    assert s5p.parse_response(payload) == [{"month": "2026-01", "no2_mol_m2": pytest.approx(2.0e-4), "days": 2}]


def test_sentinel2_real_response_noviglio_built_since_late_2023():
    """Campo agricolo fino a ottobre 2023, poi NDVI fra 0,1 e 0,2: vegetazione rimossa a novembre 2023."""
    series = sentinel2.parse_response(load("cdse_s2_noviglio_2022-2026_2026-12-22.json"))
    assert len(series) == 55                                    # 59 mesi meno i 4 interamente nuvolosi
    by_month = {m["month"]: m for m in series}
    assert by_month["2022-01"]["valid_fraction"] == pytest.approx(1797 / 1797, abs=0.001)
    assert by_month["2026-01"]["valid_fraction"] == pytest.approx(10 / 1797, abs=0.001)
    result = verify.building_check(series, verify.Rules())
    assert result["result"] == "compatibile" and result["built_since"] == "2023-11"
    assert result["ndvi_recent"] < 0.25


def test_building_check_ignores_months_with_few_valid_pixels():
    """Un mese con pochi pixel validi non deve spostare la data di inizio dei lavori."""
    series = [{"month": f"2024-{i:02d}", "ndvi": 0.1, "valid_fraction": 1.0} for i in range(1, 13)]
    series[5] = {"month": "2024-06", "ndvi": 0.9, "valid_fraction": 0.01}       # giugno: 1% di pixel validi
    assert verify.building_check(series, verify.Rules())["built_since"] is None  # ignorato: sempre costruito
    series[5]["valid_fraction"] = 1.0                                            # lo stesso mese, ben osservato
    assert verify.building_check(series, verify.Rules())["built_since"] == "2024-07"


# ---------- token, richieste, consumo ----------

def test_token_source_renews_before_expiry_and_counts_usage():
    calls, now = [], [0.0]

    def post(url, data, timeout):
        calls.append(data["grant_type"])
        return Resp(body={"access_token": f"t{len(calls)}", "expires_in": 1800})

    src = s5p.TokenSource("id", "segreto", post=post, clock=lambda: now[0])
    assert src() == "t1" and src() == "t1"
    now[0] = 1800 - 60                                          # entro il margine di rinnovo
    assert src() == "t2" and len(calls) == 2
    src.record(2.4)
    src.record(1.6)
    assert src.usage() == {"requests": 2, "processing_units": 4.0}


def test_token_source_requires_credentials(monkeypatch):
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="CDSE_CLIENT_ID"):
        s5p.TokenSource()


def test_retry_after_is_in_milliseconds():
    """Valore osservato il 27/12/2026 (issue #187): in secondi sarebbero 32 minuti."""
    assert [s5p.retry_wait_s({"Retry-After": "1913"}, a) for a in range(3)] == [6.913, 11.913, 21.913]
    assert s5p.retry_wait_s({}, 1) == 20 and s5p.retry_wait_s({"Retry-After": "Sun, 27 Dec 2026 15:00:00 GMT"}, 0) == 10


def test_post_statistics_retries_on_429_and_records_processing_units():
    answers = [Resp(429, headers={"Retry-After": "1913"}), Resp(503), Resp(200, {"data": []}, {"x-processingunits-spent": "2.4"})]
    slept, recorded = [], []

    class Tok:
        def __call__(self):
            return "t"

        def record(self, pu):
            recorded.append(pu)

    out = s5p.post_statistics(Tok(), {}, post=lambda *a, **k: answers.pop(0), sleep=slept.append)
    assert out == {"data": []} and slept == [6.913, 20] and recorded == [2.4]


def test_post_statistics_gives_up_after_retries():
    with pytest.raises(RuntimeError, match="HTTP 500"):
        s5p.post_statistics("t", {}, retries=1, post=lambda *a, **k: Resp(500), sleep=lambda s: None)


# ---------- finestra NO2, filtri e cache ----------

def test_no2_window_limited_to_months_used_by_the_check():
    r = verify.Rules()
    assert verify.no2_window("2023-11", "2018-07-01", "2026-12-01", r) == ("2021-11-01", "2026-05-01")
    assert verify.no2_window("2019-03", "2018-07-01", "2026-12-01", r) == ("2018-07-01", "2021-09-01")
    assert verify.no2_window("2026-01", "2018-07-01", "2026-12-01", r) == ("2024-01-01", "2026-12-01")


def test_no2_check_ignores_months_with_few_days_and_months_after_window():
    from tests.test_pipeline import no2_series
    r = verify.Rules()
    series = no2_series("2020-01", [1.0] * 24 + [1.0] * 6 + [1.0] * 24 + [3.0] * 12)   # apertura 2022-01
    assert verify.no2_check(series, "2022-01", 80, r)["result"] == "nessuna_anomalia"  # l'aumento è oltre la finestra
    few = [{**m, "days": 2} for m in series]
    assert verify.no2_check(few, "2022-01", 80, r)["result"] == "non_verificabile"


def test_check_no2_uses_window_cache_and_does_not_refetch(tmp_path):
    from tests.test_pipeline import no2_series
    cache, asked = verify.FileCache(tmp_path), []

    def fetch(token, lat, lon, d_from, d_to):
        asked.append((d_from, d_to))
        return {"series": no2_series("2021-11", [1.0] * 24 + [1.0] * 6 + [1.0] * 24)}

    feats = [{"geometry": {"coordinates": [9.08, 45.33]}, "properties": {"id": "w1", "it_mw": {"central": 100}}}]
    b = {"w1": {"built_since": "2023-11"}}
    for _ in range(2):
        out = verify.check_no2("t", feats, b, "2018-07-01", "2026-12-01", verify.Rules(), fetch=fetch, cache=cache)
        assert out["w1"]["result"] == "nessuna_anomalia"
    assert asked == [("2021-11-01", "2026-05-01")]              # la seconda volta la serie arriva dalla cache


def test_an_opening_before_the_observed_period_does_not_take_a_slot():
    """Eni Ferrera, in esercizio da ottobre 2013: nessun mese osservabile prima, quindi non occupa il posto di un altro sito."""
    asked = []

    def fetch(token, lat, lon, d_from, d_to):
        asked.append(lat)
        return {"series": []}

    feats = [{"geometry": {"coordinates": [9.0, lat]}, "properties": {"id": i, "it_mw": {"central": mw}}}
             for i, lat, mw in (("eni", 45.0, 100), ("b", 41.9, 50))]
    out = verify.check_no2("t", feats, {"b": {"built_since": "2023-01"}}, "2018-07-01", "2026-12-01", verify.Rules(), top=1,
                           fetch=fetch, opened_dates={"eni": "2013-10"})
    assert asked == [41.9] and "prima dell'avvio" in out["eni"]["reason"] and "fuori dai" not in out["b"]["reason"]
    assert not verify.too_old("2019-01", "2018-07-01", verify.Rules()) and verify.too_old("2018-12", "2018-07-01", verify.Rules())


def test_check_no2_failure_of_one_site_does_not_stop_others():
    def fetch(token, lat, lon, d_from, d_to):
        if lat > 45:
            raise RuntimeError("HTTP 503")
        return {"series": []}

    feats = [{"geometry": {"coordinates": [9.0, lat]}, "properties": {"id": i, "it_mw": {"central": 100}}}
             for i, lat in (("a", 45.5), ("b", 41.9))]
    b = {"a": {"built_since": "2023-01"}, "b": {"built_since": "2023-01"}}
    out = verify.check_no2("t", feats, b, "2018-07-01", "2026-12-01", verify.Rules(), fetch=fetch)
    assert "non disponibile" in out["a"]["reason"] and out["b"]["result"] == "non_verificabile"


def test_post_statistics_retries_after_read_timeout():
    """Osservato il 23/12/2026: una richiesta di un anno senza risposta entro 600 s. Si ripete, poi si arrende."""
    import requests as rq

    class Ok:
        status_code, headers = 200, {"x-processingunits-spent": "1.2"}

        def raise_for_status(self):
            pass

        def json(self):
            return {"data": []}

    calls = []

    def post(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise rq.ReadTimeout("read timed out")
        return Ok()

    assert s5p.post_statistics("t", {}, post=post, sleep=lambda s: None) == {"data": []} and len(calls) == 2

    def always(*a, **k):
        raise rq.ConnectionError("reset")
    with pytest.raises(rq.ConnectionError):
        s5p.post_statistics("t", {}, retries=2, post=always, sleep=lambda s: None)
