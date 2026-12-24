"""Pacchetto dei risultati della verifica (issue #56): costruzione, validazione, scaricamento, confronto, uso senza
credenziali. Nessun test usa la rete."""
import copy
import csv
import json

import pytest

from pipeline import verification_bundle as vb
from pipeline import verify


def filled_cache(tmp_path):
    cache = verify.FileCache(tmp_path / "cache")
    cache.put_months("w1", "ndvi", ["2020-01", "2020-02", "2020-03"],
                     [{"month": "2020-01", "ndvi": 0.7, "valid_fraction": 1.0, "read_at": "2026-12-22"},
                      {"month": "2020-03", "ndvi": 0.1, "valid_fraction": 0.9, "read_at": "2026-12-22"}], "2026-12-22")
    cache.put_months("w1", "no2", ["2020-01"],
                     [{"month": "2020-01", "no2_mol_m2": 1e-4, "background_mol_m2": 9e-5, "days": 14, "read_at": "2026-12-22"}],
                     "2026-12-22")
    return cache


def bundle(tmp_path):
    return vb.build("IT", ["w1", "w9"], filled_cache(tmp_path), {"from": "2018-07-01", "to": "2026-12-01"},
                    created_at="2026-12-23T03:00:00+00:00")


def test_build_contains_observations_attribution_and_digest(tmp_path):
    b = bundle(tmp_path)
    assert [(s["osm_id"], s["sensor"]) for s in b["series"]] == [("w1", "ndvi"), ("w1", "no2")]   # w9 non ha serie
    assert b["attribution"] == "Contains modified Copernicus Sentinel data"
    assert "do not measure emissions" in b["note"]
    assert vb.validate(copy.deepcopy(b), "IT") == b
    assert vb.info(b)["last_month"] == "2020-03"


def test_round_trip_into_another_register(tmp_path):
    b = bundle(tmp_path)
    other = verify.FileCache(tmp_path / "altro")
    assert vb.load_into(vb.validate(b), other) == 2
    assert other.get_months("w1", "ndvi") == filled_cache(tmp_path).get_months("w1", "ndvi")


@pytest.mark.parametrize("change, message", [
    (lambda b: b["series"][0]["points"][0].__setitem__("ndvi", 0.1), "impronta"),          # alterato senza ricalcolo
    (lambda b: b.__setitem__("format", "altro"), "formato"),
    (lambda b: b.__setitem__("sha256", "zz"), "impronta"),
])
def test_altered_or_malformed_bundle_is_refused(tmp_path, change, message):
    b = bundle(tmp_path)
    change(b)
    with pytest.raises(vb.BundleError, match=message):
        vb.validate(b)


def resealed(b):
    body = {k: v for k, v in b.items() if k != "sha256"}
    return {**body, "sha256": vb._digest(body)}


@pytest.mark.parametrize("change, message", [
    (lambda b: b["series"][0]["points"][0].__setitem__("ndvi", 7.0), "valore non ammesso"),
    (lambda b: b["series"][0]["points"][0].__setitem__("ndvi", float("nan")), "valore non ammesso"),
    (lambda b: b["series"][0]["points"][0].__setitem__("valid_fraction", None), "valore non ammesso"),
    (lambda b: b["series"][0]["points"][0].__setitem__("ndvi", None), "valore non ammesso"),
    (lambda b: b["series"][1]["points"][0].__setitem__("days", None), "valore non ammesso"),
    (lambda b: b["series"][0]["points"][0].__setitem__("note", "<script>"), "campi non ammessi"),
    (lambda b: b["series"][0].__setitem__("osm_id", "../../etc"), "identificativo"),
    (lambda b: b["series"][0]["points"][0].__setitem__("month", "2031-01"), "mese assente"),
    (lambda b: b["series"].append(copy.deepcopy(b["series"][0])), "ripetuto"),
    (lambda b: b.__setitem__("country", "FR"), "paese"),
])
def test_values_are_checked_even_with_a_valid_digest(tmp_path, change, message):
    """L'impronta si ricalcola facilmente: ogni valore si controlla comunque."""
    b = bundle(tmp_path)
    change(b)
    with pytest.raises(vb.BundleError, match=message):
        vb.validate(resealed(b), "IT")


class Stream:
    def __init__(self, data: bytes, status=200):
        self.data, self.status_code = data, status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def iter_content(self, n):
        for i in range(0, len(self.data), n):
            yield self.data[i:i + n]


def test_fetch_only_https_and_size_limit(tmp_path):
    data = json.dumps(bundle(tmp_path)).encode()
    assert vb.fetch("https://esempio.org/b", get=lambda *a, **k: Stream(data))["country"] == "IT"
    with pytest.raises(vb.BundleError, match="https"):
        vb.fetch("http://esempio.org/b", get=lambda *a, **k: Stream(data))
    with pytest.raises(vb.BundleError, match="oltre"):
        vb.fetch("https://esempio.org/b", max_bytes=100, get=lambda *a, **k: Stream(data))
    with pytest.raises(vb.BundleError, match="JSON"):
        vb.fetch("https://esempio.org/b", get=lambda *a, **k: Stream(b"<html>"))


