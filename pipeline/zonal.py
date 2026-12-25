"""Modalità personale (issue #73): intensità carbonica oraria per zona di mercato italiana, solo in locale.

Fonte dei dati: produzione effettiva per tipo (ENTSO-E Transparency Platform, documento A75, processo A16, articolo 16.1.b/c
del regolamento UE 543/2013), pubblicata da Terna per ogni zona. Questi dati NON sono nell'elenco che ENTSO-E rende
riutilizzabile con licenza CC BY 4.0, e il titolare per l'Italia è Terna. Le condizioni d'uso della piattaforma (punto 3.1)
consentono l'uso «for any purpose whatsoever» citando la fonte, ma chiedono il consenso del titolare quando c'è rischio di
ledere i suoi diritti: per questo i valori calcolati qui restano sulla macchina di chi li calcola, in un file separato,
e non entrano mai nei file pubblici (riepilogo, GeoJSON, ZIP ODbL, pacchetto dei risultati, sito pubblico).

Si accende solo con DC_MONITOR_PERSONAL_DATA=1 e con il token personale in ENTSOE_API_TOKEN. Il token si ottiene
registrandosi su https://transparency.entsoe.eu e scrivendo a transparency@entsoe.eu con oggetto «RESTful API access»
(procedura del centro assistenza ENTSO-E, letta il 23/12/2026).

Metodo: intensità della produzione della zona, ora per ora = Σ produzione per tipo × fattore ISPRA / Σ produzione.
Non tiene conto degli scambi fra zone né dell'import: è l'intensità di ciò che la zona produce, non di ciò che consuma.
Per un data center a carico costante l'intensità media dell'anno è la media semplice delle ore.

Comportamento del servizio osservato il 23/12/2026 (collaudo con il token del maintainer):
- risposte con intervalli di 15 minuti (PT15M) e, per alcune fonti, più Period nello stesso giorno;
- serie di consumo (outBiddingZone_Domain) per pompaggio e accumuli, escluse dal calcolo;
- una risposta 527 «Unexpected interruption of server connection» del gateway, riuscita alla ripetizione;
- un anno di una zona pesa da 16 a 41 MB e richiede 40-50 secondi; le 7 zone circa 5 minuti;
- curva A03: un valore uguale al precedente manca nella risposta e va ricostruito. Prima del 24/12/2026 non lo si
  faceva: alcune ore restavano senza fonti fossili e la media di CNOR risultava 162,7 invece di 135,7.
"""
from __future__ import annotations

import csv
import json
import os
import re
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests
from defusedxml import ElementTree as ET  # XML da un servizio esterno: niente entità esterne né espansioni

from .config import ZONAL

ZONES_FILE = Path(__file__).resolve().parent.parent / "data_reference" / "zones_IT.csv"
PERSONAL_DIR = "personal"
TOKEN_ENV, SWITCH_ENV = "ENTSOE_API_TOKEN", "DC_MONITOR_PERSONAL_DATA"
NOTICE = ("Uso personale: intensità calcolata da dati ENTSO-E/Terna non ripubblicabili senza il consenso di Terna. "
          "Non pubblicare né condividere questi valori.")
NOTICE_EN = ("Personal use: intensity computed from ENTSO-E/Terna data that cannot be republished without Terna's consent. "
             "Do not publish or share these values.")
RESOLUTION_MIN = {"PT15M": 15, "PT30M": 30, "PT60M": 60}


def enabled(env=None) -> bool:
    """Modalità personale accesa: scelta esplicita e token presente, e mai su un'istanza pubblica o in GitHub Actions,
    dove i risultati finirebbero nel sito pubblico (per esempio GitHub Pages) anche per un segreto aggiunto per errore."""
    env = os.environ if env is None else env
    if env.get("DC_MONITOR_PUBLIC_INSTANCE", "").strip() == "1" or env.get("GITHUB_ACTIONS", "").strip() == "true":
        return False
    return env.get(SWITCH_ENV, "").strip() == "1" and bool(env.get(TOKEN_ENV, "").strip())


