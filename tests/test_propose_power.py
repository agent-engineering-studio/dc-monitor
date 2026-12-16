"""Proposte di potenza lette da un modello (issue #20). Documenti e risposte in fixture, nessuna rete."""
import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline import ai
from pipeline import propose_power as pp

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)


def fake_call(reply_name):
    d = json.loads((FIXTURES / reply_name).read_text(encoding="utf-8"))
    reply = SimpleNamespace(model=d["model"], stop_reason=d["stop_reason"],
                            content=[SimpleNamespace(**b) for b in d["content"]], usage=SimpleNamespace(**d["usage"]))
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply)))
    return lambda req: ai.call(req, client)


def propose(doc, reply):
    document = (FIXTURES / doc).read_text(encoding="utf-8")
    return pp.propose("w945724439", document, "https://example.org/doc", "Documento di prova", "2026-12-16",
                      ai.Budget(), call_fn=fake_call(reply), now=NOW)


# ---------- funzioni pure ----------

@pytest.mark.parametrize("ref, osm_id", [("way/945724439", "w945724439"), ("w12", "w12"), ("node/5", "n5"), ("relation/7", "r7")])
def test_site_id(ref, osm_id):
    assert pp.site_id(ref) == osm_id


def test_site_id_rejects_anything_else():
    with pytest.raises(ValueError):
        pp.site_id("way/12; rm -rf")


@pytest.mark.parametrize("text, n", [
    ("una potenza IT di 24 MW", 24.0), ("un PUE medio di 1,25", 1.25), ("48.5 MW", 48.5),
    ("48MW+ of IT load", 48.0), ("1.200 kW", 1200.0),
])
def test_numbers_in(text, n):
    assert n in pp.numbers_in(text)


def test_html_to_text_drops_markup_and_scripts():
    page = "<html><script>var x='24 MW'</script><style>p{}</style><p>Potenza IT &egrave; di <b>24&nbsp;MW</b>.</p></html>"
    assert pp.html_to_text(page) == "Potenza IT è di 24\xa0MW ."


# ---------- i quattro casi ----------

def test_clear_figure_becomes_a_proposal_with_provenance():
    res = propose("potenza_doc_chiaro.txt", "potenza_risposta_chiaro.json")
    first, second = res["rows"]
    assert (first["status"], first["it_mw"], first["value_type"], first["perimeter"]) == ("proposta", 24, "installata", "campus")
    assert first["reference_date"] == "2025-12-31" and first["pue"] == 1.25
    assert first["source_url"] == "https://example.org/doc" and first["read_at"] == "2026-12-16"
    assert first["quote"].startswith("Al 31 dicembre 2025") and first["model"] == "claude-opus-5-5"
    assert first["prompt_version"] == pp.PROMPT_VERSION
    # il secondo numero è potenza IT a regime, con una data solo come anno: proposta, ma la data non si inventa
    assert (second["status"], second["value_type"], second["reference_date"]) == ("proposta", "a_regime", "")


def test_electrical_power_and_mva_are_ambiguous_and_not_converted():
    rows = propose("potenza_doc_ambiguo.txt", "potenza_risposta_ambiguo.json")["rows"]
    assert [(r["status"], r["reason"], r["it_mw"]) for r in rows] == [
        ("ambigua", "potenza_elettrica", ""), ("ambigua", "potenza_non_indicata", "")]


def test_no_figure_gives_no_rows():
    res = propose("potenza_doc_nessuno.txt", "potenza_risposta_nessuno.json")
    assert res["status"] == "ok" and res["rows"] == []


def test_number_absent_from_the_quote_is_discarded():
    (row,) = propose("potenza_doc_chiaro.txt", "potenza_risposta_numero_assente.json")["rows"]
    assert (row["status"], row["reason"], row["it_mw"]) == ("scartata", "numero_assente_dalla_citazione", "")


def test_invented_quote_discards_the_whole_reply():
    res = propose("potenza_doc_chiaro.txt", "potenza_risposta_citazione_inventata.json")
    assert res["status"] == "discarded" and res["rows"] == [] and "citazione assente" in res["errors"][0]


# ---------- file delle proposte ----------

def test_proposals_are_written_apart_and_discarded_ones_are_not(tmp_path):
    out = tmp_path / "proposed_power.csv"
    rows = propose("potenza_doc_chiaro.txt", "potenza_risposta_chiaro.json")["rows"]
    rows += propose("potenza_doc_chiaro.txt", "potenza_risposta_numero_assente.json")["rows"]
    assert pp.append_csv(out, rows) == 2
    lines = [ln for ln in out.read_text(encoding="utf-8").splitlines() if not ln.startswith("#")]
    written = list(csv.DictReader(lines))
    assert [r["status"] for r in written] == ["proposta", "proposta"]
    assert all(r["source_url"] and r["read_at"] and r["quote"] for r in written)


def test_estimate_reads_only_declared_power(tmp_path, monkeypatch):
    """Una proposta non entra nella stima: la pipeline legge solo declared_power.csv."""
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    assert run_mod.DECLARED_FILE.name == "declared_power.csv"
    rows = propose("potenza_doc_chiaro.txt", "potenza_risposta_chiaro.json")["rows"]
    pp.append_csv(tmp_path / "proposed_power.csv", rows)
    s = run_mod.run("IT", 609, tmp_path / "out", overpass_json=FIXTURES / "overpass_IT_2026-12-13.json")
    assert s["declared_power"]["sites_used"] == 0
    assert "propose_power" not in (ROOT / "pipeline" / "run.py").read_text(encoding="utf-8")


def test_command_without_key_does_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    out = tmp_path / "p.csv"
    assert pp.main(["--site", "way/1", "--source", str(FIXTURES / "potenza_doc_chiaro.txt"), "--out", str(out)]) == 1
    assert not out.exists() and "ANTHROPIC_API_KEY" in capsys.readouterr().out
