"""Modalità personale (issue #73): intensità per zona da ENTSO-E, solo in locale. Nessun test usa la rete.

L'XML di prova segue lo schema documentato (GL_MarketDocument, TimeSeries, Period, Point) della collezione Postman
ufficiale di ENTSO-E; non è una risposta registrata, perché senza token il servizio non si può interrogare.
"""
import json
import zipfile
from io import BytesIO
from pathlib import Path

import pytest

from pipeline import zonal
from pipeline.config import ZONAL

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
NS = "urn:iec62325.351:tc57wg16:451-6:generationloaddocument:3:0"


def series(psr, start, resolution, values, domain="inBiddingZone_Domain.mRID"):
    pts = "".join(f"<Point><position>{i + 1}</position><quantity>{v}</quantity></Point>" for i, v in enumerate(values))
    return (f"<TimeSeries><mRID>1</mRID><{domain} codingScheme='A01'>10Y1001A1001A73I</{domain}>"
            f"<quantity_Measure_Unit.name>MAW</quantity_Measure_Unit.name><MktPSRType><psrType>{psr}</psrType></MktPSRType>"
            f"<Period><timeInterval><start>{start}</start><end>2025-01-01T02:00Z</end></timeInterval>"
            f"<resolution>{resolution}</resolution>{pts}</Period></TimeSeries>")


XML = (f"<?xml version='1.0' encoding='UTF-8'?><GL_MarketDocument xmlns='{NS}'><mRID>x</mRID>"
       + series("B04", "2025-01-01T00:00Z", "PT15M", [100, 100, 100, 100, 300, 300, 300, 300])   # gas: 100 poi 300 MW
       + series("B16", "2025-01-01T00:00Z", "PT60M", [100, 300])                                 # solare
       + series("B10", "2025-01-01T00:00Z", "PT60M", [999, 999], "outBiddingZone_Domain.mRID")   # pompaggio: consumo
       + "</GL_MarketDocument>")


def test_switch_needs_explicit_choice_and_token():
    assert zonal.enabled({}) is False
    assert zonal.enabled({"ENTSOE_API_TOKEN": "t"}) is False                     # il token da solo non basta
    assert zonal.enabled({"DC_MONITOR_PERSONAL_DATA": "1"}) is False
    assert zonal.enabled({"DC_MONITOR_PERSONAL_DATA": "1", "ENTSOE_API_TOKEN": "t"}) is True
    # mai su un'istanza pubblica né nel flusso di GitHub che costruisce il sito pubblico
    on = {"DC_MONITOR_PERSONAL_DATA": "1", "ENTSOE_API_TOKEN": "t"}
    assert zonal.enabled({**on, "DC_MONITOR_PUBLIC_INSTANCE": "1"}) is False
    assert zonal.enabled({**on, "GITHUB_ACTIONS": "true"}) is False


def test_parse_averages_sub_hourly_values_and_ignores_consumption():
    gen = zonal.parse(XML)
    assert gen == {"2025-01-01T00": {"B04": 100.0, "B16": 100.0}, "2025-01-01T01": {"B04": 300.0, "B16": 300.0}}


def test_hourly_intensity_and_summary():
    h = zonal.hourly_intensity(zonal.parse(XML), ZONAL["factors_g_kwh"])
    assert h == {"2025-01-01T00": pytest.approx(370.6 / 2), "2025-01-01T01": pytest.approx(370.6 / 2)}
    s = zonal.summarize({"2025-01-01T00": 100.0, "2025-01-01T01": 300.0, "2025-02-01T00": 200.0})
    assert s["mean_g_kwh"] == 200.0 and s["monthly"] == {"2025-01": 200.0, "2025-02": 200.0} and s["hours"] == 3
    assert zonal.summarize({})["mean_g_kwh"] is None


def test_zones_cover_every_region_with_its_eic():
    zones = zonal.load_zones(zonal.ZONES_FILE.read_text(encoding="utf-8"))
    regions = json.loads((ROOT / "pipeline" / "boundaries" / "regions_IT.geojson").read_text())
    assert set(zones) == {f["properties"]["region_code"] for f in regions["features"]}
    assert zones["IT-25"] == {"zone": "NORD", "eic": "10Y1001A1001A73I"}
    assert zones["IT-55"]["zone"] == "CSUD" and zones["IT-57"]["zone"] == "CNOR"      # GME 2023
    assert len({z["zone"] for z in zones.values()}) == 7


def test_request_is_one_calendar_year_in_utc():
    assert zonal.request_params("10Y1001A1001A73I", 2025) == {
        "documentType": "A75", "processType": "A16", "in_Domain": "10Y1001A1001A73I",
        "periodStart": "202501010000", "periodEnd": "202601010000"}