def test_url_template():
    assert vb.url_for("https://h/api/countries/{country}/verification", "IT") == "https://h/api/countries/IT/verification"


def test_compare_two_readings(tmp_path):
    a = bundle(tmp_path)
    b = copy.deepcopy(a)
    b["series"][0]["points"][1]["ndvi"] = 0.2                    # marzo riletto diverso
    b["series"][1]["points"] = []                                 # NO2 assente nella seconda lettura
    res = vb.compare(a, resealed(b))
    assert res["common_months"] == 2 and res["only_a"] == 1 and res["only_b"] == 0
    assert res["differing"] == [{"osm_id": "w1", "sensor": "ndvi", "month": "2020-03", "a": 0.1, "b": 0.2}]


# ---------- esecuzione senza credenziali ----------

def test_run_without_credentials_uses_bundle_and_no_network(tmp_path, monkeypatch, overpass):
    """Un'installazione senza credenziali carica il pacchetto e rifà la classificazione in locale."""
    from pipeline import carbon
    from pipeline import run as run_mod
    from tests.test_pipeline import LAT0, M_LAT, months

    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.delenv("CDSE_CLIENT_ID", raising=False)
    monkeypatch.delenv("CDSE_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)

    def no_network(*a, **k):
        raise AssertionError("senza credenziali non si chiama il servizio")

    monkeypatch.setattr(verify.sentinel2, "site_ndvi_series", no_network)
    monkeypatch.setattr(verify.s5p, "site_series", no_network)

    # il pacchetto viene da un'istanza che ha verificato: w3 (A2) è ancora un campo
    source = verify.FileCache(tmp_path / "fonte")
    sites, _ = run_mod.osm.parse(overpass)
    a2_lat = LAT0 + 350 * M_LAT
    for s in sites:
        if not s.rings:
            continue
        is_a2 = abs(sum(p["lat"] for p in s.rings[0][:-1]) / 4 - a2_lat) < 1e-6
        pts = months("2020-06", [0.6] * 40 if is_a2 else [0.6] * 10 + [0.1] * 30, "ndvi")
        source.put_months(s.osm_id, "ndvi", [p["month"] for p in pts], pts, "2026-12-22")
    b = vb.build("IT", [s.osm_id for s in sites], source, {"from": "2018-07-01", "to": "2026-12-01"})
    path = tmp_path / "verification_IT.json"
    path.write_text(json.dumps(b))

    # w3 ha anche una potenza dichiarata idonea: smentito, non la deve usare
    from tests.test_declared import row
    declared_file = tmp_path / "declared.csv"
    record = {**row(osm_id="w3", perimeter="edificio"), "pue": ""}
    with declared_file.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, list(record))
        writer.writeheader()
        writer.writerow(record)
    seen = []
    real = run_mod.criticality.assess
    monkeypatch.setattr(run_mod.criticality, "assess", lambda *a: seen.append(a[2:]) or real(*a))
    out = tmp_path / "out"
    summary = run_mod.run("IT", 609, out, overpass_json=dump, with_verify=True, verification_bundle=str(path),
                          declared_file=declared_file)
    assert seen == [(verify.Rules().no2_min_it_mw, verify.Rules().min_footprint_m2)]
    v = summary["verification"]
    assert v["mode"] == "bundle" and v["bundle"]["sha256"] == b["sha256"] and v["cdse_usage"] is None
    assert v["from"] == "2018-07-01" and v["last_month"] == "2023-09"
    feats = {f["properties"]["id"]: f["properties"] for f in json.loads((out / "sites_IT.geojson").read_text())["features"]}
    assert feats["w3"]["verification"]["status"] == "smentito"
    d = feats["w3"]["declared"]
    assert d["status"] == "excluded" and d["reason"] == "sito_smentito" and feats["w3"]["confidence"] != "alta"
    assert feats["w3"]["it_mw"]["central"] == 0 and summary["declared_power"]["sites_used"] == 0
    assert not (out / "verification_IT.json").exists()            # chi non verifica non ripubblica


def test_run_without_credentials_and_without_bundle_stops(tmp_path, monkeypatch, overpass):
    from pipeline import run as run_mod
    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    for k in ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET", "DC_MONITOR_VERIFICATION_URL", "DC_MONITOR_DATABASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(run_mod.carbon, "carbon_intensity", lambda country, cache: (300.0, 2025))     # niente rete
    with pytest.raises(SystemExit, match="credenziali CDSE oppure un pacchetto"):
        run_mod.run("IT", 609, tmp_path, overpass_json=dump, with_verify=True)


def test_api_serves_bundle_only_for_valid_country(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main as api_main
    b = bundle(tmp_path)
    (tmp_path / "verification_IT.json").write_text(json.dumps(b))
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/IT/verification")
        assert r.status_code == 200 and vb.validate(r.json(), "IT")["sha256"] == b["sha256"]
        assert c.get("/api/countries/FR/verification").status_code == 404
        assert c.get("/api/countries/I1/verification").status_code == 422
