"""Pagine della wiki (issue #110): numeri letti dai dati pubblicati, schemi e collegamento fra le due lingue.

Nelle pagine di docs/ un numero che viene dall'istantanea o dalle ipotesi non si scrive a mano, ma con un segnaposto:

    {{s:total_mtco2_y.central|2}}          pages/data/summary_IT.json, con due decimali
    {{a:by_region.0.label}}                pages/data/analysis_IT.json; un numero sceglie la voce di un elenco
    {{c:DECLARED.range|%}}                 pipeline/config.py, in percentuale
    {{es:noviglio.it_mw.central|0}}        docs/esempio.json, estratto fisso e datato per gli esempi su un sito
    {{s:national_it_mw_reference|cmd}}     numero per un comando: punto decimale, niente separatore delle migliaia
    {{s:osm_timestamp|data}}               data per esteso; «mese» per AAAA-MM
    {{registro:regioni}}                   elenco delle regioni nel registro open data, da pages/data/opendata/IT/
    {{svg:flusso}}                         docs/schemi/flusso.svg, con i testi nella lingua della pagina

Un segnaposto malformato, un'ipotesi o un esempio che non esistono fermano la costruzione. Un dato che manca
dall'istantanea invece no: una verifica non eseguita è un caso normale, e non deve fermare anche la mappa. Al suo posto
si scrive ABSENT. Gli errori di battitura nei percorsi li ferma il test, che riempie le pagine con `strict` su
un'istantanea fissa (tests/fixtures/wiki/).
"""
from __future__ import annotations

import csv
import json
import re
from collections.abc import Callable
from dataclasses import asdict, is_dataclass
from pathlib import Path

from pipeline import config

COUNTRY = "IT"
MONTHS = {
    "it": ("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre").split(),
    "en": ("January February March April May June July August September October November December").split(),
}
ABSENT = {"it": "(dato non disponibile)", "en": "(not available)"}
_HOLE = re.compile(r"\{\{\s*(\w+):([^}|]+?)\s*(?:\|\s*([^}\s]+)\s*)?\}\}")
_SVG_TEXT = re.compile(r' data-en="([^"]*)">([^<]*)<')


class WikiError(ValueError):
    """Segnaposto che non si può riempire."""


class Absent(WikiError):
    """Valore che nei dati non c'è."""


def lookup(tree: object, path: str) -> object:
    """Valore a un percorso con i punti; un passo che non esiste è un errore, un valore assente (None) anche."""
    for step in path.split("."):
        if is_dataclass(tree) and not isinstance(tree, type):
            tree = asdict(tree)
        if isinstance(tree, (list, tuple)) and step.isdigit() and int(step) < len(tree):
            tree = tree[int(step)]
        elif isinstance(tree, dict) and step in tree:
            tree = tree[step]
        else:
            raise Absent(f"percorso inesistente: {path}")
    if tree is None:
        raise Absent(f"valore assente: {path}")
    if isinstance(tree, (dict, list, tuple)):
        raise WikiError(f"non è un valore semplice: {path}")
    return tree


def show(value: object, fmt: str | None, lang: str) -> str:
    """Un valore come testo della lingua: decimali («2»), percentuale («%»), «data» o «mese»."""
    if fmt in ("data", "mese"):
        m = re.match(r"(\d{4})-(\d{2})(?:-(\d{2}))?", str(value))
        if not m or (fmt == "data" and not m[3]):
            raise WikiError(f"non è una data: {value}")
        text = f"{MONTHS[lang][int(m[2]) - 1]} {m[1]}"
        return f"{int(m[3])} {text}" if fmt == "data" else text
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        if fmt:
            raise WikiError(f"formato «{fmt}» su un testo: {value}")
        return str(value)
    if fmt == "cmd":
        return f"{value}".removesuffix(".0")
    if fmt == "%":
        text = f"{value * 100:,.0f}%"
    elif fmt is None:
        text = f"{value:,}".removesuffix(".0")
    elif fmt.isdigit():
        text = f"{value:,.{fmt}f}"
    else:
        raise WikiError(f"formato sconosciuto: {fmt}")
    return text if lang == "en" else text.translate(str.maketrans(",.", ".,"))


