"""Report per paese (issue #23): numeri dal calcolo, controlli sul commento, bozza fino all'approvazione."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from pipeline import ai, report

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    """Esecuzione completa sui dati Overpass reali, senza rete e senza chiave."""
    from pipeline import carbon
    from pipeline import run as run_mod
    mp = pytest.MonkeyPatch()
    mp.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    mp.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    mp.delenv("ANTHROPIC_API_KEY", raising=False)
    d = tmp_path_factory.mktemp("dati")
    run_mod.run("IT", 609, d, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json",
                generic_json=FIXTURES / "overpass_generici_IT_2026-12-16.json")
    mp.undo()
    return d


def load(d):
    return (json.loads((d / "summary_IT.json").read_text(encoding="utf-8")),
            json.loads((d / "analysis_IT.json").read_text(encoding="utf-8")))


def fake(paragraphs):
    reply = SimpleNamespace(model="claude-opus-5-5", stop_reason="end_turn", usage=SimpleNamespace(input_tokens=3000, output_tokens=400),
                            content=[SimpleNamespace(type="text", text=json.dumps(paragraphs, ensure_ascii=False))])
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply)))
    return lambda req: ai.call(req, client)


GOOD = {
    "sintesi": "La stima centrale è 1,37 Mt CO₂ l'anno, con una forbice da 0,73 a 2,19 Mt CO₂.",
    "ripartizione": "La Lombardia pesa per il 70% del totale stimato, e i primi 10 siti per il 62%.",
    "sensibilita": "Con la calibrazione il fattore di carico sposta il totale da 0,91 a 1,82 Mt CO₂.",
    "limiti": "Solo 1 dei 2 siti noti risulta mappato: l'elenco di riferimento è parziale.",
}


# ---------- i tre controlli ----------

def test_invented_number_is_rejected():
    allowed = report.allowed_numbers(["Le emissioni sono 1,37 Mt CO₂ (forbice 0,73–2,19 Mt)."])
    assert report.check_numbers("Sono 1,37 Mt, forbice 0,73–2,19.", allowed) == []
    assert report.check_numbers("Sono 1,52 Mt.", allowed) == ["numero non presente nei dati: 1,52"]


@pytest.mark.parametrize("text", [
    "Il satellite conferma le emissioni del sito.",
    "Le immagini Sentinel misurano il consumo dei data center.",
    "Copernicus confirms the estimate.",
    "Le emissioni misurate sono 1,37 Mt CO₂ (forbice 0,73–2,19).",
    "These are measured emissions.",
])
def test_satellite_confirmation_or_measurement_is_rejected(text):
    assert report.check_claims(text)


@pytest.mark.parametrize("text", [
    "Il satellite può smentire una stima, ma il valore resta stimato.",
    "Le emissioni sono stimate dai dati di OpenStreetMap.",
])
def test_neutral_sentences_pass(text):
    assert report.check_claims(text) == []


def test_emission_value_needs_its_range():
    assert report.check_ranges("Il totale è 1,37 Mt CO₂.")
    assert report.check_ranges("Il totale è 1,37 Mt CO₂, forbice 0,73–2,19 Mt.") == []
    assert report.check_ranges("Il totale va da 0,91 a 1,82 Mt CO₂.") == []
    assert report.check_ranges("La Lombardia pesa per il 70% del totale.") == []


# ---------- commento: accettato, scartato, assente ----------

def test_good_comments_are_used_and_marked(data):
    s, an = load(data)
    rep = report.build(s, an, "it", ai.Budget(), call_fn=fake(GOOD))
    com = {x["id"]: x["comment"] for x in rep["sections"] if x["comment"]}
    assert all(c["by"]["model"] == "claude-opus-5-5" and c["by"]["date"] for c in com.values())
    assert com["sintesi"]["text"] == GOOD["sintesi"]
    md = report.to_markdown(rep)
    assert md.count("scritto da un modello (claude-opus-5-5") == 4


def test_failing_paragraphs_fall_back_to_fixed_text(data):
    s, an = load(data)
    bad = {**GOOD, "sintesi": "Il satellite conferma 1,37 Mt CO₂ (forbice 0,73–2,19).",
           "ripartizione": "La Lombardia pesa per il 75% del totale.", "sensibilita": "Il totale arriva a 1,82 Mt CO₂."}
    rep = report.build(s, an, "it", ai.Budget(), call_fn=fake(bad))
    com = {x["id"]: x["comment"] for x in rep["sections"] if x["comment"]}
    for k in ("sintesi", "ripartizione", "sensibilita"):
        assert com[k]["text"] == report.FALLBACK["it"][k] and com[k]["by"] is None and com[k]["discarded"]
    assert com["limiti"]["by"] is not None


def test_same_numbers_with_and_without_key(data, monkeypatch):
    s, an = load(data)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    plain = report.build(s, an, "it", ai.Budget())
    assisted = report.build(s, an, "it", ai.Budget(), call_fn=fake(GOOD))
    assert [x["fixed"] for x in plain["sections"]] == [x["fixed"] for x in assisted["sections"]]
    assert all(x["comment"] is None or x["comment"]["by"] is None for x in plain["sections"])
    # i numeri dei testi fissi vengono dal riepilogo
    sintesi = plain["sections"][0]["fixed"][0]
    assert "1,37 Mt CO₂ (forbice 0,73–2,19 Mt)" in sintesi and "71 data center" in sintesi
    assert "1.37 Mt CO₂ (range 0.73–2.19 Mt)" in report.build(s, an, "en", ai.Budget())["sections"][0]["fixed"][0]


def test_every_source_has_licence_and_read_date(data):
    s, an = load(data)
    fonti = next(x for x in report.build(s, an, "it", ai.Budget())["sections"] if x["id"] == "fonti")["fixed"]
    assert len(fonti) == len(s["sources"]) and all("Licenza: " in f and "Letta il 20" in f for f in fonti)


# ---------- bozza e approvazione ----------

def test_draft_until_a_person_approves_this_content(data, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    report.write("IT", data)
    rep = json.loads((data / "report_IT.json").read_text(encoding="utf-8"))
    assert rep["status"] == "bozza" and not report.is_public(rep)
    assert "BOZZA" in (data / "report_IT.md").read_text(encoding="utf-8")
    ok = report.approve(rep, "Revisore di prova")
    assert report.is_public(ok)
    changed = {**ok, "content_hash": "altro"}                 # contenuto rigenerato: l'approvazione non vale più
    assert not report.is_public(changed)
    with pytest.raises(ValueError):
        report.approve(rep, "  ")

    monkeypatch.setattr(api_main, "DATA", data)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/it/report?lang=en")
        assert r.status_code == 200 and r.json()["public"] is False and r.headers["x-robots-tag"].startswith("noindex")
        assert c.get("/api/countries/it/report?lang=de").status_code == 422
        assert c.get("/report.html").status_code == 200
    assert report.main(["--country", "IT", "--data", str(data), "--approve", "Revisore di prova"]) == 0
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/IT/report")
        assert r.json()["public"] is True and "x-robots-tag" not in r.headers
