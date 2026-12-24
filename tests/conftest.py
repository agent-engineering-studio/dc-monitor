"""Fixture condivise fra i file di test."""
import os

# I test non dipendono dalle cartelle della macchina (issue #88). Va fatto prima di ogni importazione:
# api.main legge la cartella dei dati quando viene importata.
for _name in ("DATA_ROOT", "DC_MONITOR_DATA"):
    os.environ.pop(_name, None)

from tests.test_pipeline import overpass  # noqa: E402, F401  geometrie sintetiche usate anche da test_verification_bundle
