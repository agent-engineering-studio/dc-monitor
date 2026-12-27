"""Potenze IT dichiarate dagli operatori (issue #5).

Un dato dichiarato sostituisce la stima geometrica solo se documenta la potenza IT installata per lo
stesso sito, per lo stesso perimetro e alla data di riferimento dello scenario. Un obiettivo di
progetto, una potenza elettrica, una potenza autorizzata o a regime, il dato di una fase usato per
l'intero campus, un dato posteriore alla data dello scenario o una fonte che non permette di stabilire
perimetro e data NON sostituiscono la stima: restano visibili con il motivo dell'esclusione.

Un dato che non è potenza installata può limitare la stima dall'alto solo se la fonte lo dà come massimo e una
persona ha verificato che vale per il sito e per la sua configurazione (issue #103). Un minimo annunciato («48 MW+»),
un obiettivo o un dato di cui non si sa se sia un minimo o un massimo non limitano nulla. Con la stessa verifica limita
la stima anche una potenza elettrica totale: quella IT ne è una parte e non può superarla (issue #195).

Lo stesso vale per il consumo annuo (issue #126): è idoneo solo se copre l'anno dello scenario o il precedente, ha il
perimetro del sito e una persona ha verificato che lo descrive.

Funzioni pure. I file sono data_reference/declared_power.csv e declared_energy.csv, compilati a mano da fonti pubbliche.
"""
from __future__ import annotations

import csv
import io
import math
import re
from datetime import date

from .config import CALIBRATION

BASE_COLUMNS = ("osm_id", "it_mw", "power_kind", "value_type", "perimeter", "pue", "reference_date",
           "published_date", "source_url", "source_title", "quote", "read_at", "note")
# Semantica del valore, in coda: una riga che non le ha (vecchia, o copiata da una proposta) vale «non noto».
COLUMNS = (*BASE_COLUMNS, "bound_kind", "scope_check", "scope_note", "scope_note_en", "scope_source_url")
SCHEMA = 2                              # versione dei campi di `declared` nei file pubblicati; 1 = senza bound_kind
BOUND_KINDS = ("inferiore", "superiore", "puntuale", "non_noto")
POWER_KINDS = ("it", "elettrica", "non_indicata")        # «non_indicata»: la fonte non dice quale
VALUE_TYPES = ("installata", "a_regime", "autorizzata", "obiettivo", "non_indicato")
PERIMETERS = ("edificio", "fase", "campus")
# Perimetro del dato che corrisponde a ciascun tipo di sito OSM. Un punto non ha perimetro disegnato:
# vale un dato per l'intero sito, edificio o campus, non quello di una fase.
SITE_PERIMETER = {"building": ("edificio",), "campus": ("campus",), "point": ("edificio", "campus")}
# Per un massimo basta un perimetro che contenga il sito: il massimo del centro intero vale per ogni suo edificio.
CAP_PERIMETER = {**SITE_PERIMETER, "building": ("edificio", "campus")}
ENERGY_COLUMNS = ("osm_id", "year", "energy_mwh", "pue", "perimeter", "source_url", "source_title", "quote", "read_at",
                  "scope_check", "scope_note", "scope_note_en")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(r"^https://[^\s\"<>]+$")


def _num(v: str) -> float | None:
    try:
        n = float(v.replace(",", ".")) if v and v.strip() else None
    except ValueError:
        return None
    return n if n is not None and math.isfinite(n) else None      # «NaN» e «inf» si leggono come numeri


def _rows(text: str, columns: tuple[str, ...]) -> list[dict]:
    """Righe del CSV come testo. Le righe che iniziano con # sono commenti."""
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    return [{k: (r.get(k) or "").strip() for k in columns} for r in csv.DictReader(io.StringIO("\n".join(lines)))]


def parse(text: str) -> list[dict]:
    """Potenze dichiarate, con i numeri convertiti."""
    rows = []
    for row in _rows(text, COLUMNS):
        row["it_mw"], row["pue"] = _num(row["it_mw"]), _num(row["pue"])
        if row["bound_kind"] not in BOUND_KINDS:
            row["bound_kind"] = "non_noto"
        rows.append(row)
    return rows


