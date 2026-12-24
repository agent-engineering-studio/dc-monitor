"""Controlli comuni sui passi assistiti da un modello (issues #19 e #91).

La regola: il modello propone, una persona approva. Il progetto non chiama alcun modello: il modello è quello del
client MCP, che riceve da uno strumento il documento e le istruzioni e rimanda la proposta con un altro. Un modello
può produrre un numero plausibile e sbagliato, quindi qui nulla decide. Ogni proposta:
- deve rispettare uno schema, altrimenti si scarta;
- deve citare alla lettera il documento che possiede il server: una citazione che non vi compare fa scartare
  la proposta;
- porta la sua provenienza (modello dichiarato dal client, versione del prompt, data, fonte, citazione).
Nessun valore proposto entra nella stima di pipeline/estimate.py: diventano dati solo quando una persona li copia.

Solo funzioni pure, senza rete.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime

# Il nome del modello lo scrive il client: nessuno può verificarlo.
DECLARED_BY = "dichiarato dal client MCP, non verificato"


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


# un numero scritto: cifre a gruppi di tre separate da spazio o apostrofo (con un eventuale decimale), oppure
# cifre separate da punti e virgole
NUM_TOKEN = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u2009\u202f'\u2019]\d{3}(?!\d))+(?:[.,]\d+)?|\d+(?:[.,]\d+)*")


def readings(tok: str) -> set[float]:
    """Letture possibili di un numero scritto. Punto o virgola valgono come decimale; come separatore delle migliaia
    solo davanti a gruppi di tre cifre: «48,5» non è 485 e «1,36» non è 136."""
    plain = re.sub(r"[ \u00a0\u2009\u202f'\u2019]", "", tok)
    if plain != tok:                                     # migliaia già separate: ciò che resta è il decimale
        return {float(plain.replace(",", "."))}
    parts, seps = re.split(r"[.,]", tok), re.findall(r"[.,]", tok)
    if not seps:
        return {float(tok)}

    def thousands(groups: list[str]) -> bool:
        return bool(re.fullmatch(r"[1-9]\d{0,2}", groups[0])) and all(len(g) == 3 for g in groups[1:])

    out = {float(".".join(parts))} if len(seps) == 1 else set()
    if len(set(seps)) == 1:
        if thousands(parts):
            out.add(float("".join(parts)))               # 1.200 → 1200
    elif seps[-1] not in seps[:-1] and len(set(seps[:-1])) == 1 and thousands(parts[:-1]):
        out.add(float("".join(parts[:-1]) + "." + parts[-1]))        # 1,200.5 e 1.200,5
    return out


def _whole(quote: str, document: str) -> bool:
    """La citazione compare senza tagliare a metà una parola o un numero: «20 MW» non è in «120 MW» né in «1,20 MW»."""
    pattern = re.escape(quote)
    if quote[0].isalnum():
        before = r"(?<!\w)"
        if quote[0].isdigit():
            before += r"(?<!\d[.,])"
            if re.match(r"\d{3}(?!\d)", quote):          # «200» in «1 200»: è un gruppo delle migliaia
                before += "".join(rf"(?<!(?<![\d.,]){d}[ '])" for d in (r"\d", r"\d\d", r"\d\d\d"))
        pattern = before + pattern
    elif quote[0] in ".,'" and quote[1:2].isdigit():      # «,5 MW» in «48,5 MW»
        pattern = r"(?<!\d)" + pattern
    if quote[-1].isalnum():
        pattern += r"(?!\w)"
        if quote[-1].isdigit():
            pattern += r"(?![.,]\d)"
            if re.search(r"(?<!\d)\d{1,3}$", quote):
                pattern += r"(?![ ']\d{3}(?!\d))"
    elif quote[-1] in ".,'" and quote[-2:-1].isdigit():    # «48,» in «48,5»
        pattern += r"(?!\d)"
    return re.search(pattern, document) is not None


def check_quotes(value, document: str) -> list[str]:
    """Ogni citazione deve comparire alla lettera nel documento (spazi e virgolette tipografiche a parte)."""
    doc = _norm(document)
    return [f"citazione assente dal documento: {q[:60]!r}" for q in quotes(value) if _norm(q) and not _whole(_norm(q), doc)]


def check(data, schema: dict, document: str) -> list[str]:
    """Schema e citazioni su dati già letti: vuoto se la proposta si può esaminare."""
    return validate(data, schema) + check_quotes(data, document)


def provenance(task: str, prompt_version: str, source_url: str, read_at: str, model: str,
               quote_list: list[str], now: datetime | None = None) -> dict:
    return {"task": task, "model": model, "model_declared_by": DECLARED_BY, "prompt_version": prompt_version,
            "date": (now or datetime.now(UTC)).date().isoformat(), "source_url": source_url, "source_read_at": read_at,
            "quotes": quote_list, "status": "proposta da approvare"}
