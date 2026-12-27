"""Livello "osservato": NO2 troposferico Sentinel-5P attorno a ogni sito.

Usa la Statistical API di Sentinel Hub sul Copernicus Data Space Ecosystem.
Servono credenziali OAuth gratuite (dashboard CDSE -> User settings -> OAuth clients):
    export CDSE_CLIENT_ID=...  CDSE_CLIENT_SECRET=...

ATTENZIONE SUL SIGNIFICATO. Un pixel TROPOMI copre circa 3,5 × 5,5 km: il valore
attorno a un data center include traffico, industrie e città vicine. L'indicatore
calcolato qui (rapporto sito / sfondo) segnala i siti da approfondire, ad esempio
quelli con generazione a gas in loco. NON è una misura delle emissioni del sito.

Comportamento del servizio osservato il 22/12/2026 (issue #3):
- con un intervallo mensile e il mosaico predefinito il servizio usa una sola acquisizione
  per mese: metà dei mesi risulta vuota per le nubi. Si chiedono quindi intervalli
  giornalieri (un passaggio al giorno sull'Italia) e la media mensile si calcola qui;
- i mesi senza dati hanno "mean": "NaN" come stringa;
- il costo di una richiesta sta nell'intestazione x-processingunits-spent: circa 2,4 unità
  per un anno di intervalli giornalieri, sia sul riquadro del sito sia su quello dello sfondo;
  un anno richiede circa 75 secondi di elaborazione;
- il token dura 1800 secondi;
- con dataFilter timeliness "OFFL" il catalogo parte da luglio 2022: gli anni precedenti sono
  sotto "RPRO" (rielaborazione). Senza filtro il servizio restituisce entrambi, con gli stessi
  valori delle due tipologie, e la serie copre tutto il periodo;
- una richiesta su 4,5 anni ha avuto risposta 504 (Gateway Timeout): le richieste si
  spezzano in tratti di un anno solare;
- il 23/12/2026 una richiesta di un anno non ha avuto risposta entro 600 secondi (timeout di
  lettura): si ripete come un 5xx.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict

import requests

TOKEN_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"  # noqa: S105 indirizzo del servizio, non una password
STATS_URL = "https://sh.dataspace.copernicus.eu/statistics/v1"
CRS84 = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
# Primo giorno con NO2 Sentinel-5P OFFL nel catalogo: prima la richiesta non restituisce nulla.
S5P_FIRST_DAY = "2018-05-01"

EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: [{ bands: ["NO2", "dataMask"] }],
    output: [
      { id: "no2", bands: 1, sampleType: "FLOAT32" },
      { id: "dataMask", bands: 1 }
    ]
  };
}
function evaluatePixel(s) {
  return { no2: [s.NO2], dataMask: [s.dataMask] };
}
"""


