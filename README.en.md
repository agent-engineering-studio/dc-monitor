# dc-monitor

[Italiano](README.md) · **English**

How much CO₂ do data centers emit? Nobody publishes it. dc-monitor maps them with open data, **estimates** their emissions with every assumption in the open, and says which data are missing and whom to ask. It starts from Italy; the method can be applied to other countries, except for now those with several grid zones, such as the United States.

[![Open the map](docs/immagini/apri-mappa-en.svg)](https://agentengineering.it/dc-monitor/?lang=en)

![Map of data centers in Italy with the estimated total and its range](docs/immagini/mappa-en.jpg)

## What you will find

- **The map.** Every Italian data center on OpenStreetMap, with estimated emissions, range and reliability. You can choose a Region, a Province or a Municipality and share its address.
- **A site's card.** What is estimated, what the satellite saw, what is not known and who can tell.
- **[The gaps](https://agentengineering.it/dc-monitor/mappa/lacune.html?lang=en).** Region by region and municipality by municipality: which data are missing, who holds them, which law applies and a ready-made request to copy.
- **[How it works](https://agentengineering.it/dc-monitor/en/come-funziona/).** The sources, the algorithms and one site calculated step by step.

![A site's card: estimated, seen by the satellite, not known, who can tell](docs/immagini/scheda-en.jpg)

![Gaps page for Lombardy, with the missing data](docs/immagini/lacune-en.jpg)

## What these figures are not

Emissions are **estimated, never measured**. The Copernicus satellite checks whether the ground looks built and, for the largest sites, whether the air of the area changed after opening: it can refute an estimate or flag it as incomplete, not confirm it. The power of single sites is almost never public, so the value of one site is far more uncertain than the national total. Data from operators and public bodies are needed: that is what the gaps page is for.

## Try it on your computer

You need Docker. In a few minutes you have the map with data you calculated yourself:

    cp .env.example .env    # choose at least DC_MONITOR_DB_PASSWORD
    make run                # the map is on http://127.0.0.1:8000

The [guide](https://agentengineering.it/dc-monitor/en/guida/) walks you through it, including the free keys and the connection to Claude.

## Documentation

- [The calculation in detail](https://agentengineering.it/dc-monitor/en/riferimenti/calcolo/): sources, formulas, assumptions, limits.
- [Checks, critical issues and tests](https://agentengineering.it/dc-monitor/en/riferimenti/verifica/): what the satellite checks and what has been tried.
- [Installation and operation](https://agentengineering.it/dc-monitor/en/riferimenti/installazione/): commands, keys, server, geographic area.
- [Archive, jobs, reports and publishing](https://agentengineering.it/dc-monitor/en/riferimenti/servizi/): database, worker, MCP server, site.
- [Interface](https://agentengineering.it/dc-monitor/en/riferimenti/interfaccia/) and [licences and code checks](https://agentengineering.it/dc-monitor/en/riferimenti/progetto/).

The texts live in `docs/`, the numeric assumptions in `pipeline/config.py`.

## Take part

The most useful way is to add or correct a data center on OpenStreetMap: the [Open data](https://agentengineering.it/dc-monitor/mappa/open-data.html) page explains how. An error in the data can be reported with [this form](https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml). The state of the work is in the [Roadmap](https://github.com/agent-engineering-studio/dc-monitor/issues/15), the project's commitments in the [manifesto](MANIFESTO.en.md).

## Licences

Code MIT. Data produced ODbL 1.0, with the attributions listed in the [data licence](LICENZA_DATI.en.md). © OpenStreetMap contributors. Contains modified Copernicus Sentinel data.
