"""Potenze IT dichiarate dagli operatori (issue #5).

Un dato dichiarato sostituisce la stima geometrica solo se documenta la potenza IT installata per lo
stesso sito, per lo stesso perimetro e alla data di riferimento dello scenario. Un obiettivo di
progetto, una potenza elettrica, una potenza autorizzata o a regime, il dato di una fase usato per
l'intero campus, un dato posteriore alla data dello scenario o una fonte che non permette di stabilire
perimetro e data NON sostituiscono la stima: restano visibili con il motivo dell'esclusione.

Funzioni pure. Il file è data_reference/declared_power.csv, compilato a mano da fonti pubbliche.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date

from .config import CALIBRATION

COLUMNS = ("osm_id", "it_mw", "power_kind", "value_type", "perimeter", "pue", "reference_date",
           "published_date", "source_url", "source_title", "quote", "read_at", "note")
POWER_KINDS = ("it", "elettrica")
VALUE_TYPES = ("installata", "a_regime", "autorizzata", "obiettivo")
PERIMETERS = ("edificio", "fase", "campus")
# Perimetro del dato che corrisponde a ciascun tipo di sito OSM. Un punto non ha perimetro disegnato:
# vale un dato per l'intero sito, edificio o campus, non quello di una fase.
SITE_PERIMETER = {"building": ("edificio",), "campus": ("campus",), "point": ("edificio", "campus")}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(r"^https://[^\s\"<>]+$")


def _num(v: str) -> float | None:
    try:
        return float(v.replace(",", ".")) if v and v.strip() else None
    except ValueError:
        return None


def parse(text: str) -> list[dict]:
    """Righe del CSV, con i numeri convertiti. Le righe che iniziano con # sono commenti."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    rows = []
    for r in csv.DictReader(io.StringIO("\n".join(lines))):
        row = {k: (r.get(k) or "").strip() for k in COLUMNS}
        row["it_mw"], row["pue"] = _num(row["it_mw"]), _num(row["pue"])
        rows.append(row)
    return rows


def eligibility(row: dict, site_kind: str | None, scenario_date: str, max_age_days: int) -> str:
    """Motivo per cui il dato non sostituisce la stima, oppure stringa vuota se è idoneo."""
    if site_kind is None:
        return "sito_non_trovato"
    if not row["it_mw"] or row["it_mw"] <= 0:
        return "valore_non_valido"
    if not URL_RE.match(row["source_url"]):
        return "fonte_non_valida"
    if row["power_kind"] != "it":
        return "non_potenza_it"
    if row["value_type"] != "installata":
        return {"obiettivo": "obiettivo_di_progetto", "autorizzata": "potenza_autorizzata",
                "a_regime": "potenza_a_regime"}.get(row["value_type"], "tipo_non_indicato")
    if row["perimeter"] not in PERIMETERS:
        return "perimetro_non_indicato"
    if row["perimeter"] not in SITE_PERIMETER[site_kind]:
        return "perimetro_diverso"
    if not DATE_RE.match(row["reference_date"]):
        return "data_non_indicata"
    ref, scen = date.fromisoformat(row["reference_date"]), date.fromisoformat(scenario_date)
    if ref > scen:
        return "data_successiva"
    if (scen - ref).days > max_age_days:
        return "data_troppo_vecchia"
    if row["pue"] is not None and not 1.0 <= row["pue"] <= 3.0:
        return "pue_non_valido"
    return ""


def cap_eligible(row: dict, site_kind: str | None, value_types: tuple[str, ...]) -> bool:
    """Un dato non idoneo come potenza installata può valere come tetto: potenza IT massima prevista per lo
    stesso perimetro del sito OSM, con fonte valida. La data non conta: un massimo previsto resta un massimo."""
    return (site_kind is not None and bool(row["it_mw"]) and row["it_mw"] > 0 and bool(URL_RE.match(row["source_url"]))
            and row["power_kind"] == "it" and row["value_type"] in value_types
            and row["perimeter"] in SITE_PERIMETER.get(site_kind, ()))


def attach(site_kinds: dict[str, str], rows: list[dict], scenario_date: str, max_age_days: int) -> tuple[dict, list[dict]]:
    """Per ogni sito il dato usato o il primo escluso, con il motivo; e le righe che non trovano un sito.

    Restituisce (per_sito, non_abbinate). Se un sito ha più righe idonee vale la prima; le altre si escludono.
    """
    per_site: dict[str, dict] = {}
    unmatched = []
    for row in rows:
        reason = eligibility(row, site_kinds.get(row["osm_id"]), scenario_date, max_age_days)
        info = {"it_mw": row["it_mw"], "power_kind": row["power_kind"], "value_type": row["value_type"],
                "perimeter": row["perimeter"], "pue": row["pue"], "reference_date": row["reference_date"] or None,
                "published_date": row["published_date"] or None, "source_url": row["source_url"],
                "source_title": row["source_title"], "quote": row["quote"], "read_at": row["read_at"] or None,
                "status": "excluded" if reason else "used", "reason": reason or None,
                # tetto alla stima (Fase A): solo per i dati esclusi che descrivono un massimo dello stesso perimetro
                "cap": bool(reason) and cap_eligible(row, site_kinds.get(row["osm_id"]), CALIBRATION["cap_value_types"])}
        if reason == "sito_non_trovato":
            unmatched.append({"osm_id": row["osm_id"], **info})
            continue
        prev = per_site.get(row["osm_id"])
        if prev is None or (prev["status"] == "excluded" and info["status"] == "used"):
            per_site[row["osm_id"]] = info
    return per_site, unmatched


def used(per_site: dict) -> dict:
    return {i: d for i, d in per_site.items() if d["status"] == "used"}
