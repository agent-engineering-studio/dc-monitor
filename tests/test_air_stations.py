"""Centraline NO2 di ARPA Lombardia (issue #126), sulla risposta reale del 25 dicembre 2026."""
import json
from pathlib import Path

import pytest
import requests

from pipeline import air_stations
from pipeline.config import AIR_STATIONS

DOC = json.loads((Path(__file__).parent / "fixtures" / "arpa_lombardia_no2_2026-12-25.json").read_text(encoding="utf-8"))


class Reply:
    def __init__(self, body, ok=True):
        self.body, self.ok = body, ok

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError("503")

    def json(self):
        return self.body


def service(calls=None):
    def get(url, params, timeout):
        if calls is not None:
            calls.append((url, params))
        return Reply(DOC["stations"] if AIR_STATIONS["stations"] in url else DOC["values"])
    return get


def site(lon=8.860874, lat=45.09925):
    return {"geometry": {"coordinates": [lon, lat]}, "properties": {"id": "w1"}}


def test_ferrera_gets_its_nearest_station_with_the_mean_of_the_year():
    f, rome = site(), site(12.49, 41.89)
    assert air_stations.attach([f, rome], *air_stations.fetch(2025, get=service()), 2025) == 1
    s = f["properties"]["air_station"]
    assert s.pop("distance_km") == pytest.approx(1.9, abs=0.05)
    assert s == {"name": "Ferrera Erbognone ENI", "municipality": "Ferrera Erbognone", "year": 2025, "no2_ug_m3": 14.4,
                 "hours": 8632, "url": "https://www.dati.lombardia.it/d/ib47-atvt"}
    assert "air_station" not in rome["properties"]


def test_only_valid_hours_count_and_too_few_give_no_mean():
    bad = {"stato": "NA", "n": "13", "media": "-9999"}
    assert air_stations.annual_mean([bad, {"stato": "VA", "n": "8632", "media": "14.43"}], 2025, 0.75) == {
        "no2_ug_m3": 14.4, "hours": 8632}
    assert air_stations.annual_mean([bad, {"stato": "VA", "n": "6569", "media": "20"}], 2025, 0.75) is None
    assert air_stations.annual_mean([bad], 2025, 0.75) is None
    assert air_stations.annual_mean([], 2025, 0.75) is None


def test_a_station_without_a_mean_is_shown_without_a_number():
    f = site(8.90418742, 45.10277464)                                  # Sannazzaro: nessuna misura nel 2025
    air_stations.attach([f], *air_stations.fetch(2025, get=service()), 2025)
    s = f["properties"]["air_station"]
    assert s["name"].startswith("Sannazzaro") and s["no2_ug_m3"] is None and s["hours"] is None


def test_the_service_is_asked_for_the_active_stations_and_the_whole_year():
    calls = []
    air_stations.fetch(2025, get=service(calls))
    assert "datastop is null" in calls[0][1]["$where"]
    where = calls[1][1]["$where"]
    assert "2025-01-01" in where and "2026-01-01" in where and "'9993'" in where


def test_an_error_of_the_service_is_not_hidden():
    with pytest.raises(requests.HTTPError):
        air_stations.fetch(2025, get=lambda *a, **k: Reply([], ok=False))


@pytest.mark.parametrize("bad", [[], {"error": True}, [{"idsensore": None, "lat": "45", "lng": "9"}]])
def test_an_answer_without_stations_is_an_error_and_not_an_empty_result(bad):
    with pytest.raises(ValueError, match="ARPA"):
        air_stations.fetch(2025, get=lambda *a, **k: Reply(bad))


def test_an_answer_without_measurements_is_an_error():
    def get(url, params, timeout):
        return Reply(DOC["stations"] if AIR_STATIONS["stations"] in url else [])
    with pytest.raises(ValueError, match="ARPA"):
        air_stations.fetch(2025, get=get)


def test_numeric_ids_are_read_like_text():
    def numbers(rows):
        return [{**r, "idsensore": int(r["idsensore"])} for r in rows]
    f = site()
    air_stations.attach([f], *air_stations.fetch(2025, get=lambda url, params, timeout: Reply(
        numbers(DOC["stations"] if AIR_STATIONS["stations"] in url else DOC["values"]))), 2025)
    assert f["properties"]["air_station"]["no2_ug_m3"] == 14.4