def _credentials(client_id: str | None, client_secret: str | None) -> tuple[str, str]:
    client_id = client_id or os.environ.get("CDSE_CLIENT_ID")
    client_secret = client_secret or os.environ.get("CDSE_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise RuntimeError("Imposta CDSE_CLIENT_ID e CDSE_CLIENT_SECRET (client OAuth del Copernicus Data Space)")
    return client_id, client_secret


def _token_response(client_id: str | None = None, client_secret: str | None = None, post=requests.post) -> dict:
    cid, secret = _credentials(client_id, client_secret)
    r = post(TOKEN_URL, data={"grant_type": "client_credentials", "client_id": cid, "client_secret": secret}, timeout=30)
    r.raise_for_status()
    return r.json()


def get_token(client_id: str | None = None, client_secret: str | None = None) -> str:
    return _token_response(client_id, client_secret)["access_token"]


class TokenSource:
    """Token che si rinnova da solo prima della scadenza e conta richieste e unità di elaborazione.

    Una verifica completa dura più dei 30 minuti di validità del token. Le funzioni che fanno richieste
    accettano un token come stringa oppure un TokenSource; con il secondo il consumo viene registrato.
    """

    margin_s = 120.0  # rinnovo con questo anticipo sulla scadenza

    def __init__(self, client_id: str | None = None, client_secret: str | None = None, post=requests.post, clock=time.monotonic):
        self._cid, self._secret = _credentials(client_id, client_secret)
        self._post, self._clock = post, clock
        self._token, self._expires = None, 0.0
        self._lock = threading.Lock()
        self.requests, self.processing_units = 0, 0.0

    def __call__(self) -> str:
        with self._lock:
            if self._token is None or self._clock() > self._expires - self.margin_s:
                j = _token_response(self._cid, self._secret, post=self._post)
                self._token, self._expires = j["access_token"], self._clock() + float(j.get("expires_in", 600))
            return self._token

    def record(self, processing_units: float) -> None:
        with self._lock:
            self.requests += 1
            self.processing_units += processing_units

    def usage(self) -> dict:
        return {"requests": self.requests, "processing_units": round(self.processing_units, 2)}


def retry_wait_s(headers, attempt: int) -> float:
    """Secondi da aspettare prima di riprovare. Copernicus scrive Retry-After in millisecondi, non in secondi come lo
    standard HTTP: osservato 1913 il 27/12/2026 (issue #187), cioè 2 secondi e non 32 minuti.
    Il margine cresce a ogni tentativo, come consiglia il servizio: più richieste in parallelo si contendono lo stesso
    ritmo, e la sola attesa indicata esaurirebbe i tentativi (visto con 3 richieste insieme)."""
    try:
        return float(headers.get("Retry-After")) / 1000 + 5.0 * 2**attempt
    except (TypeError, ValueError):       # intestazione assente, o una data come ammette lo standard
        return 10.0 * (attempt + 1)


def post_statistics(token, body: dict, timeout: float = 600, retries: int = 3, post=requests.post, sleep=time.sleep) -> dict:
    """Invia una richiesta alla Statistical API. Ripete su 429, sugli errori del servizio (5xx) e sui timeout di
    lettura o le connessioni cadute: il 23/12/2026 una richiesta Sentinel-5P di un anno non ha avuto risposta in 600 s."""
    for attempt in range(retries + 1):
        bearer = token() if callable(token) else token
        try:
            r = post(STATS_URL, json=body, timeout=timeout,
                     headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json", "Accept": "application/json"})
        except (requests.Timeout, requests.ConnectionError):
            if attempt < retries:
                sleep(10 * (attempt + 1))
                continue
            raise
        if r.status_code == 429 or r.status_code >= 500:
            if attempt < retries:
                sleep(retry_wait_s(r.headers, attempt))
                continue
        r.raise_for_status()
        if hasattr(token, "record"):
            token.record(float(r.headers.get("x-processingunits-spent") or 0))
        return r.json()
    raise RuntimeError("unreachable")  # pragma: no cover


def build_request(lat: float, lon: float, half_deg: float, date_from: str, date_to: str, min_qa: int = 75,
                  res_deg: float = 0.025) -> dict:
    """Richiesta di NO2 giornaliero (mol/m²) su un riquadro centrato sul sito."""
    return {
        "input": {
            "bounds": {
                "bbox": [lon - half_deg, lat - half_deg, lon + half_deg, lat + half_deg],
                "properties": {"crs": CRS84},
            },
            # nessun filtro su timeliness: OFFL copre solo da luglio 2022, RPRO gli anni prima (vedi sopra)
            "data": [{
                "type": "sentinel-5p-l2",
                "processing": {"minQa": min_qa},
            }],
        },
        "aggregation": {
            "timeRange": {"from": f"{date_from}T00:00:00Z", "to": f"{date_to}T00:00:00Z"},
            "aggregationInterval": {"of": "P1D"},
            "evalscript": EVALSCRIPT,
            # gradi; il pixel TROPOMI è di circa 0,05°: a metà passo il riquadro del sito ha 4×4 campioni
            "resx": res_deg, "resy": res_deg,
        },
    }


def parse_response(payload: dict) -> list[dict]:
    """Media mensile dei valori giornalieri validi, con il numero di giorni che la compongono."""
    days = defaultdict(list)
    for item in payload.get("data", []):
        stats = (((item.get("outputs") or {}).get("no2") or {}).get("bands") or {}).get("B0", {}).get("stats")
        if not stats or stats.get("sampleCount", 0) == stats.get("noDataCount", 0):
            continue  # giorno senza osservazioni valide (nubi, qualità insufficiente, nessun passaggio)
        mean = stats.get("mean")
        if isinstance(mean, (int, float)) and mean == mean:  # il servizio scrive "NaN" come stringa; esclude anche il NaN numerico
            days[item["interval"]["from"][:7]].append(mean)
    return [{"month": m, "no2_mol_m2": sum(v) / len(v), "days": len(v)} for m, v in sorted(days.items())]


def year_chunks(date_from: str, date_to: str) -> list[tuple[str, str]]:
    """Il periodo [date_from, date_to) spezzato in tratti che non superano un anno solare."""
    out, start = [], date_from
    while start < date_to:
        end = min(date_to, f"{int(start[:4]) + 1}-01-01")
        out.append((start, end))
        start = end
    return out


def site_series(token, lat: float, lon: float, date_from: str, date_to: str,
                site_half_deg: float = 0.05, background_half_deg: float = 0.5) -> dict:
    """Serie mensile sul sito e sullo sfondo regionale, più il loro rapporto medio."""
    date_from = max(date_from, S5P_FIRST_DAY)

    def call(half: float, res: float) -> list[dict]:
        days = []
        for a, b in year_chunks(date_from, date_to):
            days += post_statistics(token, build_request(lat, lon, half, a, b, res_deg=res)).get("data", [])
        return parse_response({"data": days})

    site = call(site_half_deg, 0.025)
    bg = {m["month"]: m["no2_mol_m2"] for m in call(background_half_deg, 0.05)}
    ratios = [m["no2_mol_m2"] / bg[m["month"]] for m in site if bg.get(m["month"], 0) > 0]
    return {
        "series": [{**m, "background_mol_m2": bg.get(m["month"])} for m in site],
        "site_over_background": round(sum(ratios) / len(ratios), 3) if ratios else None,
        "months": len(ratios),
    }
