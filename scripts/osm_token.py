"""Ottiene il token del bot di OpenStreetMap all'avvio e lo scrive in .env, senza mostrarlo (PR #186).

Lo chiama make run prima di accendere i contenitori. Se le chiavi mancano o il token c'è già non fa nulla. Senza un
terminale (controllo settimanale, Claude) non chiede e avvisa soltanto. Un'autorizzazione rimandata o rifiutata non
ferma l'avvio. Usa solo la libreria standard: gira sull'host, dove le dipendenze possono mancare.
"""
from __future__ import annotations

import argparse
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
TOKEN = "DC_MONITOR_OSM_TOKEN"          # noqa: S105 nome della variabile, non il segreto
KEYS = ("DC_MONITOR_OSM_CLIENT_ID", "DC_MONITOR_OSM_CLIENT_SECRET")
LOGIN = ["run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "worker", "-m", "pipeline.osm_bot", "--login"]


def _line(name: str) -> re.Pattern:
    return re.compile(rf"^[ \t]*(?:export[ \t]+)?{name}[ \t]*=[ \t]*([^\r\n]*)", re.M)


def value(text: str, name: str) -> str:
    """Valore di una variabile: vale l'ultima riga. Vuoti, commenti e il segnaposto «...» contano come assenti."""
    found = _line(name).findall(text)
    raw = re.sub(r"(^|\s)#.*", "", found[-1]).strip().strip("\"'") if found else ""
    return "" if raw == "..." else raw


def with_token(text: str, token: str) -> str:
    """Il testo di .env con il token al posto dell'ultima riga che lo definisce, o in fondo. Il resto non cambia."""
    found = list(_line(TOKEN).finditer(text))
    if found:
        return text[:found[-1].start()] + f"{TOKEN}={token}" + text[found[-1].end():]
    return text + ("" if not text or text.endswith("\n") else "\n") + f"{TOKEN}={token}\n"


def save(path: Path, token: str) -> None:
    """Scrive accanto, leggibile solo da chi esegue, e poi rinomina: .env non resta mai a metà."""
    path = path.resolve()
    with path.open(encoding="utf-8", newline="") as f:
        text = with_token(f.read(), token)
    tmp = path.with_name(".env.nuovo")          # già escluso dall'immagine; si toglie comunque in ogni caso
    tmp.unlink(missing_ok=True)
    try:
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def ensure(path: Path, compose: list[str], force: bool = False, interactive: bool | None = None,
           env=None, runner=subprocess.run) -> bool:
    """Vero se non c'è altro da fare; falso se il token manca ancora."""
    env = os.environ if env is None else env
    text = path.read_text(encoding="utf-8") if path.is_file() else ""

    def get(name: str) -> str:
        return env.get(name, "").strip() or value(text, name)

    if not force and (get(TOKEN) or not all(get(k) for k in KEYS)):
        return True
    if not path.is_file() or not all(get(k) for k in KEYS):
        print(f"OpenStreetMap: servono {' e '.join(KEYS)} nel file .env.")
        return False
    if not (sys.stdin.isatty() if interactive is None else interactive):
        print("OpenStreetMap: manca il token del bot. Per autorizzarlo esegui make osm-login in un terminale.")
        return False
    done = runner([*compose, *LOGIN], stdout=subprocess.PIPE, text=True, check=False)
    token = (done.stdout or "").strip()
    if done.returncode or not re.fullmatch(r"[\w.~+/=-]+", token):
        print("OpenStreetMap: token non ottenuto, .env non è cambiato. Per riprovare: make osm-login")
        return False
    save(path, token)
    print("OpenStreetMap: token salvato in .env.")
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Token del bot di OpenStreetMap in .env")
    ap.add_argument("--compose", default="docker compose")
    ap.add_argument("--force", action="store_true", help="rifà l'autorizzazione anche se il token c'è già")
    args = ap.parse_args(argv)
    ok = ensure(ENV_FILE, shlex.split(args.compose), args.force)
    return 0 if ok or not args.force else 1       # all'avvio un token mancante non ferma i contenitori


if __name__ == "__main__":
    raise SystemExit(main())
