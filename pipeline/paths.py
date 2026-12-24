"""Dove stanno i dati calcolati e quelli grandi (issue #88).

DATA_ROOT è la radice condivisa fra progetti, per esempio su un disco esterno: la cartella di questo è
`$DATA_ROOT/dc-monitor`. Senza DATA_ROOT i dati restano in `data/` dentro il repository.
Il file .env non viene letto: da qui conta solo l'ambiente del processo.
"""
from __future__ import annotations

import contextlib
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT_DIR = "dc-monitor"


def data_dir(env: dict | None = None) -> Path:
    """Cartella dei dati: DC_MONITOR_DATA, altrimenti <DATA_ROOT>/dc-monitor, altrimenti <repo>/data.

    I valori vuoti o di soli spazi valgono come assenti. La cartella sotto DATA_ROOT non viene mai creata qui:
    con il disco scollegato su macOS si finirebbe per scrivere sul disco interno, sotto /Volumes.
    """
    env = os.environ if env is None else env
    explicit = env.get("DC_MONITOR_DATA", "").strip()
    if explicit:
        return Path(explicit)
    root = env.get("DATA_ROOT", "").strip()
    if not root:
        return ROOT / "data"
    path = Path(root) / PROJECT_DIR
    if not path.is_dir():
        raise SystemExit(f"cartella dei dati non trovata: {path}. Forse il disco indicato da DATA_ROOT non è "
                         "collegato; al primo uso creala con «make data-init».")
    return path


@contextlib.contextmanager
def exclusive(folder: Path):
    """Una scrittura alla volta nella cartella, anche fra processi (riga di comando, worker, server MCP).

    Il blocco è sulla cartella stessa, senza file in più, e cade da solo se il processo muore. Dove fcntl non esiste
    (Windows) o la cartella manca ancora, non c'è blocco. Non è rientrante: non va preso due volte di seguito.
    """
    try:
        import fcntl
    except ImportError:
        fcntl = None
    if fcntl is None or not folder.is_dir():
        yield
        return
    fd = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def replace_text(path: Path, text: str) -> None:
    """Scrive accanto e poi rinomina: chi legge trova il file vecchio o quello nuovo, mai uno a metà."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.nuovo")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
