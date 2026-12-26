"""Report per paese (issue #23): numeri dal calcolo, commento assistito e controllato, bozza fino alla lettura.

    python -m pipeline.report --country IT                     # scrive data/report_IT.json, .md e .en.md
    python -m pipeline.report --country IT --approve "Nome Cognome" --read CODICE_IT CODICE_EN
    make report-approve                                       # lo stesso, con le domande una alla volta

La seconda riga segna il report come letto e approvato da una persona, che così diventa pubblicabile. I codici sono
scritti nelle due bozze e legano l'approvazione al testo letto: se il testo è cambiato, l'approvazione non passa.

Struttura fissa: sintesi, numeri principali con forbice, ripartizione, sensibilità alle ipotesi, verifica
satellitare, limiti, fonti. I numeri entrano solo dai testi fissi, costruiti da summary_XX.json e
analysis_XX.json. La bozza esce con i soli testi fissi: questo modulo non chiama alcun modello. Il client MCP
(pipeline/mcp_server.py, issue #91) può poi proporre un paragrafo di commento per alcune sezioni, e ogni
paragrafo passa tre controlli (funzioni pure):
- ogni numero del testo esiste nei dati forniti;
- nessuna espressione attribuisce al satellite una conferma o una misura delle emissioni;
- ogni valore di emissione ha accanto la sua forbice;
e non può contenere markup, indirizzi, caratteri invisibili o parole che imitano l'approvazione.
Un paragrafo che non passa si scarta e resta il testo di prima. I numeri sono gli stessi con e senza commento.
I paragrafi di un modello portano il nome che il client ha dichiarato, non verificato, e la data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

from . import paths
from .ai import NUM_TOKEN, readings
from .config import REPORT

LANGS = ("it", "en")
COMMENTED = ("sintesi", "ripartizione", "sensibilita", "limiti")
PROMPT_VERSION = "report-v1"


# ---------- formati ----------

def num(x: float, digits: int, lang: str) -> str:
    s = f"{x:,.{digits}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".") if lang == "it" else s


def pct(x: float, lang: str) -> str:
    return num(100 * x, 0, lang) + "%"


def rng(r: dict, digits: int, lang: str) -> str:
    return f"{num(r['low'], digits, lang)}–{num(r['high'], digits, lang)}"


# ---------- testi fissi ----------

# Nome del paese nel titolo e nella prima frase; per un paese che manca qui resta il codice.
COUNTRY_NAMES = {
    "it": {"IT": ("Italia", "in Italia"), "FR": ("Francia", "in Francia"), "DE": ("Germania", "in Germania"),
           "ES": ("Spagna", "in Spagna"), "NL": ("Paesi Bassi", "nei Paesi Bassi"), "IE": ("Irlanda", "in Irlanda"),
           "GB": ("Regno Unito", "nel Regno Unito")},
    "en": {"IT": ("Italy", "in Italy"), "FR": ("France", "in France"), "DE": ("Germany", "in Germany"),
           "ES": ("Spain", "in Spain"), "NL": ("Netherlands", "in the Netherlands"), "IE": ("Ireland", "in Ireland"),
           "GB": ("United Kingdom", "in the United Kingdom")},
}

# Gli esiti del satellite con le parole della mappa (`legend.status.*` in web/i18n/, un test le confronta):
# «coerente» da solo farebbe pensare che il satellite confermi le emissioni.
STATUS = {
    "it": {"coerente": "Edificio visto dal satellite", "sottostimato": "NO₂ in aumento dopo l'apertura",
           "smentito": "Edificio non visto: c'è vegetazione", "non verificabile": "Edificio non controllabile"},
    "en": {"coerente": "Building seen by the satellite", "sottostimato": "NO₂ rising after opening",
           "smentito": "Building not seen: vegetation there", "non verificabile": "Building not checkable"},
}


def country_name(code: str, lang: str) -> tuple[str, str]:
    """Nome da solo e nome con la preposizione."""
    return COUNTRY_NAMES[lang].get(code, (code, f"{'nel paese' if lang == 'it' else 'in country'} {code}"))


T = {
    "it": {
        "title": "Data center e emissioni: {country}",
        "draft": "BOZZA: questo report non è ancora stato letto da una persona e non va citato.",
        "code": "Codice del testo, da indicare per approvarlo: {code}.",
        "approved": "Letto e approvato da {who} il {date}.",
        "ai_note": "Paragrafo di commento scritto da un modello ({model}, nome dichiarato dal client e non verificato, {date}) "
                   "e controllato automaticamente; da rileggere.",
        "sections": {"sintesi": "Sintesi", "numeri": "Numeri principali", "ripartizione": "Ripartizione",
                     "sensibilita": "Sensibilità alle ipotesi", "verifica": "Verifica satellitare", "limiti": "Limiti",
                     "fonti": "Fonti"},
    },
    "en": {
        "title": "Data centers and emissions: {country}",
        "draft": "DRAFT: this report has not yet been read by a person and must not be cited.",
        "code": "Code of this text, to be given to approve it: {code}.",
        "approved": "Read and approved by {who} on {date}.",
        "ai_note": "Commentary paragraph written by a model ({model}, name declared by the client and not verified, {date}) "
                   "and checked automatically; to be reread.",
        "sections": {"sintesi": "Summary", "numeri": "Key figures", "ripartizione": "Breakdown",
                     "sensibilita": "Sensitivity to the assumptions", "verifica": "Satellite check", "limiti": "Limits",
                     "fonti": "Sources"},
    },
}


def _national_total(s: dict, an: dict | None, lang: str, mt: str, forb: str, regional: bool) -> str:
    """Prima frase quando il totale viene dalla potenza nazionale: è di tutti i data center del paese, non dei soli siti
    mappati, e dice quanta parte è ripartita fra loro."""
    it, sites = lang == "it", num(s["sites"], 0, lang)
    where = country_name(s["country"], lang)[1]
    text = (f"Le emissioni annue stimate legate all'elettricità consumata dai data center {where} sono {mt} ({forb}). " if it else
            f"The estimated annual emissions linked to the electricity used by data centers {where} are {mt} ({forb}). ")
    idle = len((s.get("service") or {}).get("not_in_service") or [])
    refuted = ((s.get("verification") or {}).get("by_status") or {}).get("smentito", 0)
    # un sito può essere sia smentito sia non in funzione: con entrambi non si sa quanti restano, e non si scrive un numero
    counted = None if idle and refuted else s["sites"] - idle - refuted
    if counted == s["sites"]:
        who = f"i {sites} siti mappati in OpenStreetMap" if it else f"the {sites} sites mapped in OpenStreetMap"
    elif counted is not None:
        n = num(counted, 0, lang)
        who = f"{n} dei {sites} siti mappati in OpenStreetMap" if it else f"{n} of the {sites} sites mapped in OpenStreetMap"
    else:
        who = (f"una parte dei {sites} siti mappati in OpenStreetMap" if it else f"some of the {sites} sites mapped in OpenStreetMap")
    if an:
        rest = round(100 * (1 - mapped_part(an)))
        if rest:
            text += (f"Il {100 - rest}% è ripartito fra {who}; il {rest}% non è attribuito ad alcun sito. " if it else
                     f"{100 - rest}% is divided among {who}; {rest}% is not attributed to any site. ")
        else:
            text += f"Il totale è ripartito fra {who}. " if it else f"The total is divided among {who}. "
    grid = ((", corretta per regione" if it else ", adjusted by region") if regional else "")
    return text + (
        f"È una stima, non una misura: deriva dalla potenza nazionale nota, da ipotesi dichiarate e dall'intensità media della "
        f"rete nazionale{grid}." if it else
        f"It is an estimate, not a measurement: it derives from the known national power, declared assumptions and the average "
        f"intensity of the national grid{grid}.")


def mapped_part(an: dict) -> float:
    """Parte delle emissioni stimate del paese ripartita fra i siti mappati, da 0 a 1."""
    return sum(g["tco2_y"]["central"] for g in an["by_operator"]) / (an["total"]["tco2_y"]["central"] or 1.0)


def fixed_sections(s: dict, an: dict | None, lang: str) -> dict[str, list[str]]:
    """Paragrafi ed elenchi fissi di ogni sezione. Ogni numero del report nasce qui."""
    it = lang == "it"
    t, mw, twh = s["total_mtco2_y"], s["total_it_mw"], s["total_twh_y"]
    mt = f"{num(t['central'], 2, lang)} Mt CO₂"
    forb = f"{'forbice' if it else 'range'} {rng(t, 2, lang)} Mt"
    k = s.get("sites_by_kind", {})
    regional = (s.get("carbon_intensity_regional") or {}).get("performed")   # issue #14
    grid_it = "intensità media della rete nazionale, corretta per regione" if regional else "intensità media della rete nazionale"
    grid_en = "average intensity of the national grid, adjusted by region" if regional else "average intensity of the national grid"
    out: dict[str, list[str]] = {}
    sites = num(s["sites"], 0, lang)
    out["sintesi"] = [_national_total(s, an, lang, mt, forb, regional)] if s.get("national_it_mw_reference") else [
        (f"Le emissioni annue stimate legate all'elettricità consumata dai {sites} data center mappati "
         f"in OpenStreetMap sono {mt} ({forb}). È una stima, non una misura: deriva dalla superficie mappata, da ipotesi "
         f"dichiarate e dall'{grid_it}.")
        if it else
        (f"The estimated annual emissions linked to the electricity used by the {sites} data centers mapped "
         f"in OpenStreetMap are {mt} ({forb}). It is an estimate, not a measurement: it derives from the mapped floor area, "
         f"declared assumptions and the {grid_en}."),
    ]
    numeri = [
        f"- {'Emissioni stimate' if it else 'Estimated emissions'}: {mt} / {'anno' if it else 'year'} ({forb}).",
        f"- {'Potenza IT' if it else 'IT power'}: {num(mw['central'], 0, lang)} MW"
        + (f" ({'valore nazionale di riferimento' if it else 'national reference value'})" if s.get("national_it_mw_reference")
           else f" ({'forbice' if it else 'range'} {rng(mw, 0, lang)} MW)") + ".",
        f"- {'Consumo elettrico stimato' if it else 'Estimated electricity use'}: {num(twh['central'], 2, lang)} TWh "
        f"({'forbice' if it else 'range'} {rng(twh, 2, lang)} TWh).",
        f"- {'Intensità della rete' if it else 'Grid intensity'}: {num(s['carbon_intensity_g_kwh'], 0, lang)} g CO₂/kWh, "
        f"{'media annua nazionale' if it else 'national annual average'} {s['carbon_intensity_year']}.",
        f"- {'Siti' if it else 'Sites'}: {num(k.get('building', 0), 0, lang)} {'edifici' if it else 'buildings'}, "
        f"{num(k.get('campus', 0), 0, lang)} {'campus' if it else 'campuses'}, "
        f"{num(k.get('point', 0), 0, lang)} {'punti' if it else 'points'}.",
    ]
    if s.get("national_it_mw_reference"):
        numeri.append(f"- {'Calibrazione' if it else 'Calibration'}: {'la geometria OSM dà' if it else 'OSM geometry gives'} "
                      f"{num(s['raw_it_mw_from_geometry'], 1, lang)} MW; {'fattore' if it else 'factor'} k = "
                      f"{num(s['calibration_factor_k'], 2, lang)}.")
    if s.get("unattributed_it_mw"):
        numeri.append(f"- {'Potenza non attribuita a siti mappati' if it else 'Power not attributed to mapped sites'}: "
                      f"{num(s['unattributed_it_mw'], 1, lang)} MW, "
                      + ("compresa nel totale nazionale: è la parte tolta ai siti dai limiti applicati e a quelli non ancora in "
                         "funzione, e nessun dato dice dove sia."
                         if it else
                         "included in the national total: it is the part removed from the sites by the applied limits and "
                         "from those not yet in service, and no data say where it is."))
    if off := (s.get("service") or {}).get("not_in_service"):
        label = ("Siti fuori dalla stima perché non ancora in funzione alla sua data" if it
                 else "Sites left out of the estimate because not yet in service at its date")
        numeri.append(f"- {label}: {num(len(off), 0, lang)}.")
    dp = s.get("declared_power") or {}
    numeri.append(f"- {'Potenze dichiarate usate' if it else 'Declared power figures used'}: {num(dp.get('sites_used', 0), 0, lang)}.")
    if (s.get("declared_energy") or {}).get("used"):      # entrano nel totale al posto dell'energia calcolata (issue #126)
        numeri.append(f"- {'Consumi dichiarati usati' if it else 'Declared electricity use figures used'}: "
                      f"{num(s['declared_energy']['used'], 0, lang)}.")
    out["numeri"] = numeri
    rip: list[str] = []
    if an:
        # Una base sola per tutte le quote, la stessa della mappa: le emissioni stimate di tutto il paese, compresa la
        # parte non attribuita ad alcun sito. Sui soli siti mappati la quota di una regione sembrerebbe più alta.
        whole = an["total"]["tco2_y"]["central"] or 1.0
        mapped = mapped_part(an)

        def part(g):
            return pct(g["tco2_y"]["central"] / whole, lang)

        def with_range(g):
            """Quota e valore con la sua forbice: un gestore con nome non compare mai con un numero solo."""
            t = {k: v / 1e6 for k, v in g["tco2_y"].items()}
            one, many = ("sito", "siti") if it else ("site", "sites")
            return (f"{part(g)}, {num(t['central'], 2, lang)} Mt CO₂ ({'forbice' if it else 'range'} {rng(t, 2, lang)} Mt), "
                    f"{num(g['sites'], 0, lang)} {one if g['sites'] == 1 else many}")

        base = "in quota sulle emissioni stimate di tutto il paese" if it else "as a share of the whole country's estimated emissions"
        regions = [g for g in (an.get("by_region") or []) if g["key"] != "non attribuito"][:3]
        if regions:
            rip.append(f"- {'Regioni principali' if it else 'Main regions'}, {base}: "
                       + "; ".join(f"{g['key']} {with_range(g)}" for g in regions) + ".")
        ops = [g for g in an["by_operator"] if g["key"] != "non attribuito"][:3]
        unatt = next((g for g in an["by_operator"] if g["key"] == "non attribuito"), None)
        if ops:
            rip.append(f"- {'Operatori principali' if it else 'Main operators'}, {base}: "
                       + "; ".join(f"{g['label']} {with_range(g)}" for g in ops) + ".")
        of = "delle emissioni stimate di tutto il paese" if it else "of the whole country's estimated emissions"
        if unatt:
            rip.append(f"- {'Siti senza operatore in OSM' if it else 'Sites without an operator in OSM'}: "
                       f"{num(unatt['sites'], 0, lang)}, {part(unatt)} {of}.")
        c = an["concentration"]
        rip.append(f"- {'I primi' if it else 'The top'} {c['top']} {'siti fanno il' if it else 'sites make up'} "
                   f"{pct(c['share'] * mapped, lang)} {of}.")
        if mapped < 0.995:
            rip.append(f"- {'Non attribuito ad alcun sito mappato' if it else 'Not attributed to any mapped site'}: "
                       f"{pct(1 - mapped, lang)} {of}.")
    out["ripartizione"] = rip
    sens: list[str] = []
    if an:
        rows = {r["param"]: r for r in an["sensitivity"]}
        names = {"load_factor": ("Fattore di carico", "Load factor"), "pue": ("PUE", "PUE"),
                 "density_kw_m2": ("Densità di potenza", "Power density")}
        for p in ("load_factor", "pue", "density_kw_m2"):
            for mode, label in (("calibrated", ("con calibrazione", "with calibration")),
                                ("uncalibrated", ("senza calibrazione", "without calibration"))):
                r = rows.get(p, {}).get(mode)
                if not r:
                    continue
                lo, hi = r["low"]["tco2_y"] / 1e6, r["high"]["tco2_y"] / 1e6
                if abs(hi - lo) < 0.01:
                    continue
                sens.append(f"- {names[p][0 if it else 1]}, {label[0 if it else 1]}: "
                            f"{'il totale va da' if it else 'the total ranges from'} {num(lo, 2, lang)} "
                            f"{'a' if it else 'to'} {num(hi, 2, lang)} Mt CO₂.")
    out["sensibilita"] = sens
    v = s.get("verification") or {}
    if v.get("performed"):
        bs = v.get("by_status", {})
        out["verifica"] = [f"- {STATUS[lang].get(st, st)} ({num(n, 0, lang)})." for st, n in bs.items()] + ["", (
            "Vedere un edificio non dice quanto emette: il satellite può smentire una stima o segnalarla come incompleta, "
            "non confermarne il valore." if it else
            "Seeing a building does not say how much it emits: the satellite can refute an estimate or flag it as incomplete, "
            "not confirm its value.")]
    else:
        out["verifica"] = ["La verifica satellitare non è stata eseguita su questi dati." if it
                           else "The satellite check was not run on these data."]
    cov = s.get("coverage")
    lim = [("- La potenza dei singoli siti si ricava dalla superficie mappata in OSM con densità ipotizzate: "
            "la ripartizione fra siti è la parte più incerta." if it else
            "- The power of individual sites is derived from the floor area mapped in OSM with assumed densities: "
            "the split between sites is the most uncertain part."),
           (("- L'intensità della rete è una media annua nazionale, corretta per regione: non distingue ore e acquisti di "
             "energia rinnovabile, né gli scambi fra regioni." if it else
             "- Grid intensity is a national annual average adjusted by region: it does not distinguish hours or renewable "
             "purchases, nor exchanges between regions.") if (s.get("carbon_intensity_regional") or {}).get("performed") else
            ("- L'intensità della rete è una media nazionale annua: non distingue zone, ore e acquisti di energia rinnovabile."
             if it else "- Grid intensity is a national annual average: it does not distinguish zones, hours or renewable purchases."))]
    if cov and cov.get("known"):
        lim.append(f"- {'Siti noti mappati in OSM' if it else 'Known sites mapped in OSM'}: {num(cov['presente'], 0, lang)} "
                   f"{'su' if it else 'of'} {num(cov['known'], 0, lang)}, "
                   f"{'su un elenco di riferimento parziale' if it else 'on a partial reference list'}.")
    out["limiti"] = lim
    out["fonti"] = [f"- {src.get('name_en' if not it and src.get('name_en') else 'name', '')}. "
                    f"{'Licenza' if it else 'Licence'}: {src.get('license_en' if not it and src.get('license_en') else 'license', '')}. "
                    f"{'Letta il' if it else 'Read on'} {src.get('read_at') or ('data non indicata' if it else 'date not given')}."
                    for src in s.get("sources", [])]
    return out


FALLBACK = {
    "it": {"sintesi": "Il numero va letto con la sua forbice: la stima dipende da ipotesi dichiarate che si possono cambiare.",
           "ripartizione": "La ripartizione dipende da come i siti sono mappati in OpenStreetMap: dove mancano operatore o "
                           "geometria, il peso di un sito è più incerto.",
           "sensibilita": "Le ipotesi che spostano di più il totale sono quelle elencate sopra; con la calibrazione le altre "
                          "cambiano solo la ripartizione fra i siti.",
           "limiti": "Questi limiti vanno citati insieme a ogni numero del report."},
    "en": {"sintesi": "The figure must be read with its range: the estimate depends on declared assumptions that can be changed.",
           "ripartizione": "The breakdown depends on how sites are mapped in OpenStreetMap: where operator or geometry are "
                           "missing, a site's weight is more uncertain.",
           "sensibilita": "The assumptions that move the total most are those listed above; with calibration the others only "
                          "change the split between sites.",
           "limiti": "These limits must be cited together with every figure in the report."},
}


# ---------- controlli sul testo generato (funzioni pure) ----------

def allowed_numbers(texts: list[str]) -> set[float]:
    return {x for t in texts for tok in NUM_TOKEN.findall(t) for x in readings(tok)}


def check_numbers(text: str, allowed: set[float]) -> list[str]:
    bad = [tok for tok in NUM_TOKEN.findall(text) if not any(abs(x - a) < 1e-6 for x in readings(tok) for a in allowed)]
    return [f"numero non presente nei dati: {b}" for b in bad]


def check_claims(text: str) -> list[str]:
    """Nessuna frase che faccia confermare o misurare le emissioni al satellite (espressioni in REPORT)."""
    errs = []
    for sentence in re.split(r"(?<=[.!?;])\s+", text):
        low = sentence.lower()
        rest = low
        for p in REPORT["claim_allowed"]:
            rest = re.sub(p, " ", rest)
        if any(re.search(p, low) for p in REPORT["forbidden"]):
            errs.append(f"espressione vietata: {sentence[:80]!r}")
        elif re.search(REPORT["satellite_words"], low) and re.search(REPORT["claim_words"], rest):
            errs.append(f"il satellite conferma o misura: {sentence[:80]!r}")
    return errs


_N = r"\d+(?:[.,'’ ]\d+)*"
_TONNES = (r"(?:(?:milion[ei]|mila|miliard[oi]|million|thousand|billion) (?:di |of )?)?(?:metric )?"
           r"(?:mt|kt|mton|tonnellat[ae]|tonnes?|tons?|t)")
EMISSION = re.compile(rf"{_N} ?{_TONNES}(?: ?(?:di |of )?co[₂2]|(?!\w))", re.I)
_UNIT = rf"(?: ?{_TONNES}(?!\w))?(?: ?(?:di |of )?co[₂2])?"
# una forbice è fatta di due numeri: «0,73–2,18», «da 0,73 a 2,18», «from 0.73 to 2.18», «tra 0,73 e 2,18»
RANGE = re.compile(rf"{_N}{_UNIT} ?[–—-] ?{_N}|\b(?:da|from) {_N}{_UNIT} (?:a|ad|fino a|to|up to) {_N}"
                   rf"|\b(?:tra|fra|between) {_N}{_UNIT} (?:e|ed|and) {_N}", re.I)


def check_ranges(text: str) -> list[str]:
    """Ogni valore di emissione deve avere la forbice, con i suoi due numeri, nella stessa frase."""
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "(data)", text)          # una data non è una forbice
    return [f"valore di emissione senza forbice: {s[:80]!r}" for s in re.split(r"(?<=[.!?;])\s+", text)
            if EMISSION.search(s) and not RANGE.search(s)]


def plain(text: str) -> str:
    """Forma NFKC per i controlli, con il 2 di CO₂ e NO₂ rimesso in pedice perché non si legga come un numero."""
    return re.sub(r"(?i)([cn]o)2(?![.,]?\d)", "\\1₂", unicodedata.normalize("NFKC", text))


def check_form(text: str) -> list[str]:
    """Niente caratteri invisibili o di controllo, markup, indirizzi o parole che imitano l'approvazione."""
    norm = unicodedata.normalize("NFKC", text)
    if any(unicodedata.category(c) in ("Cf", "Cc", "Co", "Cn", "Cs") for c in text + norm):
        return ["caratteri invisibili o di controllo non ammessi"]
    low, errs = norm.lower(), []
    if any(mark in low for mark in REPORT["markup"]):
        errs.append("segni di markup o indirizzi non ammessi")
    if any(re.search(p, low) for p in REPORT["approval"]):
        errs.append("espressione che imita l'approvazione di una persona")
    return errs


