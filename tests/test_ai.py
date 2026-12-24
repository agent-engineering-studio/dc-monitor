"""Base per i passi assistiti da un modello (issue #19). Nessuna chiamata di rete: client finto e fixture."""
import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline import ai
from pipeline.config import AI

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
DOC = (FIXTURES / "ai_documento.txt").read_text(encoding="utf-8")

# Schema di prova: potenza dichiarata in un documento pubblico, con la citazione che la sostiene.
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["declared_mw", "phase", "quote"],
    "properties": {
        "declared_mw": {"type": ["number", "null"], "minimum": 0, "maximum": 5000},
        "phase": {"type": ["string", "null"], "maxLength": 200},
        "quote": {"type": ["string", "null"], "maxLength": 500},
    },
}


def fixture_reply(name):
    """Risposta in fixture → oggetto con la forma di quella dell'SDK."""
    d = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return SimpleNamespace(
        model=d["model"], stop_reason=d["stop_reason"],
        content=[SimpleNamespace(**b) for b in d["content"]],
        usage=SimpleNamespace(**d["usage"]))


class FakeClient:
    """Client finto: registra la richiesta e restituisce la risposta in fixture."""

    def __init__(self, name):
        self.sent = None
        reply = fixture_reply(name)

        def create(**kw):
            self.sent = kw
            return reply
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


def ask(name, budget=None):
    budget = budget or ai.Budget()
    out = ai.ask("potenza dichiarata", "v1", "Riporta la potenza IT dichiarata.", DOC, SCHEMA,
                 "https://example.org/comunicato", "2026-12-16", budget, call_fn=lambda req: ai.call(req, FakeClient(name)))
    return out, budget


# ---------- chiave ----------

def test_available_only_with_explicit_key():
    assert not ai.available({})
    assert not ai.available({"ANTHROPIC_API_KEY": "  "})
    assert ai.available({"ANTHROPIC_API_KEY": "chiave-di-prova"})


# ---------- richiesta ----------

def test_build_request_is_pure_and_carries_schema():
    req = ai.build_request("potenza dichiarata", "v1", "Istruzioni.", DOC, SCHEMA)
    assert req["model"] == AI["model"] and req["max_tokens"] == AI["max_tokens"]
    assert req["output_config"] == {"effort": AI["effort"], "format": {"type": "json_schema", "schema": SCHEMA}}
    blocks = req["messages"][0]["content"]
    assert "prompt v1" in blocks[0]["text"] and blocks[-1]["text"].startswith("<documento>")   # documento in fondo
    assert "null" in req["system"]                                                             # niente valori inventati
    assert req == ai.build_request("potenza dichiarata", "v1", "Istruzioni.", DOC, SCHEMA)      # deterministica


def test_call_sends_fallback_and_reads_text():
    client = FakeClient("ai_risposta_valida.json")
    reply = ai.call(ai.build_request("t", "v1", "i", DOC, SCHEMA), client)
    assert client.sent["fallbacks"] == "default" and client.sent["betas"] == [AI["fallback_beta"]]
    assert reply.stop_reason == "end_turn" and json.loads(reply.text)["declared_mw"] == 12
    assert (reply.input_tokens, reply.output_tokens) == (412, 58)


# ---------- validazione ----------

@pytest.mark.parametrize("value, expected", [
    ({"declared_mw": 12, "phase": None, "quote": "x"}, []),
    ({"declared_mw": "12", "phase": None, "quote": "x"}, ["$.declared_mw: tipo str, atteso number|null"]),
    ({"declared_mw": True, "phase": None, "quote": "x"}, ["$.declared_mw: tipo bool, atteso number|null"]),
    ({"declared_mw": -1, "phase": None, "quote": "x"}, ["$.declared_mw: sotto il minimo"]),
    ({"declared_mw": 1, "quote": "x"}, ["$.phase: manca"]),
    ({"declared_mw": 1, "phase": None, "quote": "x", "extra": 1}, ["$.extra: campo non previsto"]),
    ([], ["$: tipo list, atteso object"]),
])
def test_validate(value, expected):
    assert ai.validate(value, SCHEMA) == expected


def test_quotes_must_appear_in_the_document():
    assert ai.check_quotes({"quote": "La prima fase   prevede una potenza IT di 12 MW"}, DOC) == []   # spazi a parte
    assert ai.check_quotes({"a": [{"quote": "fino a 30 MW"}]}, DOC) == []
    assert ai.check_quotes({"quote": "potenza complessiva di 45 MW"}, DOC) != []