def _not_it(row: dict) -> str:
    """Una fonte che non dice quale potenza sia non diventa «potenza elettrica»."""
    return "potenza_non_indicata" if row["power_kind"] == "non_indicata" else "non_potenza_it"


def eligibility(row: dict, site_kind: str | None, scenario_date: str, max_age_days: int) -> str:
    """Motivo per cui il dato non sostituisce la stima, oppure stringa vuota se è idoneo."""
    if site_kind is None:
        return "sito_non_trovato"
    if not row["it_mw"] or row["it_mw"] <= 0:
        return "valore_non_valido"
    if not URL_RE.match(row["source_url"]):
        return "fonte_non_valida"
    if row["power_kind"] != "it":
        return _not_it(row)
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


def cap_reason(row: dict, site_kind: str | None, value_types: tuple[str, ...],
               electric_types: tuple[str, ...] = CALIBRATION["electric_cap_value_types"]) -> str:
    """Motivo per cui il dato non limita la stima dall'alto, oppure stringa vuota se è un massimo applicabile."""
    if site_kind is None:
        return "sito_non_trovato"
    if not row["it_mw"] or row["it_mw"] <= 0:
        return "valore_non_valido"
    if not URL_RE.match(row["source_url"]):
        return "fonte_non_valida"
    electric = row["power_kind"] == "elettrica"
    if row["power_kind"] != "it" and not electric:
        return _not_it(row)
    if row["bound_kind"] == "inferiore":
        return "minimo_annunciato"
    # il totale elettrico contiene la potenza IT: basta che sia un valore puntuale, non serve un «fino a»
    if row["bound_kind"] not in (("superiore", "puntuale") if electric else ("superiore",)):
        return "massimo_non_dichiarato"
    if electric and row["value_type"] == "non_indicato":
        return "tipo_non_indicato"
    if row["value_type"] not in (electric_types if electric else value_types):
        return "tipo_non_ammesso"
    if row["perimeter"] not in CAP_PERIMETER[site_kind]:
        return "perimetro_diverso"
    if row["scope_check"] != "verificato" or not (row["scope_note"] and row["scope_note_en"]) or not URL_RE.match(row["scope_source_url"]):
        return "applicabilita_non_verificata"
    return ""


def attach(site_kinds: dict[str, str], rows: list[dict], scenario_date: str, max_age_days: int) -> tuple[dict, list[dict]]:
    """Per ogni sito il dato da mostrare, con l'uso che se ne fa e il motivo; e le righe che non trovano un sito.

    Restituisce (per_sito, non_abbinate). Vale la prima riga idonea come potenza installata; se non c'è, il primo
    massimo applicabile; se non c'è, la prima riga. Le altre fonti restano in `others`. Se due massimi applicabili
    dicono valori diversi nessuno limita la stima: decide una persona, non si sceglie il minore.
    """
    found: dict[str, list[dict]] = {}
    unmatched = []
    for row in rows:
        kind = site_kinds.get(row["osm_id"])
        reason = eligibility(row, kind, scenario_date, max_age_days)
        no_cap = cap_reason(row, kind, CALIBRATION["cap_value_types"]) if reason else ""
        info = {"it_mw": row["it_mw"], "power_kind": row["power_kind"], "value_type": row["value_type"],
                "perimeter": row["perimeter"], "pue": row["pue"], "reference_date": row["reference_date"] or None,
                "published_date": row["published_date"] or None, "source_url": row["source_url"],
                "source_title": row["source_title"], "quote": row["quote"], "read_at": row["read_at"] or None,
                "status": "excluded" if reason else "used", "reason": reason or None,
                "bound_kind": row["bound_kind"], "scope_check": row["scope_check"] or None,
                "scope_note": row["scope_note"] or None, "scope_note_en": row["scope_note_en"] or None,
                "scope_source_url": row["scope_source_url"] or None,
                # massimo documentato: limita la stima; altrimenti il motivo, distinto da quello qui sopra
                "cap": bool(reason) and not no_cap, "cap_reason": no_cap or None}
        if reason == "sito_non_trovato":
            unmatched.append({"osm_id": row["osm_id"], **info})
        else:
            found.setdefault(row["osm_id"], []).append(info)
    per_site = {}
    for osm_id, infos in found.items():
        if len({i["it_mw"] for i in infos if i["cap"]}) > 1:
            for i in infos:
                if i["cap"]:
                    i["cap"], i["cap_reason"] = False, "massimi_in_conflitto"
        best = min(infos, key=lambda i: (i["status"] != "used", not i["cap"]))       # a parità resta la prima
        per_site[osm_id] = {**best, "others": [i for i in infos if i is not best]}
    return per_site, unmatched