def test_fetch_retries_and_never_leaks_the_token():
    calls = []

    class R:
        def __init__(self, code, text=""):
            self.status_code, self.text, self.headers = code, text, {}

    replies = [R(503), R(200, XML)]
    out = zonal.fetch("segreto", "E", 2025, get=lambda *a, **k: calls.append(k["params"]) or replies.pop(0), sleep=lambda s: None)
    assert out == XML and len(calls) == 2 and calls[0]["securityToken"] == "segreto"
    with pytest.raises(RuntimeError) as e:
        zonal.fetch("segreto", "E", 2025, get=lambda *a, **k: R(401), sleep=lambda s: None)
    assert "segreto" not in str(e.value)
    assert zonal.redact("https://x/api?securityToken=abc123&documentType=A75") == "https://x/api?securityToken=[redatto]&documentType=A75"


def test_compute_assigns_each_site_its_zone_and_keeps_going_on_errors():
    zones = zonal.load_zones(zonal.ZONES_FILE.read_text(encoding="utf-8"))

    def fake(eic, year):
        if eic == "10Y1001A1001A74G":
            raise RuntimeError("HTTP 503")
        return XML
    d = zonal.compute({"w1": "IT-25", "w2": "IT-88", "w3": ""}, 2025, "t", zones, fetch_fn=fake)
    assert d["personal_use_only"] is True and "Non pubblicare" in d["notice"]
    assert d["sites"] == {"w1": {"zone": "NORD", "ci_g_kwh": pytest.approx(185.3, abs=0.1)}}   # Sardegna in errore
    assert set(d["errors"]) == {"SARD"} and len(d["zones"]) == 6


def run_it(out, monkeypatch, personal):
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    if personal:
        monkeypatch.delenv("GITHUB_ACTIONS", raising=False)            # i test girano anche in GitHub Actions
        monkeypatch.delenv("DC_MONITOR_PUBLIC_INSTANCE", raising=False)
        monkeypatch.setenv("DC_MONITOR_PERSONAL_DATA", "1")
        monkeypatch.setenv("ENTSOE_API_TOKEN", "segreto")
        monkeypatch.setattr(zonal, "fetch", lambda token, eic, year: XML)
    else:
        monkeypatch.delenv("DC_MONITOR_PERSONAL_DATA", raising=False)
    return run_mod.run("IT", 609, out, overpass_json=FIX / "overpass_IT_2026-12-13.json")


def test_personal_mode_never_changes_the_public_files(tmp_path, monkeypatch):
    run_it(tmp_path / "pub", monkeypatch, False)
    run_it(tmp_path / "pers", monkeypatch, True)
    assert not (tmp_path / "pub" / "personal").exists()
    zfile = tmp_path / "pers" / "personal" / "zonal_IT.json"
    data = json.loads(zfile.read_text())
    assert data["personal_use_only"] and data["sites"] and "segreto" not in zfile.read_text()
    def strip(t):
        return json.dumps({k: v for k, v in json.loads(t).items() if k != "generated_at"}, sort_keys=True)

    for name in ("sites_IT.geojson", "summary_IT.json", "analysis_IT.json"):
        a = (tmp_path / "pub" / name).read_text()
        b = (tmp_path / "pers" / name).read_text()
        assert strip(a) == strip(b), name                              # identici, salvo la data di generazione
        assert "personal" not in b and "zonal" not in b.lower()


