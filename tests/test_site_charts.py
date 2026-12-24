"""Serie satellitari nella scheda del sito (issue #57): dati per i grafici, file per paese, rotta dell'API, pagina.
Nessun test usa la rete."""
import json
from pathlib import Path

from pipeline import verify

WEB = Path(__file__).resolve().parent.parent / "web"
RULES = verify.Rules()


def ndvi_points():
    return [{"month": "2023-09", "ndvi": 0.71234, "valid_fraction": 1.0},
            {"month": "2023-10", "ndvi": 0.65, "valid_fraction": 0.2},      # mese nuvoloso
            {"month": "2023-11", "ndvi": 0.15, "valid_fraction": 0.9},
            {"month": "2023-12", "ndvi": None, "valid_fraction": 0.0}]


def no2_points():
    return [{"month": "2023-01", "no2_mol_m2": 1.1e-4, "background_mol_m2": 1.0e-4, "days": 20},
            {"month": "2023-02", "no2_mol_m2": 1.0e-4, "background_mol_m2": 1.0e-4, "days": 3},   # pochi giorni
            {"month": "2023-03", "no2_mol_m2": 1.0e-4, "background_mol_m2": 0, "days": 20}]       # sfondo nullo: scartato


def test_site_chart_marks_months_the_rules_ignore_and_carries_thresholds():
    c = verify.site_chart(ndvi_points(), no2_points(), {"built_since": "2023-11"}, {"change": 1.01}, RULES)
    assert c["ndvi"] == [{"month": "2023-09", "ndvi": 0.712, "ok": True},
                         {"month": "2023-10", "ndvi": 0.65, "ok": False},
                         {"month": "2023-11", "ndvi": 0.15, "ok": True}]
    assert c["ndvi_thresholds"] == {"vegetated": 0.40, "built": 0.25}
    assert c["no2_ratio"] == [{"month": "2023-01", "ratio": 1.1, "ok": True}, {"month": "2023-02", "ratio": 1.0, "ok": False}]
    assert c["built_since"] == "2023-11" and c["no2_change"] == 1.01 and c["no2_increase"] == 1.20
    assert c["last_month"] == "2023-11"


def test_no2_windows_match_the_rules_used_by_no2_check():
    """Finestre del grafico = mesi che no2_check confronta: 24 prima, 6 di avviamento ignorati, 24 dopo."""
    c = verify.site_chart([], no2_points(), {"built_since": "2023-11"}, {}, RULES)
    assert c["no2_windows"] == {"before": ["2021-11", "2023-10"], "after": ["2024-05", "2026-04"]}
    # mese per mese, le finestre coincidono con quelle di no2_check
    opened = verify._idx("2023-11")
    before = [m for m in verify.months_between("2021-01-01", "2027-01-01")
              if opened - RULES.no2_before_months <= verify._idx(m) < opened]
    after = [m for m in verify.months_between("2021-01-01", "2027-01-01")
             if opened + RULES.no2_after_gap_months <= verify._idx(m)
             < opened + RULES.no2_after_gap_months + RULES.no2_after_months]
    assert [before[0], before[-1]] == c["no2_windows"]["before"] and [after[0], after[-1]] == c["no2_windows"]["after"]


def test_site_chart_without_observations_or_opening():
    c = verify.site_chart([], [], {}, {}, RULES)
    assert c["ndvi"] == [] and c["no2_ratio"] == [] and c["no2_windows"] is None and c["last_month"] is None


def test_site_charts_reads_register_and_skips_sites_without_data(tmp_path):
    cache = verify.FileCache(tmp_path)
    cache.put_months("w1", "ndvi", ["2023-09", "2023-10", "2023-11", "2023-12"], ndvi_points(), "2026-12-22")
    feats = [{"properties": {"id": "w1", "verification": {"building": {"built_since": "2023-11"}, "no2": {}}}},
             {"properties": {"id": "w2", "verification": {"building": {}, "no2": {}}}}]
    out = verify.site_charts(cache, feats, RULES, "2023-01-01", "2024-01-01")
    assert list(out) == ["w1"] and out["w1"]["built_since"] == "2023-11" and len(out["w1"]["ndvi"]) == 3
    assert verify.site_charts(None, feats, RULES, "2023-01-01", "2024-01-01") == {}


def test_charts_and_last_month_stay_in_the_verified_period(tmp_path):
    cache = verify.FileCache(tmp_path)
    cache.put_months("w1", "ndvi", ["2023-09", "2023-10", "2023-11", "2023-12"], ndvi_points(), "2026-12-22")
    feats = [{"properties": {"id": "w1"}}]
    (chart,) = verify.site_charts(cache, feats, RULES, "2023-01-01", "2023-11-01").values()
    assert chart["last_month"] == verify.last_observed_month(cache, ["w1"], "2023-01-01", "2023-11-01") <= "2023-10"
    assert verify.site_charts(cache, feats, RULES, "2020-01-01", "2021-01-01") == {}
    assert verify.last_observed_month(cache, ["w1"], "2020-01-01", "2021-01-01") is None


