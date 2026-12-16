"""Base comune per l'uso di un modello linguistico nella pipeline (issue #19).

La regola: il modello propone, una persona approva. Un modello può produrre un numero plausibile e
sbagliato, quindi qui nulla decide. Ogni risposta:
- deve rispettare uno schema, altrimenti si scarta;
- deve citare alla lettera il documento letto: una citazione che non compare nel testo fa scartare
  la risposta;
- porta la sua provenienza (modello, versione del prompt, data, fonte, citazione).
Nessun valore prodotto qui entra nella stima di pipeline/estimate.py: i passi assistiti scrivono
proposte, che una persona controlla prima che diventino dati.

Al fornitore si inviano solo dati pubblici: tag OpenStreetMap e documenti pubblici. Senza
ANTHROPIC_API_KEY nell'ambiente i passi assistiti si saltano e la pipeline produce gli stessi file.

Una sola funzione usa la rete: `call`. Costruzione della richiesta, validazione e provenienza sono
funzioni pure, provate senza rete.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .config import AI

SYSTEM = (
    "Leggi solo il documento fornito e rispondi nel formato JSON richiesto. "
    "Ogni valore che riporti deve essere accompagnato da una citazione copiata alla lettera dal documento. "
    "Se il documento non contiene l'informazione, usa null: non stimare, non dedurre da conoscenze esterne "
    "e non completare con valori plausibili."
)


# ---------- disponibilità e tetto ----------

def available(env: dict | None = None) -> bool:
    """I passi assistiti partono solo con una chiave esplicita nell'ambiente."""
    return bool((env if env is not None else os.environ).get("ANTHROPIC_API_KEY", "").strip())


@dataclass
class Budget:
    """Tetto di richieste per esecuzione e conteggio di richieste e token, scritti nel riepilogo."""

    max_requests: int = AI["max_requests"]
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    discarded: int = 0
    skipped: int = 0
    notes: list[str] = field(default_factory=list)

    def exhausted(self) -> bool:
        return self.requests >= self.max_requests

    def to_dict(self, enabled: bool) -> dict:
        return {"enabled": enabled, "provider": AI["provider"], "model": AI["model"] if enabled else None,
                "max_requests": self.max_requests, "requests": self.requests, "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "discarded": self.discarded, "skipped": self.skipped,
                "notes": self.notes}


# ---------- costruzione della richiesta ----------

def build_request(task: str, prompt_version: str, instructions: str, document: str, schema: dict) -> dict:
    """Parametri della richiesta. Il documento va in fondo, le istruzioni fisse prima: prefisso stabile."""
    return {
        "model": AI["model"],
        "max_tokens": AI["max_tokens"],
        "system": SYSTEM,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": f"Compito: {task} (prompt {prompt_version}).\n{instructions}"},
            {"type": "text", "text": f"<documento>\n{document}\n</documento>"},
        ]}],
        "output_config": {"effort": AI["effort"], "format": {"type": "json_schema", "schema": schema}},
    }


# ---------- validazione ----------

_TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def validate(value, schema: dict, path: str = "$") -> list[str]:
    """Validazione contro il sottoinsieme di JSON Schema che usiamo. Restituisce gli errori, vuoto se va bene."""
    types = schema.get("type")
    types = [types] if isinstance(types, str) else (types or [])
    if types and not any(_is(value, t) for t in types):
        return [f"{path}: tipo {type(value).__name__}, atteso {'|'.join(types)}"]
    errs: list[str] = []
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: valore non previsto")
    if isinstance(value, str) and "maxLength" in schema and len(value) > schema["maxLength"]:
        errs.append(f"{path}: testo troppo lungo")
    if _is(value, "number"):
        if "minimum" in schema and value < schema["minimum"]:
            errs.append(f"{path}: sotto il minimo")
        if "maximum" in schema and value > schema["maximum"]:
            errs.append(f"{path}: sopra il massimo")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        errs += [f"{path}.{k}: manca" for k in schema.get("required", []) if k not in value]
        if schema.get("additionalProperties") is False:
            errs += [f"{path}.{k}: campo non previsto" for k in value if k not in props]
        for k, v in value.items():
            if k in props:
                errs += validate(v, props[k], f"{path}.{k}")
    if isinstance(value, list) and "items" in schema:
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errs.append(f"{path}: troppi elementi")
        for i, v in enumerate(value):
            errs += validate(v, schema["items"], f"{path}[{i}]")
    return errs