def load_zones(text: str) -> dict[str, dict]:
    """Per codice regione ISO 3166-2: {"zone", "eic"}."""
    rows = csv.DictReader(line for line in text.splitlines() if line and not line.startswith("#"))
    return {r["region_code"]: {"zone": r["zone"], "eic": r["eic"]} for r in rows}


def _ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)


def parse(xml_text: str) -> dict[str, dict[str, float]]:
    """Produzione oraria per tipo dalla risposta A75: {ora UTC "AAAA-MM-GGTHH": {psrType: MWh}}.

    Contano solo le serie con inBiddingZone_Domain (produzione); quelle con outBiddingZone_Domain sono consumi (per
    esempio il pompaggio). Le quantità sono potenze medie in MW per intervallo: l'energia di un'ora è la media delle
    potenze degli intervalli che cadono in quell'ora, in MWh.

    Con la curva A03 (blocchi di durata variabile, quella che il servizio usa) un punto vale fino al successivo, o
    fino alla fine del Period: le posizioni uguali alla precedente mancano nella risposta e qui si ricostruiscono.
    """
    root = ET.fromstring(xml_text)
    ns = {"n": root.tag[1:root.tag.index("}")]} if root.tag.startswith("{") else {"n": ""}
    q = (lambda p: p.replace("n:", "")) if not ns["n"] else (lambda p: p)
    sums: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for tsr in root.findall(q("n:TimeSeries"), ns):
        if tsr.find(q("n:inBiddingZone_Domain.mRID"), ns) is None:
            continue
        psr_el = tsr.find(q("n:MktPSRType/n:psrType"), ns)
        if psr_el is None:
            continue
        psr = psr_el.text.strip()
        curve = tsr.find(q("n:curveType"), ns)
        blocks = curve is not None and curve.text.strip() == "A03"
        for period in tsr.findall(q("n:Period"), ns):
            start = _ts(period.find(q("n:timeInterval/n:start"), ns).text.strip())
            step = RESOLUTION_MIN[period.find(q("n:resolution"), ns).text.strip()]
            end = _ts(period.find(q("n:timeInterval/n:end"), ns).text.strip())
            points = sorted((int(pt.find(q("n:position"), ns).text), float(pt.find(q("n:quantity"), ns).text))
                            for pt in period.findall(q("n:Point"), ns))
            after_last = int((end - start) / timedelta(minutes=step)) + 1
            for i, (pos, mw) in enumerate(points):
                until = (points[i + 1][0] if i + 1 < len(points) else after_last) if blocks else pos + 1
                for k in range(pos, until):
                    t = start + timedelta(minutes=step * (k - 1))
                    sums[t.strftime("%Y-%m-%dT%H")][psr].append(mw)
    return {h: {p: sum(v) / len(v) for p, v in by.items()} for h, by in sums.items()}


def hourly_intensity(gen: dict[str, dict[str, float]], factors: dict[str, float]) -> dict[str, float]:
    """g CO2/kWh per ora: media dei fattori pesata sulla produzione. Ore senza produzione: escluse."""
    out = {}
    for h, by in gen.items():
        total = sum(v for v in by.values() if v > 0)
        if total > 0:
            out[h] = sum(v * factors.get(p, 0.0) for p, v in by.items() if v > 0) / total
    return dict(sorted(out.items()))


def summarize(hourly: dict[str, float]) -> dict:
    """Media annua a carico costante (media semplice delle ore), medie mensili, e copertura in ore."""
    if not hourly:
        return {"hours": 0, "mean_g_kwh": None, "monthly": {}}
    by_month: dict[str, list[float]] = defaultdict(list)
    for h, v in hourly.items():
        by_month[h[:7]].append(v)
    return {"hours": len(hourly), "mean_g_kwh": round(sum(hourly.values()) / len(hourly), 1),
            "min_g_kwh": round(min(hourly.values()), 1), "max_g_kwh": round(max(hourly.values()), 1),
            "monthly": {m: round(sum(v) / len(v), 1) for m, v in sorted(by_month.items())}}


