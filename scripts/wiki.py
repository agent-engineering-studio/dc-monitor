"""Pagine della wiki (issue #110): numeri letti dai dati pubblicati, schemi e collegamento fra le due lingue.

Nelle pagine di docs/ un numero che viene dall'istantanea o dalle ipotesi non si scrive a mano, ma con un segnaposto:

    {{s:total_mtco2_y.central|2}}          pages/data/summary_IT.json, con due decimali
    {{c:DECLARED.range|%}}                 pipeline/config.py, in percentuale
    {{sito:w945724439.it_mw.central|0}}    proprietà di un sito in pages/data/sites_IT.geojson
    {{s:osm_timestamp|data}}               data per esteso; «mese» per AAAA-MM
    {{svg:flusso}}                         docs/schemi/flusso.svg, con i testi nella lingua della pagina

Un segnaposto sconosciuto ferma la costruzione: meglio nessun sito nuovo che una pagina con un buco.
"""
from __future__ import annotations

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
_HOLE = re.compile(r"\{\{\s*(\w+):([^}|]+?)\s*(?:\|\s*([^}\s]+)\s*)?\}\}")
_SVG_TEXT = re.compile(r' data-en="([^"]*)">([^<]*)<')


class WikiError(ValueError):
    """Segnaposto che non si può riempire."""


def lookup(tree: object, path: str) -> object:
    """Valore a un percorso con i punti; un passo che non esiste è un errore, un valore assente (None) anche."""
    for step in path.split("."):
        if is_dataclass(tree) and not isinstance(tree, type):
            tree = asdict(tree)
        if not isinstance(tree, dict) or step not in tree:
            raise WikiError(f"percorso inesistente: {path}")
        tree = tree[step]
    if tree is None or isinstance(tree, (dict, list, tuple)):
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


def filler(data: Path, docs: Path, lang: str) -> Callable[[str], str]:
    """Funzione che riempie i segnaposto di una pagina nella lingua indicata."""
    summary = json.loads((data / f"summary_{COUNTRY}.json").read_text(encoding="utf-8"))
    features = json.loads((data / f"sites_{COUNTRY}.geojson").read_text(encoding="utf-8"))["features"]
    trees = {"s": summary, "sito": {f["properties"]["id"]: f["properties"] for f in features}, "c": vars(config)}

    def fill(m: re.Match) -> str:
        kind, path, fmt = m.groups()
        if kind == "svg":
            file = docs / "schemi" / f"{path}.svg"
            if not re.fullmatch(r"[a-z-]+", path) or not file.is_file():
                raise WikiError(f"schema inesistente: {path}")
            return svg(file.read_text(encoding="utf-8"), lang)
        if kind not in trees:
            raise WikiError(f"segnaposto sconosciuto: {m[0]}")
        return show(lookup(trees[kind], path), fmt, lang)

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