def svg(source: str, lang: str) -> str:
    """Schema da inserire nella pagina: testi inglesi da data-en, nessuna riga vuota, che chiuderebbe il blocco HTML."""
    text = _SVG_TEXT.sub(lambda m: f">{m[1] if lang == 'en' else m[2]}<", source)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


REGISTER = "https://agentengineering.it/dc-monitor/mappa/opendata"
REPO = "https://github.com/agent-engineering-studio/dc-monitor/tree/main/pages/data/opendata"
_REGISTER_TEXT = {"it": ("sito", "siti", "file da completare", "istruzioni e tutti i file"),
                  "en": ("site", "sites", "file to complete", "instructions and all the files")}


def register_list(data: Path, lang: str) -> str:
    """Una riga per regione del registro open data (issue #113), con il nome scritto nelle sue istruzioni."""
    one, many, template, folder = _REGISTER_TEXT[lang]
    rows = []
    for path in (data / "opendata" / COUNTRY).glob("*/README.md"):
        code, name = path.parent.name, path.read_text(encoding="utf-8").split("\n", 1)[0].removeprefix("# Data center: ")
        with (path.parent / "template.csv").open(encoding="utf-8", newline="") as f:
            n = sum(1 for _ in csv.DictReader(f))
        url = f"{REGISTER}/{COUNTRY}/{code}"
        rows.append((name, f"- **{name}**, {n} {one if n == 1 else many}: [{template}]({url}/template.csv), "
                           f"[sites.csv]({url}/sites.csv), [{folder}]({REPO}/{COUNTRY}/{code})"))
    return "\n".join(text for _, text in sorted(rows)) or ABSENT[lang]


def filler(data: Path, docs: Path, lang: str, strict: bool = False) -> Callable[[str], str]:
    """Funzione che riempie i segnaposto di una pagina nella lingua indicata."""
    summary = json.loads((data / f"summary_{COUNTRY}.json").read_text(encoding="utf-8"))
    file = data / f"analysis_{COUNTRY}.json"
    analysis = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    example = json.loads((docs / "esempio.json").read_text(encoding="utf-8"))
    trees = {"s": summary, "a": analysis, "es": example, "c": vars(config)}

    def fill(m: re.Match) -> str:
        kind, path, fmt = m.groups()
        if kind == "svg":
            file = docs / "schemi" / f"{path}.svg"
            if not re.fullmatch(r"[a-z-]+", path) or not file.is_file():
                raise WikiError(f"schema inesistente: {path}")
            return svg(file.read_text(encoding="utf-8"), lang)
        if kind == "registro":
            if path != "regioni":
                raise WikiError(f"elenco inesistente: {path}")
            return register_list(data, lang)
        if kind not in trees:
            raise WikiError(f"segnaposto sconosciuto: {m[0]}")
        try:
            value = lookup(trees[kind], path)
        except Absent:
            if strict or kind not in ("s", "a"):
                raise
            print(f"Avviso: nell'istantanea manca {path}")
            return ABSENT[lang]
        return show(value, fmt, lang)

    def page(text: str) -> str:
        text = _HOLE.sub(fill, text)
        if "{{" in text:
            raise WikiError(f"segnaposto malformato: {text[text.index('{{'):][:60]}")
        return text
    return page


def language_link(text: str, page: str) -> str:
    """Sotto il titolo, il collegamento alla stessa pagina nell'altra lingua. Chi lo ha già scritto lo tiene."""
    title, sep, rest = text.partition("\n")
    if not title.startswith("# ") or "**English**" in rest[:200] or "**Italiano**" in rest[:200]:
        return text
    up = "../" * page.count("/")
    if page.startswith("en/"):
        line = f"[Italiano]({up}{page.removeprefix('en/')}) · **English**"
    else:
        line = f"**Italiano** · [English]({up}en/{page})"
    return f"{title}{sep}\n{line}\n{rest}"