def test_download_package_and_api_keep_personal_data_private(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main as api_main
    run_it(tmp_path, monkeypatch, True)
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    monkeypatch.delenv("DC_MONITOR_PUBLIC_INSTANCE", raising=False)
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/IT/personal/zonal")
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store" and "noindex" in r.headers["x-robots-tag"]
        z = zipfile.ZipFile(BytesIO(c.get("/api/countries/IT/download").content))
        assert not any("personal" in n or "zonal" in n for n in z.namelist())
        assert all("Uso personale" not in z.read(n).decode("utf-8", "ignore") for n in z.namelist())
        monkeypatch.setenv("DC_MONITOR_PUBLIC_INSTANCE", "1")
        assert c.get("/api/countries/IT/personal/zonal").status_code == 404     # un'istanza pubblica non li serve


def test_response_structure_observed_from_entsoe():
    """Struttura di una risposta reale (23/12/2026, zona NORD, un giorno) con quantità sintetiche: intervalli di 15
    minuti, curva A03, a volte più Period per la stessa fonte, e serie di consumo (outBiddingZone) per pompaggio e accumuli."""
    x = (FIX / "entsoe_a75_sintetico.xml").read_text(encoding="utf-8")
    assert "securityToken" not in x and "quantità sintetiche" in x
    gen = zonal.parse(x)
    assert len(gen) == 24 and min(gen) == "2025-01-01T00" and max(gen) == "2025-01-01T23"
    # una fonte con un solo punto (B05) copre tutto il giorno; senza ricostruzione starebbe solo nella prima ora
    assert all({"B01", "B03", "B04", "B05", "B11", "B12", "B16", "B19", "B20"} <= set(by) for by in gen.values())
    assert len({by["B05"] for by in gen.values()}) == 1


def test_a03_blocks_last_until_the_next_point():
    """Un valore ripetuto manca nella risposta: vale fino al punto dopo, l'ultimo fino alla fine del Period."""
    def block(psr, points, curve):
        pts = "".join(f"<Point><position>{p}</position><quantity>{v}</quantity></Point>" for p, v in points)
        return (f"<TimeSeries><inBiddingZone_Domain.mRID>z</inBiddingZone_Domain.mRID>{curve}<MktPSRType><psrType>{psr}</psrType>"
                f"</MktPSRType><Period><timeInterval><start>2025-01-01T00:00Z</start><end>2025-01-01T03:00Z</end></timeInterval>"
                f"<resolution>PT30M</resolution>{pts}</Period></TimeSeries>")

    def doc(curve):
        return (f"<GL_MarketDocument xmlns='{NS}'>" + block("B04", [(1, 100), (4, 300)], curve) + block("B16", [(1, 50)], curve)
                + "</GL_MarketDocument>")

    gen = zonal.parse(doc("<curveType>A03</curveType>"))
    assert gen == {"2025-01-01T00": {"B04": 100.0, "B16": 50.0}, "2025-01-01T01": {"B04": 200.0, "B16": 50.0},
                   "2025-01-01T02": {"B04": 300.0, "B16": 50.0}}
    # con punti a intervallo fisso (A01) una posizione assente è un dato mancante, non un valore ripetuto
    assert zonal.parse(doc("<curveType>A01</curveType>")) == {"2025-01-01T00": {"B04": 100.0, "B16": 50.0},
                                                              "2025-01-01T01": {"B04": 300.0}}


def test_coal_derived_gas_uses_the_syngas_factor():
    """B03 in Italia è il gas di sintesi di Sarroch: ISPRA lo conta fra i prodotti petroliferi (tabella 1.1)."""
    assert ZONAL["factors_g_kwh"]["B03"] == ZONAL["factors_g_kwh"]["B06"] == 497.2


# ---------- medie pubblicabili (issue #81) ----------

def test_aggregates_keep_only_means_never_hourly_series():
    zones = zonal.load_zones(zonal.ZONES_FILE.read_text(encoding="utf-8"))
    d = zonal.compute({}, 2025, "t", zones, fetch_fn=lambda eic, y: XML)
    agg = zonal.aggregates(d)
    text = json.dumps(agg)
    series = {k: v for k, v in agg.items() if k != "generated_at"}         # l'ora del calcolo, da sola, può essere T00
    assert "hourly" not in text and "T00" not in json.dumps(series)         # nessuna serie oraria
    assert agg["zones"]["NORD"] == {"eic": "10Y1001A1001A73I", "mean_g_kwh": 185.3, "hours": 2, "monthly": {"2025-01": 185.3}}
    assert "ENTSO-E" in agg["attribution"] and "ISPRA" in agg["attribution"]


def test_site_zones_from_reference():
    zones = zonal.load_zones(zonal.ZONES_FILE.read_text(encoding="utf-8"))
    ref = {"year": 2025, "zones": {"NORD": {"mean_g_kwh": 233.0}, "SARD": {"mean_g_kwh": None}}}
    assert zonal.site_zones(ref, {"w1": "IT-25", "w2": "IT-88", "w3": ""}, zones) == {
        "w1": {"zone": "NORD", "mean_g_kwh": 233.0, "year": 2025}}


def test_published_reference_file_has_no_hourly_data_and_every_zone():
    ref = zonal.latest_reference("IT")
    if ref is None:
        pytest.skip("file di riferimento non ancora generato")
    assert "hourly" not in json.dumps(ref) and len(ref["zones"]) == 7
    assert all(v["mean_g_kwh"] and len(v["monthly"]) == 12 for v in ref["zones"].values())
    assert ref["zones"]["SARD"]["mean_g_kwh"] < 600                          # dopo la correzione del gas di sintesi


def test_zip_never_contains_zone_values():
    from pipeline import export
    zones, osm = {"name": "Medie calcolate da dati ENTSO-E (Terna)"}, {"name": "OpenStreetMap"}
    coll = {"type": "FeatureCollection", "sources": [zones, osm],
            "features": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [9, 45]},
            "properties": {"id": "w1", "name": "x", "ci_zone": {"zone": "NORD", "mean_g_kwh": 233.0, "year": 2025}}}]}
    summ = {"country": "IT", "carbon_intensity_zones": {"published": True}, "sources": [
        {"name": "Medie annue e mensili dell'intensità per zona di mercato, calcolate da dc-monitor da dati ENTSO-E (Terna)"},
        {"name": "OpenStreetMap"}]}
    c2, s2 = export._without_zones(coll, summ)
    assert c2["sources"] == [osm]
    assert "ci_zone" not in c2["features"][0]["properties"] and "carbon_intensity_zones" not in s2
    assert [s["name"] for s in s2["sources"]] == ["OpenStreetMap"]
    assert "ci_zone" in coll["features"][0]["properties"]                    # l'originale, servito dal sito, resta intatto