def _is(value, t: str) -> bool:
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, _TYPES[t])


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", text).strip().lower()


def quotes(value) -> list[str]:
    """Tutte le citazioni di una risposta: i campi che si chiamano "quote" o finiscono in "_quote"."""
    if isinstance(value, dict):
        is_q = lambda k: k == "quote" or k.endswith("_quote")  # noqa: E731
        out = [v for k, v in value.items() if is_q(k) and isinstance(v, str)]
        return out + [q for k, v in value.items() if not is_q(k) for q in quotes(v)]
    if isinstance(value, list):
        return [q for v in value for q in quotes(v)]
    return []


def check_quotes(value, document: str) -> list[str]:
    """Ogni citazione deve comparire alla lettera nel documento (spazi e virgolette tipografiche a parte)."""
    doc = _norm(document)
    return [f"citazione assente dal documento: {q[:60]!r}" for q in quotes(value) if q.strip() and _norm(q) not in doc]


def parse(text: str, schema: dict, document: str) -> tuple[dict | None, list[str]]:
    """Testo della risposta → dati, oppure None con gli errori. Una risposta fuori schema si scarta."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as e:
        return None, [f"JSON non valido: {e}"]
    errs = validate(data, schema) + check_quotes(data, document)
    return (None, errs) if errs else (data, [])


def provenance(task: str, prompt_version: str, source_url: str, read_at: str, served_model: str | None,
               quote_list: list[str], now: datetime | None = None) -> dict:
    return {"task": task, "provider": AI["provider"], "model": served_model, "prompt_version": prompt_version,
            "date": (now or datetime.now(UTC)).date().isoformat(), "source_url": source_url, "source_read_at": read_at,
            "quotes": quote_list, "status": "proposta da approvare"}


# ---------- rete ----------

@dataclass
class Reply:
    text: str | None
    model: str | None
    input_tokens: int
    output_tokens: int
    stop_reason: str


def call(request: dict, client=None) -> Reply:
    """L'unica chiamata di rete: invia la richiesta e restituisce testo e consumo.

    Con fallbacks="default" un rifiuto del modello principale viene ripreso dal servizio su un modello
    di riserva nella stessa chiamata; il modello che ha risposto davvero finisce nella provenienza.
    """
    if client is None:
        import anthropic  # importato qui: senza chiave la pipeline non ne ha bisogno
        client = anthropic.Anthropic()
    r = client.beta.messages.create(**request, betas=[AI["fallback_beta"]], fallbacks="default")
    text = next((b.text for b in r.content if b.type == "text"), None)
    usage = r.usage
    ok = r.stop_reason == "end_turn"
    return Reply(text if ok else None, r.model, usage.input_tokens or 0, usage.output_tokens or 0, r.stop_reason)


def ask(task: str, prompt_version: str, instructions: str, document: str, schema: dict, source_url: str,
        read_at: str, budget: Budget, call_fn=call) -> dict:
    """Un passo assistito: richiesta, risposta, validazione, provenienza. Mai un'eccezione verso la pipeline."""
    if budget.exhausted():
        budget.skipped += 1
        return {"status": "skipped", "reason": "tetto di richieste raggiunto"}
    req = build_request(task, prompt_version, instructions, document, schema)
    budget.requests += 1
    try:
        reply = call_fn(req)
    except Exception as e:  # rete, chiave, limiti: il passo si salta, la stima no
        budget.discarded += 1
        return {"status": "discarded", "errors": [f"richiesta fallita: {type(e).__name__}"]}
    budget.input_tokens += reply.input_tokens
    budget.output_tokens += reply.output_tokens
    if reply.text is None:
        budget.discarded += 1
        return {"status": "discarded", "errors": [f"risposta interrotta: {reply.stop_reason}"]}
    data, errs = parse(reply.text, schema, document)
    if errs:
        budget.discarded += 1
        return {"status": "discarded", "errors": errs}
    return {"status": "ok", "data": data,
            "provenance": provenance(task, prompt_version, source_url, read_at, reply.model, quotes(data))}
