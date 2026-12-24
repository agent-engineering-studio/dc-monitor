# dc-monitor

[Italiano](../index.md) · **English**

dc-monitor maps the Italian data centres found on OpenStreetMap, **estimates** the emissions from the electricity they use, and checks the estimate against satellites of the European Copernicus programme. The code is open source under the MIT licence; the data it produces is released under ODbL 1.0.

[Open the map](https://agentengineering.it/dc-monitor/mappa/?lang=en){ .md-button .md-button--primary } [Methodology and limits](https://agentengineering.it/dc-monitor/mappa/methodology.html){ .md-button }

## An estimate, not a measurement

Most of a data centre's emissions come from the electricity it uses. They are released at the power plants that feed the grid, not at the building, and no satellite can see them above the site. So the main figure is an estimate, from a formula anyone can recompute:

    emissions = IT power × load factor × PUE × 8760 hours × grid carbon intensity

Every figure comes with its range and its reliability label. Each assumption is stated in the [technical documentation](readme.md).

## What the satellite does

Copernicus does not confirm the estimated tonnes. It checks two inputs of the formula and can contradict them.

- **Sentinel-2** shows whether the mapped footprint is a building or vegetated land, and when the vegetation disappeared.
- **Sentinel-5P** compares nitrogen dioxide above the site with the regional background, before and after opening: an increase hints at on-site combustion that the grid-based estimate leaves out.

Each site gets one of four states: consistent, underestimated, contradicted, not verifiable. The satellite can zero an estimate or flag it as incomplete, never certify its value.

## The map on this site

The [map](https://agentengineering.it/dc-monitor/mappa/?lang=en) is read-only: it shows the results for Italy, taken from the latest snapshot approved by a person, with the Copernicus check and the Sentinel-5P NO2 layer. The date of each source is in the map footer. The full version runs the calculations and installs with Docker [on your computer](readme.md#how-to-run-it) or [on a server](readme.md#deployment): it adds other countries, the history of every run and hourly grid intensity with a personal ENTSO-E token and talking to Claude about the data, through a local MCP server. The [guide](guida.md) walks you through it.

## Read more

- [Guide](guida.md): install the full version, run the first calculation, connect Claude.
- [Technical documentation](readme.md): model, sources, Copernicus checks, limits, installation.
- [Manifesto](manifesto.md): the project's commitments.
- [Data licence](licenza-dati.md): the attribution each source requires.
- [Code on GitHub](https://github.com/agent-engineering-studio/dc-monitor) and [roadmap](https://github.com/agent-engineering-studio/dc-monitor/issues/15).

*Contains modified Copernicus Sentinel data. Sites: © OpenStreetMap contributors, ODbL. Grid intensity: Ember, CC BY 4.0, via Our World in Data.*
