"""Ipotesi del modello di stima. Ogni valore qui dentro è una SCELTA DICHIARATA,
non un dato misurato: va sostituito con valori reali dove l'operatore li pubblica.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Range:
    """Forbice di incertezza: basso / centrale / alto."""

    low: float
    central: float
    high: float

    def scale(self, k: float) -> Range:
        return Range(self.low * k, self.central * k, self.high * k)

    def round(self, n: int = 3) -> dict:
        return {"low": round(self.low, n), "central": round(self.central, n), "high": round(self.high, n)}


@dataclass(frozen=True)
class Assumptions:
    # kW di potenza IT per m² di superficie lorda di pavimento (impronta × piani).
    density_kw_m2: Range = field(default_factory=lambda: Range(0.3, 0.8, 1.5))
    # Piani da assumere quando OSM non riporta building:levels.
    default_levels: float = 1.0
    # Quota di un campus (terreno) coperta da edifici, usata solo se i singoli edifici non sono mappati.
    campus_coverage: float = 0.30
    # Potenza IT (MW) per i siti mappati come semplice punto, senza geometria.
    point_mw: Range = field(default_factory=lambda: Range(0.1, 0.5, 2.0))
    # Carico IT medio / potenza IT nominale installata.
    load_factor: Range = field(default_factory=lambda: Range(0.4, 0.6, 0.8))
    # Power Usage Effectiveness: energia totale del sito / energia IT.
    pue: Range = field(default_factory=lambda: Range(1.2, 1.5, 1.8))

    def to_dict(self) -> dict:
        return asdict(self)


HOURS_PER_YEAR = 8760

# Generazione in loco (issue #6). Un generatore o un impianto OSM viene associato al data center
# che lo contiene oppure, se è fuori, al sito il cui perimetro è più vicino entro questa distanza.
ONSITE_MAX_DISTANCE_M = 300.0
# Valori di generator:source / plant:source che indicano combustione, cioè emissioni dirette in loco.
COMBUSTION_SOURCES = frozenset({"gas", "diesel", "oil", "gasoline", "biogas", "biomass", "coal", "waste"})
# Un impianto (power=plant) con potenza dichiarata in OSM sopra questa soglia è una centrale che
# alimenta la rete, non generazione al servizio del data center, anche se gli è accanto.
# Caso osservato il 13/12/2026: la centrale a gas Enipower di Ferrera Erbognone (1030 MW).
GRID_PLANT_MIN_MW = 100.0
# Fonti che non emettono in loco.
RENEWABLE_SOURCES = frozenset({"solar", "wind", "hydro"})

# Potenza IT installata per paese (MW), usata per la calibrazione quando l'API carica
# i dati da sola all'avvio. È un dato esterno fornito a mano, non una stima del modello.
# IT: Osservatorio Data Center del Politecnico di Milano, 609 MW IT installati nel 2025.
NATIONAL_IT_MW = {"IT": 609.0}

SOURCES = {
    "sites": "© OpenStreetMap contributors (ODbL) via Overpass API",
    "carbon_intensity": "Ember, Yearly Electricity Data (CC BY 4.0), via Our World in Data energy dataset",
    "no2": "Copernicus Sentinel-5P TROPOMI L2 NO2, Copernicus Data Space Ecosystem",
}
