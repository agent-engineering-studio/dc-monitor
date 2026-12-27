"""Scrive su OpenStreetMap il gestore mancante, dove il progetto ne ha uno solo, citato e certo (PR #186).

    python -m pipeline.osm_bot --login                 # autorizza l'account del bot; lo usa make run
    python -m pipeline.osm_bot --country IT            # elenca che cosa cambierebbe
    python -m pipeline.osm_bot --country IT --apply    # scrive, solo se configurato

Scrive solo con il token di un account dedicato (DC_MONITOR_OSM_TOKEN) e l'indirizzo della discussione con la
comunità (DC_MONITOR_OSM_DISCUSSION), che il codice di condotta sulle modifiche automatiche chiede prima di
cominciare. Non sovrascrive tag, non riscrive un oggetto già scritto (registro nella cartella dei dati), non crea,
sposta o cancella oggetti, non tocca le geometrie. Il testo per la comunità è in specs/186-osm-operator-write/.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlencode

import requests

from . import osm, paths
from .config import OSM_BOT

TOKEN_ENV = "DC_MONITOR_OSM_TOKEN"          # noqa: S105 nome della variabile, non il segreto
DISCUSSION_ENV = "DC_MONITOR_OSM_DISCUSSION"
API_ENV = "DC_MONITOR_OSM_API"
CLIENT_ID_ENV = "DC_MONITOR_OSM_CLIENT_ID"
CLIENT_SECRET_ENV = "DC_MONITOR_OSM_CLIENT_SECRET"    # noqa: S105 nome della variabile, non il segreto
REDIRECT = "urn:ietf:wg:oauth:2.0:oob"                # il codice si legge sulla pagina e si incolla qui
API = "https://api.openstreetmap.org"
AUTH = "https://www.openstreetmap.org"     # OAuth 2 sta sul sito, non sull'indirizzo dell'API
WRITTEN_FILE = "osm_bot_written.json"     # oggetti già scritti: chi toglie il tag non se lo ritrova
TYPES = {"n": "node", "w": "way", "r": "relation"}


def plan(features: list[dict], done: frozenset = frozenset()) -> list[dict]:
    """Siti senza gestore in OSM con un solo gestore citato, con legame «certo»."""
    out = []
    for f in features:
        p = f["properties"]
        c = (p.get("cited") or {}).get("operator")
        if p.get("operator") or not c or c.get("others") or c.get("site_link") != "certo":
            continue
        if re.match(r"^[nwr]\d+$", p.get("id", "")) and p["id"] not in done:
            out.append({"osm_id": p["id"], "operator": c["value"], "source_url": c["source_url"]})
    return out[: OSM_BOT["max_objects_per_run"]]


def settings(env=None) -> dict | None:
    """None se manca il token o la discussione: allora non si scrive."""
    env = os.environ if env is None else env
    token, talk = env.get(TOKEN_ENV, "").strip(), env.get(DISCUSSION_ENV, "").strip()
    if not token or not talk.startswith("https://"):
        return None
    return {"token": token, "discussion": talk, "api": env.get(API_ENV, "").strip() or API}


def _say(text: str) -> None:
    """Messaggi sull'uscita degli errori: su quella normale esce solo il token, che scripts/osm_token.py raccoglie."""
    print(text, file=sys.stderr, flush=True)


def _ask(text: str) -> str:
    _say(text)
    return sys.stdin.readline()


def login(env=None, ask=_ask, say=_say, post=requests.post) -> str:
    """Flusso OAuth 2 senza browser nel contenitore: la persona apre l'indirizzo, entra con l'account del bot,
    autorizza e incolla il codice. Restituisce il token, senza mostrarlo."""
    env = os.environ if env is None else env
    client, secret = env.get(CLIENT_ID_ENV, "").strip(), env.get(CLIENT_SECRET_ENV, "").strip()
    if not client or not secret:
        raise SystemExit(f"Servono {CLIENT_ID_ENV} e {CLIENT_SECRET_ENV} nel file .env")
    base = (env.get(API_ENV, "").strip() or AUTH).rstrip("/")
    query = urlencode({"response_type": "code", "client_id": client, "redirect_uri": REDIRECT, "scope": "write_api"})
    say("Apri questo indirizzo in una finestra privata, entra con l'account del bot (non il tuo) e autorizza:\n"
        f"{base}/oauth2/authorize?{query}")
    code = ask("Incolla il codice di autorizzazione (Invio per rimandare):").strip()
    if not code:
        raise SystemExit("Autorizzazione rimandata.")
    r = post(f"{base}/oauth2/token", data={"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
                                          "client_id": client, "client_secret": secret},
             headers={"User-Agent": osm.USER_AGENT}, timeout=60)
    token = r.json().get("access_token") if r.status_code == 200 else None
    if not token:
        raise SystemExit(f"Token non ottenuto: HTTP {r.status_code}")
    return token