def request_params(eic: str, year: int) -> dict:
    """Un anno solare, il massimo consentito per la produzione per tipo. Orari in UTC."""
    return {"documentType": "A75", "processType": "A16", "in_Domain": eic,
            "periodStart": f"{year}01010000", "periodEnd": f"{year + 1}01010000"}


def fetch(token: str, eic: str, year: int, get=requests.get, sleep=time.sleep, retries: int = 3) -> str:
    """Risposta XML dell'API. Il token resta nella richiesta, mai nei log o nei file. Ripete su 429 e 5xx."""
    for attempt in range(retries + 1):
        r = get(ZONAL["api_url"], params={**request_params(eic, year), "securityToken": token}, timeout=180)
        if r.status_code == 429 or r.status_code >= 500:
            if attempt < retries:
                sleep(float(r.headers.get("Retry-After") or 10 * (attempt + 1)))
                continue
        if r.status_code >= 400:
            # il messaggio di errore dell'API non contiene il token, ma non lo si stampa comunque
            raise RuntimeError(f"ENTSO-E HTTP {r.status_code} per {eic} {year}")
        return r.text
    raise RuntimeError("unreachable")  # pragma: no cover


def compute(sites_regions: dict[str, str], year: int, token: str, zones: dict[str, dict], fetch_fn=None) -> dict:
    """Intensità per zona e per sito. sites_regions: {osm_id: codice regione}."""
    fetch_fn = fetch_fn or (lambda eic, y: fetch(token, eic, y))
    by_eic = {}
    for z in {(v["zone"], v["eic"]) for v in zones.values()}:
        by_eic[z[1]] = z[0]
    out_zones, errors = {}, {}
    for eic, zone in sorted(by_eic.items(), key=lambda x: x[1]):
        try:
            hourly = hourly_intensity(parse(fetch_fn(eic, year)), ZONAL["factors_g_kwh"])
            out_zones[zone] = {"eic": eic, **summarize(hourly), "hourly": {h: round(v, 1) for h, v in hourly.items()}}
        except Exception as e:  # una zona che fallisce non ferma le altre
            errors[zone] = str(e)[:160]
    sites = {}
    for i, code in sites_regions.items():
        z = zones.get(code)
        if z and z["zone"] in out_zones and out_zones[z["zone"]]["mean_g_kwh"] is not None:
            sites[i] = {"zone": z["zone"], "ci_g_kwh": out_zones[z["zone"]]["mean_g_kwh"]}
    return {"personal_use_only": True, "notice": NOTICE, "notice_en": NOTICE_EN, "year": year,
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "source": "ENTSO-E Transparency Platform, produzione effettiva per tipo (A75/A16), dati di Terna",
            "factors": {"source": "ISPRA (2026), Rapporti 430/2026, tabella 1.8", "year": ZONAL["factors_year"],
                        "g_kwh": ZONAL["factors_g_kwh"]},
            "method": "intensità della produzione della zona, media semplice delle ore (carico costante); scambi esclusi",
            "zones": out_zones, "sites": sites, "errors": errors}


def write(out_dir: Path, country: str, data: dict) -> Path:
    """File separato, fuori dai file pubblici: <out>/personal/zonal_XX.json."""
    d = Path(out_dir) / PERSONAL_DIR
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"zonal_{country}.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def last_full_year(today: str | None = None) -> int:
    today = today or datetime.now(UTC).date().isoformat()
    return int(today[:4]) - 1


_TOKEN_RE = re.compile(r"securityToken=[^&\s]+")


def redact(text: str) -> str:
    """Toglie il token da un testo prima di stamparlo."""
    return _TOKEN_RE.sub("securityToken=[redatto]", text)