def test_api_serves_one_site_series(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from api import main as api_main
    chart = verify.site_chart(ndvi_points(), [], {"built_since": "2023-11"}, {}, RULES)
    (tmp_path / "observations_IT.json").write_text(json.dumps(
        {"country": "IT", "period": {"from": "2018-07-01", "to": "2026-12-01"}, "last_month": "2023-11", "sites": {"w1": chart}}))
    monkeypatch.setattr(api_main, "DATA", tmp_path)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    monkeypatch.delenv("DC_MONITOR_DATABASE_URL", raising=False)
    api_main._OBS_CACHE.clear()
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/it/sites/w1/observations")
        assert r.status_code == 200 and r.json()["built_since"] == "2023-11" and r.json()["osm_id"] == "w1"
        empty = c.get("/api/countries/IT/sites/w9/observations").json()     # sito senza osservazioni
        assert empty["ndvi"] == [] and empty["no2_ratio"] == [] and empty["last_month"] is None
        assert c.get("/api/countries/FR/sites/w1/observations").status_code == 404
        assert c.get("/api/countries/IT/sites/..%2Fetc/observations").status_code in (404, 422)
        assert c.get("/api/countries/IT/sites/zz1/observations").status_code == 422


def test_run_with_verification_writes_observations(tmp_path, monkeypatch, overpass):
    """L'esecuzione con verifica scrive le serie per la scheda; senza verifica non le scrive."""
    from pipeline import carbon
    from pipeline import run as run_mod
    from pipeline import verification_bundle as vb
    from tests.test_pipeline import months

    dump = tmp_path / "dump.json"
    dump.write_text(json.dumps(overpass))
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    for k in ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET", "DC_MONITOR_DATABASE_URL", "DC_MONITOR_VERIFICATION_URL"):
        monkeypatch.delenv(k, raising=False)
    source = verify.FileCache(tmp_path / "fonte")
    sites, _ = run_mod.osm.parse(overpass)
    pts = months("2020-06", [0.6] * 10 + [0.1] * 30, "ndvi")
    for s in sites:
        if s.rings:
            source.put_months(s.osm_id, "ndvi", [p["month"] for p in pts], pts, "2026-12-22")
    bundle = tmp_path / "b.json"
    bundle.write_text(json.dumps(vb.build("IT", [s.osm_id for s in sites], source, {"from": "2018-07-01", "to": "2026-12-01"})))

    out = tmp_path / "out"
    run_mod.run("IT", 609, out, overpass_json=dump, with_verify=True, verification_bundle=str(bundle))
    obs = json.loads((out / "observations_IT.json").read_text())
    assert obs["country"] == "IT" and obs["sites"]
    some = next(iter(obs["sites"].values()))
    assert some["built_since"] == "2021-04" and some["ndvi_thresholds"]["vegetated"] == RULES.ndvi_vegetated

    plain = tmp_path / "plain"
    run_mod.run("IT", 609, plain, overpass_json=dump)
    assert not (plain / "observations_IT.json").exists()


def test_page_draws_charts_without_libraries_and_as_text_only():
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "createElementNS(SVG" in js and "function lineChart" in js
    assert "innerHTML" not in js                                      # niente HTML costruito da stringhe
    # i grafici dicono a parole che cosa mostrano
    assert '"aria-label": caption' in js and 'el("figcaption", caption)' in js
    # la frase fissa resta accanto ai grafici
    it = json.loads((WEB / "i18n" / "it.json").read_text(encoding="utf-8"))
    assert "non misura le emissioni" in it["note.satellite"]
    # nessuna libreria di grafici aggiunta
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "chart.js" not in html.lower() and "d3" not in html.lower()


def test_no2_windows_follow_the_documented_opening_when_there_is_one():
    """Il grafico usa la stessa apertura del controllo (issue #4): esercizio documentato, non l'inizio dei lavori."""
    c = verify.site_chart([], no2_points(), {"built_since": "2023-11"},
                          {"opened": "2022-05", "opened_source": "dichiarata"}, RULES)
    assert c["built_since"] == "2023-11" and c["no2_opened"] == "2022-05" and c["no2_opened_source"] == "dichiarata"
    assert c["no2_windows"]["before"] == ["2020-05", "2022-04"] and c["no2_windows"]["after"][0] == "2022-11"
