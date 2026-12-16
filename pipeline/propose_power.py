"""Proposte di potenza dichiarata lette da un documento con l'aiuto di un modello (issue #20).

    python -m pipeline.propose_power --site way/945724439 --source https://example.org/comunicato
    python -m pipeline.propose_power --site way/945724439 --source documento.txt --source-url https://...

Il modello legge UN documento indicato da una persona: la ricerca delle fonti resta manuale. Ogni
proposta va in data_reference/proposed_power.csv con la sua provenienza. Il passaggio a
declared_power.csv lo fa una persona, in una pull request, dopo aver aperto la fonte: la pipeline di
stima legge solo declared_power.csv.

Una proposta si scarta se la citazione non compare alla lettera nel documento o se il numero non
compare nella citazione. Se il documento non dice che è potenza IT (MW elettrici, MVA, potenza totale
del campus o non indicata) la proposta è «ambigua»: si scrive senza valore in MW e non si converte.
"""
from __future__ import annotations

import argparse
import csv
import html
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import ai
from .declared import COLUMNS, DATE_RE

ROOT = Path(__file__).resolve().parent.parent
PROPOSED_FILE = ROOT / "data_reference" / "proposed_power.csv"
PROPOSED_COLUMNS = (*COLUMNS, "status", "reason", "model", "prompt_version", "proposed_at")
PROMPT_VERSION = "potenza-v1"
TASK = "potenza dichiarata di un data center"
INSTRUCTIONS = (
    "Elenca in `figures` ogni potenza che il documento attribuisce al data center indicato, al massimo 10. "
    "Per ciascuna: il numero come scritto (`value`) e la sua unità (`unit`); se è potenza IT (carico IT, potenza "
    "IT, IT load), potenza elettrica o di connessione alla rete, potenza totale del campus, oppure non indicata; "
    "se è installata, a regime, autorizzata o un obiettivo di progetto; il perimetro (un edificio, una fase o "
    "l'intero campus); la data a cui il dato si riferisce, se il documento la dice (AAAA-MM-GG oppure AAAA); "
    "il PUE solo se dichiarato, con la sua frase. `quote` è la frase del documento, copiata alla lettera, che "
    "contiene il numero. Se il documento non dice di che potenza si tratta usa \"non_indicata\": non dedurlo. "
    "Se il documento non contiene potenze, `figures` è una lista vuota."
)
ENUM = lambda *v: {"type": "string", "enum": list(v)}  # noqa: E731
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["figures"],
    "properties": {"figures": {"type": "array", "maxItems": 10, "items": {
        "type": "object", "additionalProperties": False,
        "required": ["value", "unit", "power_kind", "value_type", "perimeter", "reference_date", "pue", "pue_quote", "quote"],
        "properties": {
            "value": {"type": "number", "minimum": 0},
            "unit": ENUM("MW", "kW", "MVA", "MWe", "altro"),
            "power_kind": ENUM("it", "elettrica", "totale_campus", "non_indicata"),
            "value_type": ENUM("installata", "a_regime", "autorizzata", "obiettivo", "non_indicato"),
            "perimeter": ENUM("edificio", "fase", "campus", "non_indicato"),
            "reference_date": {"type": ["string", "null"], "maxLength": 10},
            "pue": {"type": ["number", "null"]},
            "pue_quote": {"type": ["string", "null"], "maxLength": 600},
            "quote": {"type": "string", "maxLength": 600},
        },
    }}},
}
OSM_REF = re.compile(r"^(?:(node|way|relation)/(\d+)|([nwr])(\d+))$")


# ---------- funzioni pure ----------

def site_id(ref: str) -> str:
    """way/123 o w123 → w123."""
    m = OSM_REF.match(ref.strip())
    if not m:
        raise ValueError(f"sito non valido: {ref!r} (atteso way/123 oppure w123)")
    return (m.group(1)[0] + m.group(2)) if m.group(1) else (m.group(3) + m.group(4))


def html_to_text(page: str) -> str:
    """Testo leggibile da una pagina HTML: niente script, stili e tag; entità sciolte; spazi compattati."""
    page = re.sub(r"(?is)<(script|style|noscript|template)\b.*?</\1>", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|tr)>", "\n", page)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", page))
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines() if ln.strip())


def numbers_in(text: str) -> set[float]:
    """Numeri di una frase, letti sia con la virgola sia con il punto come decimale o come migliaia."""
    out = set()
    for tok in re.findall(r"\d+(?:[.,]\d+)*", text):
        out.add(float(re.sub(r"[.,]", "", tok)))                       # 1.200 → 1200
        parts = re.split(r"[.,]", tok)
        if len(parts) == 2:
            out.add(float(parts[0] + "." + parts[1]))                    # 48,5 → 48.5
    return out


