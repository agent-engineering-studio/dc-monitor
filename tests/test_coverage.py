"""Copertura di OSM (issue #21): confronto con i data center noti. Risposte reali in fixture, nessuna rete."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline import ai, coverage

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"


def ref(name, operator="", lat=45.0, lon=9.0, rid="r1"):
    return {"ref_id": rid, "country": "IT", "name": name, "operator": operator, "lat": lat, "lon": lon, "address": "",
            "source_name": "Prova", "source_url": "https://example.org", "license": "CC0 1.0", "read_at": "2026-12-16"}


def site(i, name, operator="", lat=45.0, lon=9.0):
    return {"id": i, "name": name, "operator": operator, "lat": lat, "lon": lon}


DLAT = 1 / 111_195      # un metro in latitudine


# ---------- confronto: casi noti ----------

def test_same_site_close_by_is_present_whatever_the_name():
    r = coverage.classify(ref("Campus Nord"), [site("w1", "", lat=45.0 + 40 * DLAT)], None)
    assert (r["group"], r["osm_id"], r["distance_m"]) == ("presente", "w1", 40)


def test_nearby_but_different_site_is_not_matched():
    r = coverage.classify(ref("Campus Nord", "Alfa"), [site("w1", "Server Farm Beta", "Beta", lat=45.0 + 400 * DLAT)], [])
    assert r["group"] == "assente" and r["to_check"] == {"osm_id": "w1", "distance_m": 400, "name_similarity": 0.0}


def test_name_written_two_ways_is_matched():
    s = site("w1", "ARUBA S.p.A. - IT3 Data Center", lat=45.0 + 400 * DLAT)
    r = coverage.classify(ref("Aruba IT3", "Aruba"), [s], None)
    assert r["group"] == "presente" and r["name_similarity"] == 1.0


def test_far_site_is_not_matched_and_generic_object_counts():
    far = site("w1", "Aruba IT3", lat=45.0 + 900 * DLAT)
    generic = [{"id": "w9", "lat": 45.0 + 30 * DLAT, "lon": 9.0, "tags": {"building": "industrial"}}]
    assert coverage.classify(ref("Aruba IT3"), [far], generic)["group"] == "generico"
    assert coverage.classify(ref("Aruba IT3"), [far], [])["group"] == "assente"
    assert coverage.classify(ref("Aruba IT3"), [far], None)["generic_checked"] is False


@pytest.mark.parametrize("name, hit", [("Data Centre CINECA", True), ("datacenter Est", True), ("CED Regione", True),
                                       ("Polizia Municipale", False), ("Hub Ricerca", False)])
def test_mislabeled_names(name, hit):
    assert bool(coverage.mislabeled([{"id": "w1", "lat": 0, "lon": 0, "tags": {"name": name}}])) is hit


# ---------- dati reali ----------

def known():
    return coverage.parse_known((ROOT / "data_reference" / "known_sites.csv").read_text(encoding="utf-8"), "IT")


def test_wikidata_rows_from_recorded_response():
    """Risposta reale del 16/12/2026: tre voci, una senza coordinate, che si esclude."""
    rows = coverage.wikidata_rows(json.loads((FIXTURES / "wikidata_dc_IT_2026-12-16.json").read_text()), "IT", "2026-12-16")
    assert [r["ref_id"] for r in rows] == ["wikidata:Q115707655", "wikidata:Q142068358"]
    assert rows[1]["operator"] == "Telecom Italia Sparkle" and rows[1]["license"] == "CC0 1.0"
    assert [(r["ref_id"], r["lat"], r["lon"]) for r in rows] == [(k["ref_id"], k["lat"], k["lon"]) for k in known()]


def test_real_overpass_generic_objects():
    """Risposta Overpass reale del 16/12/2026 attorno ai due siti noti."""
    gen = coverage.parse_generic(json.loads((FIXTURES / "overpass_generici_IT_2026-12-16.json").read_text()))
    assert "w149066780" not in {g["id"] for g in gen}                     # il data center taggato non è generico
    assert [m["id"] for m in coverage.mislabeled(gen)] == ["w149066801"]  # «Data Centre CINECA» senza tag


def test_run_writes_candidates_and_coverage_without_touching_the_estimate(tmp_path, monkeypatch):
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    dump = FIXTURES / "overpass_IT_2026-12-13.json"
    without = run_mod.run("IT", 609, tmp_path / "a", overpass_json=dump, known_file=None)
    s = run_mod.run("IT", 609, tmp_path / "b", overpass_json=dump,
                    generic_json=FIXTURES / "overpass_generici_IT_2026-12-16.json")
    feats = lambda d: json.loads((tmp_path / d / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]  # noqa: E731
    assert feats("a") == feats("b") and without["total_mtco2_y"] == s["total_mtco2_y"]     # stima identica
    assert without["coverage"] is None and not (tmp_path / "a" / "candidates_IT.json").exists()
    c = s["coverage"]
    assert (c["known"], c["presente"], c["generico"], c["assente"], c["share_mapped"]) == (2, 1, 1, 0, 0.5)
    assert c["sources"] == [{"name": "Wikidata", "license": "CC0 1.0", "read_at": "2026-12-16", "sites": 2}]
    assert any(src["name"].startswith("Wikidata") and src["read_at"] == "2026-12-16" for src in s["sources"])
    cand = json.loads((tmp_path / "b" / "candidates_IT.json").read_text(encoding="utf-8"))
    groups = {r["ref_id"]: (r["group"], r["osm_id"]) for r in cand["sites"]}
    assert groups == {"wikidata:Q115707655": ("presente", "w149066780"), "wikidata:Q142068358": ("generico", "w280105229")}
    assert [m["id"] for m in cand["mislabeled_nearby"]] == ["w149066801"]


# ---------- proposte del modello ----------

def test_name_match_proposal_carries_provenance_and_changes_no_group():
    reply = SimpleNamespace(model="claude-opus-5-5", stop_reason="end_turn", usage=SimpleNamespace(input_tokens=200, output_tokens=30),
                            content=[SimpleNamespace(type="text", text=json.dumps(
                                {"same_site": True, "reason": "stesso gruppo", "quote": "operatore «Gamma Group»"}))])
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply)))
    k = [ref("Campus Nord", "Gamma Holding")]
    sites = [site("w1", "Server Farm", "Gamma Group", lat=45.0 + 400 * DLAT)]       # parole in comune: 1 su 3
    rows = [coverage.classify(k[0], sites, None)]
    (p,) = coverage.propose_matches(k, rows, sites, ai.Budget(), call_fn=lambda req: ai.call(req, client))
    assert p["same_site"] is True and p["provenance"]["source_url"] == "https://example.org"
    assert rows[0]["group"] == "assente"          # la proposta non cambia il gruppo: decide una persona