def check_paragraph(text: str, allowed: set[float]) -> list[str]:
    """I controlli leggono la forma normalizzata; nel report resta il testo originale."""
    norm = plain(text)
    return check_form(text) + check_numbers(norm, allowed) + check_claims(norm) + check_ranges(norm)


# ---------- commento assistito ----------

SCHEMA = {"type": "object", "additionalProperties": False, "required": list(COMMENTED),
          "properties": {k: {"type": "string", "maxLength": 900} for k in COMMENTED}}


def instructions(lang: str) -> str:
    language = "italiano" if lang == "it" else "inglese"
    return (f"Scrivi in {language} un paragrafo di commento per ciascuna sezione ({', '.join(COMMENTED)}), al massimo "
            "tre frasi, per un lettore non tecnico. Usa solo numeri che compaiono nel documento, scritti come lì. Se citi "
            "un valore di emissione, metti accanto la sua forbice. Le emissioni sono stimate: non scrivere mai che un "
            "satellite o altro strumento le conferma o le misura. Non aggiungere fatti esterni al documento.")


def apply_comments(rep: dict, texts: dict[str, str], model: str, now: datetime) -> tuple[dict, dict[str, str]]:
    """Mette nella bozza i paragrafi che passano i controlli, sui numeri dei testi fissi del report stesso.

    Restituisce il report nuovo, sempre in bozza e con l'impronta ricalcolata, e le sezioni rifiutate con il motivo:
    in quelle resta il testo di prima.
    """
    allowed = allowed_numbers([plain("\n".join(x["fixed"])) for x in rep["sections"]])
    by = {"model": model, "date": now.date().isoformat(), "prompt_version": PROMPT_VERSION, "declared_by_client": True}
    sections, rejected = [], {}
    for section in rep["sections"]:
        if section["comment"] is not None and section["id"] in texts:
            # una riga sola: nel markdown un testo su più righe potrebbe imitare titoli o l'approvazione
            text = " ".join(texts[section["id"]].split())
            errs = check_paragraph(text, allowed) if text else ["paragrafo vuoto"]
            if errs:
                rejected[section["id"]] = "; ".join(errs)
            else:
                section = {**section, "comment": {"text": text, "by": by, "discarded": None}}
        sections.append(section)
    return {**rep, "sections": sections, "content_hash": content_hash(sections), "status": "bozza", "approval": None}, rejected