def parse_energy(text: str) -> list[dict]:
    """Consumi annui dichiarati, con i numeri convertiti."""
    rows = _rows(text, ENERGY_COLUMNS)
    for row in rows:
        row["energy_mwh"], row["pue"] = _num(row["energy_mwh"]), _num(row["pue"])
        row["year"] = int(row["year"]) if re.fullmatch(r"\d{4}", row["year"]) else None
    return rows


def energy_eligibility(row: dict, site_kind: str | None, scenario_date: str) -> str:
    """Motivo per cui il consumo non descrive il sito nell'anno dello scenario, oppure stringa vuota se è idoneo."""
    if site_kind is None:
        return "sito_non_trovato"
    if not row["energy_mwh"] or row["energy_mwh"] <= 0:
        return "valore_non_valido"
    if not (URL_RE.match(row["source_url"]) and row["quote"] and DATE_RE.match(row["read_at"])):
        return "fonte_non_valida"
    if row["perimeter"] not in PERIMETERS:
        return "perimetro_non_indicato"
    if row["perimeter"] not in SITE_PERIMETER[site_kind]:
        return "perimetro_diverso"
    if row["year"] is None:
        return "data_non_indicata"
    scen = int(scenario_date[:4])
    if row["year"] > scen:
        return "anno_successivo"
    if row["year"] < scen - 1:
        return "anno_troppo_vecchio"
    if row["pue"] is not None and not 1.0 <= row["pue"] <= 3.0:
        return "pue_non_valido"
    return "" if row["scope_check"] == "verificato" else "applicabilita_non_verificata"


def attach_energy(site_kinds: dict[str, str], rows: list[dict], scenario_date: str) -> tuple[dict, list[dict]]:
    """Per ogni sito il consumo da mostrare (il primo idoneo, altrimenti il primo) con il motivo; e le righe senza sito."""
    per_site, unmatched = {}, []
    for row in rows:
        reason = energy_eligibility(row, site_kinds.get(row["osm_id"]), scenario_date)
        info = {**{k: row[k] for k in ENERGY_COLUMNS if k != "osm_id"}, "status": "excluded" if reason else "used",
                "reason": reason or None}
        if reason == "sito_non_trovato":
            unmatched.append({"osm_id": row["osm_id"], **info})
        elif row["osm_id"] not in per_site or (not reason and per_site[row["osm_id"]]["reason"]):
            per_site[row["osm_id"]] = info
    return per_site, unmatched


# motivo scritto accanto al dato di un sito che alla data dello scenario non era ancora in funzione (issue #140)
IDLE = "sito_non_in_funzione"


def refute(per_site: dict, out: set[str] | frozenset[str], reason: str = "sito_smentito") -> dict:
    """Un sito fuori dal calcolo resta a zero: la sua potenza dichiarata non è usata e non limita nulla. Lo è se smentito
    dal satellite o, con `reason=IDLE`, se non ancora in funzione."""
    off = {"status": "excluded", "reason": reason, "cap": False, "cap_reason": None}
    return {i: {**d, **off} if i in out else d for i, d in per_site.items()}


def refute_energy(per_site: dict, out: set[str] | frozenset[str], reason: str = "sito_smentito") -> dict:
    """Come `refute`, per i consumi."""
    return {i: {**d, "status": "excluded", "reason": reason} if i in out else d for i, d in per_site.items()}