__all__ = ["enabled", "load_zones", "parse", "hourly_intensity", "summarize", "request_params", "fetch", "compute",
           "write", "last_full_year", "redact", "NOTICE"]


# ---------- medie pubblicabili (issue #81) ----------
#
# Decisione del maintainer del 23/12/2026: sul sito pubblico, non commerciale, vanno solo aggregati calcolati da noi,
# cioè la media annua e le medie mensili di ogni zona. Niente serie orarie né dati di produzione, che restano in
# data/personal/. Le medie stanno in data_reference/zonal_IT_<anno>.json, generato in locale con il token
# (python -m pipeline.zonal --year 2025) e letto dalla pipeline anche senza token.
# Rischio dichiarato: le note legali di Terna autorizzano la riproduzione solo per uso personale e non commerciale.

REFERENCE_DIR = Path(__file__).resolve().parent.parent / "data_reference"
ATTRIBUTION = ("Fonte: ENTSO-E Transparency Platform, produzione effettiva per tipo (dati Terna); "
               "elaborazione dc-monitor con i fattori ISPRA (Rapporti 430/2026, tabella 1.8)")
ATTRIBUTION_EN = ("Source: ENTSO-E Transparency Platform, actual generation per type (Terna data); "
                  "processed by dc-monitor with ISPRA factors (Rapporti 430/2026, table 1.8)")


def aggregates(data: dict) -> dict:
    """Dal calcolo completo solo le cifre pubblicabili: media annua, medie mensili e ore coperte per zona."""
    return {"country": "IT", "year": data["year"], "generated_at": data["generated_at"],
            "attribution": ATTRIBUTION, "attribution_en": ATTRIBUTION_EN, "factors": data["factors"],
            "method": "intensità della produzione della zona; media semplice delle ore (carico costante); scambi esclusi",
            "method_en": "intensity of the zone's production; simple mean of the hours (constant load); exchanges excluded",
            "zones": {z: {"eic": v["eic"], "mean_g_kwh": v["mean_g_kwh"], "hours": v["hours"], "monthly": v["monthly"]}
                      for z, v in sorted(data["zones"].items())}}


def reference_path(country: str, year: int) -> Path:
    return REFERENCE_DIR / f"zonal_{country}_{year}.json"


def latest_reference(country: str) -> dict | None:
    files = sorted(REFERENCE_DIR.glob(f"zonal_{country}_*.json"))
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def site_zones(ref: dict, site_regions: dict[str, str], zones: dict[str, dict]) -> dict[str, dict]:
    """Per sito: zona e media annua pubblicabile. Un sito fuori da ogni regione nota resta senza."""
    out = {}
    for i, code in site_regions.items():
        z = zones.get(code)
        if z and z["zone"] in ref["zones"] and ref["zones"][z["zone"]]["mean_g_kwh"] is not None:
            out[i] = {"zone": z["zone"], "mean_g_kwh": ref["zones"][z["zone"]]["mean_g_kwh"], "year": ref["year"]}
    return out


def main() -> None:
    import argparse
    p = argparse.ArgumentParser(description="Medie per zona pubblicabili (issue #81): richiede ENTSOE_API_TOKEN")
    p.add_argument("--year", type=int, default=None, help="anno solare intero, es. 2025")
    args = p.parse_args()
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not token:
        raise SystemExit("Serve ENTSOE_API_TOKEN nell'ambiente (vedi docs/riferimenti/installazione.md, «Chiavi da mettere in .env»)")
    year = args.year or last_full_year()
    data = compute({}, year, token, load_zones(ZONES_FILE.read_text(encoding="utf-8")))
    if data["errors"]:
        raise SystemExit(f"Zone non lette: {data['errors']}: il file di riferimento non viene scritto")
    path = reference_path("IT", year)
    path.write_text(json.dumps(aggregates(data), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Scritto {path}: medie annue " + ", ".join(f"{z} {v['mean_g_kwh']}" for z, v in sorted(data["zones"].items())))


if __name__ == "__main__":
    main()