def _changeset(source_url: str, discussion: str) -> bytes:
    root = ET.Element("osm")
    cs = ET.SubElement(root, "changeset")
    tags = {"created_by": "dc-monitor", "bot": "yes", "comment": "Add missing operator to data centres",
            "source": source_url[:255], "discussion": discussion,
            "description": "https://github.com/agent-engineering-studio/dc-monitor"}
    for k, v in tags.items():
        ET.SubElement(cs, "tag", k=k, v=v)
    return ET.tostring(root)


def _updated(xml: bytes, kind: str, operator: str, changeset: str) -> bytes | None:
    """L'oggetto con il gestore aggiunto. None se ne ha già uno o non è più un data center."""
    root = ET.fromstring(xml)          # noqa: S314 risposta dell'API di OSM configurata dall'installazione
    el = root.find(kind)
    if el is None:
        return None
    tags = {t.get("k"): t.get("v") for t in el.findall("tag")}
    if tags.get("operator") or tags.get("owner") or not osm._is_dc(tags):
        return None
    el.set("changeset", changeset)
    ET.SubElement(el, "tag", k="operator", v=operator)
    return ET.tostring(root)


def apply(edits: list[dict], cfg: dict, http=requests.request, written=lambda osm_id: None) -> dict:
    """Rilegge ogni oggetto e scrive un changeset per fonte, così ogni fonte resta intera. Conta scritti, saltati ed
    errori; `written` segna subito ogni oggetto scritto."""
    base = cfg["api"].rstrip("/")
    auth = {"Authorization": f"Bearer {cfg['token']}", "User-Agent": osm.USER_AGENT}

    def call(method: str, path: str, data: bytes | None = None, headers=auth):
        r = http(method, f"{base}/api/0.6/{path}", data=data, headers=headers, timeout=60)
        if r.status_code != 200:
            raise RuntimeError(f"{method} {path}: HTTP {r.status_code}")
        return r

    out = {"written": [], "skipped": [], "errors": [], "changesets": []}
    opened: dict[str, str] = {}
    for e in edits:
        kind, num, source = TYPES[e["osm_id"][0]], e["osm_id"][1:], e["source_url"]
        try:
            current = call("GET", f"{kind}/{num}", headers={"User-Agent": osm.USER_AGENT}).content
            if _updated(current, kind, e["operator"], "0") is None:
                out["skipped"].append(e["osm_id"])
                continue
            if source not in opened:
                opened[source] = call("PUT", "changeset/create", _changeset(source, cfg["discussion"])).text.strip()
                out["changesets"].append(opened[source])
            call("PUT", f"{kind}/{num}", _updated(current, kind, e["operator"], opened[source]))
            written(e["osm_id"])
            out["written"].append(e["osm_id"])
        except (requests.RequestException, RuntimeError, ET.ParseError) as err:
            out["errors"].append(f"{e['osm_id']}: {str(err)[:160]}")
    for changeset in opened.values():
        try:
            call("PUT", f"changeset/{changeset}/close")
        except (requests.RequestException, RuntimeError) as err:     # OSM lo chiude da sé dopo un'ora
            out["errors"].append(f"chiusura: {str(err)[:160]}")
    return out


def run(country: str, data: Path, write: bool, env=None, http=requests.request) -> dict:
    cfg = settings(env)
    if country not in OSM_BOT["countries"]:
        return {"planned": [], "written": [], "enabled": cfg is not None}
    sites = json.loads((data / f"sites_{country}.geojson").read_text(encoding="utf-8"))
    log = data / WRITTEN_FILE
    done = json.loads(log.read_text(encoding="utf-8")) if log.is_file() else []
    edits = plan(sites["features"], frozenset(done))
    if not write or cfg is None:
        return {"planned": edits, "written": [], "enabled": cfg is not None}

    def record(osm_id: str) -> None:
        done.append(osm_id)
        paths.replace_text(log, json.dumps(done))

    return {"planned": edits, "enabled": True, **apply(edits, cfg, http, record)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Aggiunge su OpenStreetMap il gestore mancante dei data center")
    ap.add_argument("--country", default="IT")
    ap.add_argument("--data", type=Path, default=None)
    ap.add_argument("--apply", action="store_true", help="scrive davvero; senza, elenca soltanto")
    ap.add_argument("--login", action="store_true", help="autorizza l'account del bot e scrive il token sull'uscita")
    args = ap.parse_args(argv)
    if args.login:
        print(login())
        return 0
    result = run(args.country.upper(), args.data or paths.data_dir(), args.apply)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.apply and not result["enabled"]:
        print(f"Nulla scritto: servono {TOKEN_ENV} e {DISCUSSION_ENV}.")
    return 1 if result.get("errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())
