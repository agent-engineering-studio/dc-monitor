"""Gestore e data di apertura di un sito da fonti pubbliche citate (issue #126).

Il dato di OpenStreetMap non si tocca: quello citato sta in un campo a parte, con fonte e frase alla lettera, e il
gestore citato si scrive solo dove OSM non ne ha uno. Non entra nella stima. Funzioni pure; il file è
data_reference/site_facts.csv, compilato a mano.
"""
from __future__ import annotations

import csv
import io
import re

from .declared import DATE_RE, URL_RE

COLUMNS = ("osm_id", "field", "value", "source_url", "source_title", "quote", "read_at")
FIELDS = ("operator", "opening")
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def parse(text: str) -> list[dict]:
    """Righe del CSV. Le righe che iniziano con # sono commenti."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    return [{k: (r.get(k) or "").strip() for k in COLUMNS} for r in csv.DictReader(io.StringIO("\n".join(lines)))]


def _check(r: dict) -> None:
    ok = (r["field"] in FIELDS and r["value"] and r["quote"] and URL_RE.match(r["source_url"]) and DATE_RE.match(r["read_at"])
          and (r["field"] != "opening" or MONTH_RE.match(r["value"])))
    if not ok:
        raise ValueError(f"site_facts.csv, {r['osm_id']}: campo, valore, fonte, citazione o data di lettura non validi")


def attach(features: list[dict], rows: list[dict]) -> list[dict]:
    """Scrive operator_cited e opening_cited nei siti; restituisce le righe che non trovano un sito."""
    sites = {f["properties"]["id"]: f["properties"] for f in features}
    seen, left = set(), []
    for r in rows:
        _check(r)
        key = (r["osm_id"], r["field"])
        if key in seen:
            raise ValueError(f"site_facts.csv, {r['osm_id']}: {r['field']} compare due volte")
        seen.add(key)
        p = sites.get(r["osm_id"])
        if p is None:
            left.append(r)
        elif r["field"] == "opening" or not p.get("operator"):
            p[r["field"] + "_cited"] = {k: r[k] for k in ("value", "source_url", "source_title", "quote", "read_at")}
    return left