# ---------- report ----------

def build(summary: dict, analysis: dict | None, lang: str) -> dict:
    fixed = fixed_sections(summary, analysis, lang)
    com = {k: {"text": FALLBACK[lang][k], "by": None, "discarded": None} for k in COMMENTED}
    order = ("sintesi", "numeri", "ripartizione", "sensibilita", "verifica", "limiti", "fonti")
    sections = [{"id": sid, "title": T[lang]["sections"][sid], "fixed": fixed[sid], "comment": com.get(sid)} for sid in order]
    return {"country": summary["country"], "lang": lang,
            "title": T[lang]["title"].format(country=country_name(summary["country"], lang)[0]),
            "data_generated_at": summary["generated_at"], "sections": sections,
            "content_hash": content_hash(sections), "status": "bozza", "approval": None}


def content_hash(sections: list[dict]) -> str:
    """Impronta del testo: l'approvazione di una persona vale solo per il contenuto che ha letto."""
    return hashlib.sha256(json.dumps(sections, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def read_code(sections: list[dict]) -> str:
    """Il codice che una persona trova nella bozza e indica per approvarla: l'inizio dell'impronta del testo."""
    return content_hash(sections)[:12]


def to_markdown(rep: dict) -> str:
    lang = rep["lang"]
    lines = [f"# {rep['title']}", ""]
    if rep["status"] == "approvato":
        lines += [f"*{T[lang]['approved'].format(**rep['approval'])}*", ""]
    else:
        lines += [f"**{T[lang]['draft']}**", "", T[lang]["code"].format(code=read_code(rep["sections"])), ""]
    for s in rep["sections"]:
        lines += [f"## {s['title']}", ""] + [ln for ln in s["fixed"]] + [""]
        c = s["comment"]
        if c:
            lines += [c["text"], ""]
            if c["by"]:
                lines += [f"*{T[lang]['ai_note'].format(**c['by'])}*", ""]
    return "\n".join(lines).rstrip() + "\n"


def approve(rep: dict, who: str, now: datetime | None = None) -> dict:
    """Una persona ha letto il report: vale solo per questo contenuto (l'impronta), non per una nuova versione."""
    if not who.strip():
        raise ValueError("serve il nome di chi ha letto il report")
    return {**rep, "status": "approvato", "approval": {"who": who.strip(), "date": (now or datetime.now(UTC)).date().isoformat(),
                                                       "content_hash": rep["content_hash"]}}


def is_public(rep: dict) -> bool:
    a = rep.get("approval") or {}
    # l'impronta si ricalcola: un testo modificato a mano dopo l'approvazione torna una bozza
    return rep.get("status") == "approvato" and a.get("content_hash") == rep.get("content_hash") == content_hash(rep.get("sections") or [])


def file_name(country: str, lang: str, ext: str = "json") -> str:
    return f"report_{country}{'' if lang == 'it' else '.en'}.{ext}"


def save(rep: dict, data_dir: Path) -> list[Path]:
    """Scrive json e md di un report, ognuno con sostituzione atomica."""
    written = []
    for ext, content in (("json", json.dumps(rep, ensure_ascii=False, indent=2)), ("md", to_markdown(rep))):
        path = data_dir / file_name(rep["country"], rep["lang"], ext)
        paths.replace_text(path, content)
        written.append(path)
    return written


def write(country: str, data_dir: Path) -> list[Path]:
    with paths.exclusive(data_dir):
        return write_unlocked(country, data_dir)


def write_unlocked(country: str, data_dir: Path) -> list[Path]:
    """Come write, per chi tiene già il blocco della cartella (che non è rientrante)."""
    summary = json.loads((data_dir / f"summary_{country}.json").read_text(encoding="utf-8"))
    an_file = data_dir / f"analysis_{country}.json"
    analysis = json.loads(an_file.read_text(encoding="utf-8")) if an_file.is_file() else None
    return [p for lang in LANGS for p in save(build(summary, analysis, lang), data_dir)]


def approve_read(country: str, data_dir: Path, who: str, codes: list[str]) -> None:
    """Approva le due lingue solo se i codici indicati corrispondono al testo che c'è ora. Le controlla entrambe
    prima di scrivere; l'impronta si ricalcola dalle sezioni, quella salvata nel file non basta."""
    refused = SystemExit(
        f"Report {country} non approvato, nessun file modificato: con --approve serve --read CODICE_IT CODICE_EN, e i "
        "due codici devono corrispondere al testo attuale delle bozze. Rileggile (pagina del report o file .md, in "
        "italiano e in inglese) e prendi il codice scritto lì.")
    if len(codes) != len(LANGS):
        raise refused
    with paths.exclusive(data_dir):
        approved = []
        for lang, code in zip(LANGS, codes, strict=True):
            f = data_dir / file_name(country, lang)
            if not f.is_file():
                raise SystemExit(f"Report {country} non approvato, nessun file modificato: manca la bozza {f.name}.")
            rep = json.loads(f.read_text(encoding="utf-8"))
            if code.strip().lower() != read_code(rep["sections"]):
                raise refused
            approved.append(approve({**rep, "content_hash": content_hash(rep["sections"])}, who))
        for rep in approved:
            save(rep, data_dir)


def open_drafts(files: list[Path]) -> None:
    """Mostra le bozze nell'editor di testo sul Mac; altrove dice dove sono."""
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", "-t", *map(str, files)], check=False)  # noqa: S603  percorsi nostri, senza shell
    for f in files:
        print(f"  {f}")


def approve_guided(country: str, data_dir: Path, ask=input, show=open_drafts) -> bool:
    """Le stesse regole di approve_read, con le domande una alla volta. I codici non si mostrano qui: stanno nelle bozze,
    e copiarli è il segno che una persona le ha aperte."""
    reps = {}
    for lang in LANGS:
        f = data_dir / file_name(country, lang)
        if not f.is_file():
            raise SystemExit(f"Manca la bozza {f.name}: prima va fatto un calcolo.")
        reps[lang] = json.loads(f.read_text(encoding="utf-8"))
    if all(is_public(r) for r in reps.values()):
        print(f"Il report {country} è già approvato: non c'è altro da fare.")
        return True
    print("Leggi le due bozze, in italiano e in inglese:")
    show([data_dir / file_name(country, lang, "md") for lang in LANGS])
    codes = []
    for lang, name in (("it", "italiana"), ("en", "inglese")):
        for _ in range(3):
            code = ask(f"\nCodice scritto in alto nella bozza {name}: ").strip().rstrip(".").lower()
            if code == read_code(reps[lang]["sections"]):
                codes.append(code)
                break
            print("Non corrisponde. È di 12 caratteri, dopo «da indicare per approvarlo» o «to be given to approve it».")
        else:
            raise SystemExit("Report non approvato, nessun file modificato.")
    who = ask("\nNome di chi ha letto (comparirà in pubblico nel report): ").strip()
    if not who:
        raise SystemExit("Serve un nome. Report non approvato, nessun file modificato.")
    if ask(f"\n{who}, hai letto le due bozze e le approvi? Scrivi sì: ").strip().lower() not in ("sì", "si", "si'"):
        raise SystemExit("Report non approvato, nessun file modificato.")
    approve_read(country, data_dir, who, codes)
    print(f"\nReport {country} approvato da {who}. Non è ancora pubblico: serve una pull request dei dati.")
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Report per paese, in bozza fino alla lettura di una persona.")
    ap.add_argument("--country", required=True)
    ap.add_argument("--data", type=Path)
    ap.add_argument("--approve", metavar="NOME", help="segna come letto e approvato il report già scritto")
    ap.add_argument("--read", nargs="*", default=[], metavar="CODICE",
                    help="con --approve: i codici scritti nella bozza italiana e in quella inglese, in quest'ordine")
    ap.add_argument("--guided", action="store_true", help="approva rispondendo alle domande, in un terminale")
    args = ap.parse_args(argv)
    country = args.country.upper()
    if not re.match(r"^[A-Z]{2}$", country):
        raise SystemExit("--country richiede un codice ISO a due lettere")
    data = args.data or paths.data_dir()
    if args.guided:
        if not sys.stdin.isatty():      # risponde una persona, non uno script né un modello
            raise SystemExit("Questo comando fa delle domande: aprilo in una finestra del Terminale.")
        approve_guided(country, data)
        return 0
    if args.approve:
        approve_read(country, data, args.approve, args.read)
        print(f"Report {country} approvato da {args.approve}.")
        return 0
    for p in write(country, data):
        print(p)
    print("Il report è una bozza: va letto da una persona, in italiano e in inglese, e approvato con --approve e --read.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
