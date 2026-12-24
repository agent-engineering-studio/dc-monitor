"""Controlli sui passi assistiti (issues #19 e #91): schema, citazioni, provenienza. Nessun modello, nessuna rete."""
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pipeline import ai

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
GOOD = {"declared_mw": 12, "phase": "prima fase", "quote": "La prima fase prevede una potenza IT di 12 MW"}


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


@pytest.mark.parametrize("quote, document, found", [
    ("20 MW", "una potenza di 120 MW", False),            # il numero tagliato sarebbe un altro numero
    ("20 MW", "una potenza di 1,20 MW", False),
    ("di 1", "una potenza di 1,5 MW", False),
    ("24 MW", "una potenza di 24 MWh", False),
    ("tenza di 24", "una potenza di 24 MW", False),
    ("24 MW", "potenza: 24 MW.", True),
    ("«Gamma Group»", "operatore «Gamma Group», altro", True),
])
def test_a_quote_cannot_cut_a_word_or_a_number(quote, document, found):
    assert (ai.check_quotes({"quote": quote}, document) == []) is found


def test_check_joins_schema_and_quotes():
    assert ai.check(GOOD, SCHEMA, DOC) == []
    errs = ai.check({**GOOD, "quote": "citazione inventata", "extra": 1}, SCHEMA, DOC)
    assert any("campo non previsto" in e for e in errs) and any("citazione assente" in e for e in errs)


def test_provenance_says_the_model_is_only_declared():
    p = ai.provenance("t", "v1", "https://example.org", "2026-12-16", "modello", ["q"], datetime(2026, 12, 24, tzinfo=UTC))
    assert p["model"] == "modello" and "non verificato" in p["model_declared_by"]
    assert p["date"] == "2026-12-24" and p["status"] == "proposta da approvare" and p["quotes"] == ["q"]


# ---------- nessun modello chiamato dal progetto ----------

def test_no_model_provider_in_code_or_configuration():
    files = [p for d in ("pipeline", "api", "scripts", "web", "db", "data_reference", "proxy") for p in (ROOT / d).rglob("*")
             if p.is_file() and "vendor" not in p.parts and "__pycache__" not in p.parts]
    files += [ROOT / n for n in ("compose.yaml", ".env.example", "requirements.txt", "requirements-dev.txt", "Dockerfile",
                                 "Makefile") if (ROOT / n).is_file()]
    hits = [str(p.relative_to(ROOT)) for p in files
            if re.search(r"anthropic", p.read_text(encoding="utf-8", errors="ignore"), re.I)]
    assert len(files) > 30 and hits == []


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