# ---------- passo assistito ----------

def test_valid_reply_becomes_a_proposal_with_provenance():
    out, budget = ask("ai_risposta_valida.json")
    assert out["status"] == "ok" and out["data"]["declared_mw"] == 12
    p = out["provenance"]
    assert p["model"] == "claude-opus-5-5" and p["prompt_version"] == "v1" and p["source_url"] == "https://example.org/comunicato"
    assert p["quotes"] == ["La prima fase prevede una potenza IT di 12 MW"] and p["status"] == "proposta da approvare"
    assert (budget.requests, budget.input_tokens, budget.output_tokens, budget.discarded) == (1, 412, 58, 0)


@pytest.mark.parametrize("name, error", [
    ("ai_risposta_fuori_schema.json", "campo non previsto"),            # risposta fuori schema: scartata
    ("ai_risposta_citazione_inventata.json", "citazione assente"),       # numero con citazione inventata: scartato
    ("ai_risposta_rifiuto.json", "risposta interrotta: refusal"),
])
def test_bad_replies_are_discarded(name, error):
    out, budget = ask(name)
    assert out["status"] == "discarded" and "data" not in out
    assert any(error in e for e in out["errors"]) and budget.discarded == 1


def test_budget_caps_requests_and_errors_never_reach_the_pipeline():
    budget = ai.Budget(max_requests=1)
    assert ask("ai_risposta_valida.json", budget)[0]["status"] == "ok"
    assert ask("ai_risposta_valida.json", budget)[0] == {"status": "skipped", "reason": "tetto di richieste raggiunto"}
    assert budget.requests == 1 and budget.skipped == 1

    def boom(req):
        raise ConnectionError("rete assente")
    out = ai.ask("t", "v1", "i", DOC, SCHEMA, "u", "d", ai.Budget(), call_fn=boom)
    assert out == {"status": "discarded", "errors": ["richiesta fallita: ConnectionError"]}


# ---------- pipeline ----------

def test_sites_identical_with_and_without_key(tmp_path, monkeypatch):
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    dump = FIXTURES / "overpass_IT_2026-12-13.json"
    out = {}
    for label, key in (("senza", None), ("con", "chiave-di-prova")):
        if key:
            monkeypatch.setenv("ANTHROPIC_API_KEY", key)
        else:
            monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        d = tmp_path / label
        s = run_mod.run("IT", 609, d, overpass_json=dump, known_file=None)   # nessuna chiamata al modello
        sites = json.loads((d / "sites_IT.geojson").read_text(encoding="utf-8"))
        assert sites.pop("generated_at") == s["generated_at"]        # l'ora dell'esecuzione è l'unica differenza ammessa
        out[label] = (sites, s["ai"])
    assert out["senza"][0] == out["con"][0]
    assert out["senza"][1]["enabled"] is False and out["senza"][1]["model"] is None
    assert out["con"][1]["enabled"] is True and out["con"][1]["requests"] == 0     # nessun passo assistito ancora


# ---------- sicurezza ----------

def _tracked_files() -> list[Path]:
    """File tracciati da git; senza git (per esempio nell'immagine dei test) tutti i file, tranne quelli ignorati
    per definizione: .env contiene le chiavi vere ed è giusto che le contenga."""
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout  # noqa: S607
        return [ROOT / n for n in out.decode().split("\0") if n and (ROOT / n).is_file()]
    except (OSError, subprocess.CalledProcessError):
        skip = {".git", ".venv", "data", "__pycache__", ".pytest_cache", ".ruff_cache", "vendor"}
        return [f for f in ROOT.rglob("*") if f.is_file() and f.name != ".env"
                and not skip & set(f.relative_to(ROOT).parts)]


def test_no_api_key_in_tracked_files():
    pattern = re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}")
    files = [f for f in _tracked_files() if f.stat().st_size < 2_000_000]
    hits = [str(f.relative_to(ROOT)) for f in files if pattern.search(f.read_text(encoding="utf-8", errors="ignore"))]
    assert files and hits == []


def test_page_never_talks_to_the_model():
    """Le chiamate partono solo dalla pipeline: la pagina e la CSP non conoscono il fornitore."""
    web = ROOT / "web"
    for f in [*web.glob("*.js"), *web.glob("*.html")]:
        assert "anthropic" not in f.read_text(encoding="utf-8").lower(), f.name
    assert "anthropic" not in (ROOT / "api" / "main.py").read_text(encoding="utf-8").lower()
