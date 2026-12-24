"""Dove stanno i dati calcolati e quelli grandi (issue #88).

DATA_ROOT è la radice condivisa fra progetti, per esempio su un disco esterno: la cartella di questo è
`$DATA_ROOT/dc-monitor`. Senza DATA_ROOT i dati restano in `data/` dentro il repository.
Il file .env non viene letto: da qui conta solo l'ambiente del processo.
"""
from __future__ import annotations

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