def check_figure(fig: dict) -> tuple[str, str, float | None]:
    """(stato, motivo, MW IT). Stati: proposta, ambigua, scartata. La citazione è già controllata da ai.ask."""
    if not any(abs(n - fig["value"]) < 1e-9 for n in numbers_in(fig["quote"])):
        return "scartata", "numero_assente_dalla_citazione", None
    if fig["pue"] is not None and not (fig["pue_quote"] and any(abs(n - fig["pue"]) < 1e-9 for n in numbers_in(fig["pue_quote"]))):
        return "scartata", "pue_assente_dalla_citazione", None
    if fig["power_kind"] != "it":
        return "ambigua", f"potenza_{fig['power_kind']}", None
    if fig["unit"] == "MW":
        return "proposta", "", fig["value"]
    if fig["unit"] == "kW":
        return "proposta", "", fig["value"] / 1000
    return "ambigua", f"unita_{fig['unit']}", None


def to_rows(osm_id: str, data: dict, prov: dict, source_title: str, now: datetime) -> list[dict]:
    """Proposte in righe del CSV, con la provenienza. Le scartate tornano con il motivo ma non si scrivono."""
    rows = []
    for fig in data["figures"]:
        status, reason, mw = check_figure(fig)
        ref = fig["reference_date"] if fig["reference_date"] and DATE_RE.match(fig["reference_date"]) else ""
        rows.append({
            "osm_id": osm_id, "it_mw": "" if mw is None else round(mw, 3),
            "power_kind": fig["power_kind"], "value_type": fig["value_type"], "perimeter": fig["perimeter"],
            "pue": "" if fig["pue"] is None or status == "scartata" else fig["pue"],
            "reference_date": ref, "published_date": "", "source_url": prov["source_url"], "source_title": source_title,
            "quote": fig["quote"], "read_at": prov["source_read_at"],
            "note": f"letto nel documento: {fig['value']} {fig['unit']}, data «{fig['reference_date'] or ''}»",
            "status": status, "reason": reason, "model": prov["model"], "prompt_version": prov["prompt_version"],
            "proposed_at": now.isoformat(timespec="seconds"),
        })
    return rows


def append_csv(path: Path, rows: list[dict]) -> int:
    keep = [r for r in rows if r["status"] != "scartata"]
    if not keep:
        return 0
    new = not path.is_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PROPOSED_COLUMNS, lineterminator="\n")
        if new:
            f.write("# Proposte di potenza lette da un modello (issue #20). NON usate dalla stima: una persona apre la\n"
                    "# fonte e copia le righe corrette in declared_power.csv, in una pull request.\n")
            w.writeheader()
        w.writerows(keep)
    return len(keep)


# ---------- rete ----------

def fetch_source(url: str) -> str:
    """Scarica il documento indicato: una sola richiesta, pagine HTML o testo. Nient'altro."""
    import requests
    if not url.startswith("https://"):
        raise SystemExit("--source accetta solo indirizzi https o file locali")
    r = requests.get(url, timeout=60, headers={"User-Agent": "dc-monitor (lettura di una fonte pubblica)"})
    r.raise_for_status()
    kind = r.headers.get("content-type", "")
    if "html" in kind:
        return html_to_text(r.text)
    if kind.startswith("text/"):
        return r.text
    raise SystemExit(f"tipo di documento non gestito ({kind}): salvalo come testo e passa il file con --source")


def propose(osm_id: str, document: str, source_url: str, source_title: str, read_at: str,
            budget: ai.Budget, call_fn=ai.call, now: datetime | None = None) -> dict:
    out = ai.ask(TASK, PROMPT_VERSION, f"Data center: OpenStreetMap {osm_id}.\n{INSTRUCTIONS}", document, SCHEMA,
                 source_url, read_at, budget, call_fn=call_fn)
    if out["status"] != "ok":
        return {**out, "rows": []}
    return {**out, "rows": to_rows(osm_id, out["data"], out["provenance"], source_title, now or datetime.now(UTC))}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Propone righe di potenza dichiarata leggendo un documento con un modello.")
    ap.add_argument("--site", required=True, help="sito OSM, es. way/945724439")
    ap.add_argument("--source", required=True, help="URL https del documento oppure file di testo locale")
    ap.add_argument("--source-url", help="URL pubblico della fonte, se --source è un file")
    ap.add_argument("--title", default="", help="titolo della fonte")
    ap.add_argument("--out", type=Path, default=PROPOSED_FILE)
    args = ap.parse_args(argv)
    if not ai.available():
        print("ANTHROPIC_API_KEY non impostata: nessuna proposta. La stima non cambia.")
        return 1
    osm_id = site_id(args.site)
    path = Path(args.source)
    if path.is_file():
        document, url = path.read_text(encoding="utf-8"), args.source_url or ""
        if not url.startswith("https://"):
            raise SystemExit("con un file locale serve --source-url https://... della fonte pubblica")
    else:
        document, url = fetch_source(args.source), args.source
    today = datetime.now(UTC).date().isoformat()
    res = propose(osm_id, document, url, args.title, today, ai.Budget())
    if res["status"] != "ok":
        print(f"Nessuna proposta: {res['status']} ({'; '.join(res.get('errors') or [res.get('reason', '')])})")
        return 1
    for r in res["rows"]:
        print(f"{r['status']:9} {r['it_mw'] or '-':>8} MW  {r['power_kind']}/{r['value_type']}/{r['perimeter']}  {r['reason']}")
    n = append_csv(args.out, res["rows"])
    print(f"{n} righe scritte in {args.out}. Apri la fonte e copia a mano in declared_power.csv quelle corrette.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
