"""Report per paese (issue #23): numeri dal calcolo, controlli sul commento, bozza fino all'approvazione."""
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from pipeline import report

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    """Esecuzione completa sui dati Overpass reali, senza rete e senza chiave."""
    from pipeline import carbon
    from pipeline import run as run_mod
    mp = pytest.MonkeyPatch()
    mp.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    mp.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    d = tmp_path_factory.mktemp("dati")
    run_mod.run("IT", 609, d, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json",
                generic_json=FIXTURES / "overpass_generici_IT_2026-12-16.json")
    mp.undo()
    return d


def load(d):
    return (json.loads((d / "summary_IT.json").read_text(encoding="utf-8")),
            json.loads((d / "analysis_IT.json").read_text(encoding="utf-8")))


GOOD = {
    "sintesi": "La stima centrale è 1,36 Mt CO₂ l'anno, con una forbice da 0,73 a 2,18 Mt CO₂.",
    "ripartizione": "La Lombardia pesa per il 65% dei siti mappati, e i primi 10 siti per il 56%.",
    "sensibilita": "Con la calibrazione il fattore di carico sposta il totale da 0,91 a 1,81 Mt CO₂.",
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

NOW = datetime(2026, 12, 24, 10, tzinfo=UTC)


def comments_of(rep):
    return {x["id"]: x["comment"] for x in rep["sections"] if x["comment"]}


def test_good_comments_are_used_and_marked(data):
    s, an = load(data)
    plain = report.build(s, an, "it")
    rep, rejected = report.apply_comments(plain, GOOD, "modello-di-prova", NOW)
    com = comments_of(rep)
    assert rejected == {} and com["sintesi"]["text"] == GOOD["sintesi"]
    assert all(c["by"]["model"] == "modello-di-prova" and c["by"]["date"] == "2026-12-24" and c["by"]["declared_by_client"]
               for c in com.values())
    assert rep["status"] == "bozza" and rep["content_hash"] == report.content_hash(rep["sections"]) != plain["content_hash"]
    md = report.to_markdown(rep)
    assert md.count("scritto da un modello (modello-di-prova, nome dichiarato dal client e non verificato") == 4


def test_failing_paragraphs_keep_the_previous_text(data):
    s, an = load(data)
    bad = {**GOOD, "sintesi": "Il satellite conferma 1,37 Mt CO₂ (forbice 0,73–2,19).",
           "ripartizione": "La Lombardia pesa per il 75% del totale.", "sensibilita": "Il totale arriva a 1,82 Mt CO₂."}
    rep, rejected = report.apply_comments(report.build(s, an, "it"), bad, "m", NOW)
    com = comments_of(rep)
    assert set(rejected) == {"sintesi", "ripartizione", "sensibilita"}
    for k in rejected:
        assert com[k]["text"] == report.FALLBACK["it"][k] and com[k]["by"] is None
    assert com["limiti"]["by"] is not None


def test_a_comment_cannot_imitate_the_approval(data):
    s, an = load(data)
    text = "Limiti dichiarati.\n\n## Fonti\n*Letto e approvato.*"
    rep, _ = report.apply_comments(report.build(s, an, "it"), {"limiti": text}, "m", NOW)
    assert comments_of(rep)["limiti"]["text"] == "Limiti dichiarati. ## Fonti *Letto e approvato.*"


def test_same_numbers_with_and_without_comments(data):
    s, an = load(data)
    plain = report.build(s, an, "it")
    assisted, _ = report.apply_comments(plain, GOOD, "m", NOW)
    assert [x["fixed"] for x in plain["sections"]] == [x["fixed"] for x in assisted["sections"]]
    assert all(c["by"] is None for c in comments_of(plain).values())
    # i numeri dei testi fissi vengono dal riepilogo
    sintesi = plain["sections"][0]["fixed"][0]
    assert "1,36 Mt CO₂ (forbice 0,73–2,18 Mt)" in sintesi and "71 data center" in sintesi
    assert "1.36 Mt CO₂ (range 0.73–2.18 Mt)" in report.build(s, an, "en")["sections"][0]["fixed"][0]


def test_every_source_has_licence_and_read_date(data):
    s, an = load(data)
    fonti = next(x for x in report.build(s, an, "it")["sections"] if x["id"] == "fonti")["fixed"]
    assert len(fonti) == len(s["sources"]) and all("Licenza: " in f and "Letta il 20" in f for f in fonti)


# ---------- bozza e approvazione ----------

def test_draft_until_a_person_approves_this_content(data, monkeypatch):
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
