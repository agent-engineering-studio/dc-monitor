# dc-monitor

[Italiano](README.md) · **English**

How much CO₂ do data centers emit? Nobody publishes it. dc-monitor maps them with open data, **estimates** their emissions with every assumption in the open, and says which data are missing and whom to ask. It starts from Italy; the method can be applied to other countries, except for now those with several grid zones, such as the United States.

[![Open the map](docs/immagini/apri-mappa-en.svg)](https://agentengineering.it/dc-monitor/?lang=en)

![Map of data centers in Italy with the estimated total and its range](docs/immagini/mappa-en.jpg)

## What it is for

To understand the order of magnitude of the emissions, see which data are missing in your area and ask those who hold them. It is meant for people who live near a data center, public administrators, journalists and researchers.

Every figure says where it comes from:

- **estimated by us**: power, consumption and CO₂ emissions, with their range;
- **measured by satellite**: vegetation on the ground and NO₂ in the air, never the data center's CO₂;
- **declared by a source**: for example a maximum power in a press release.

## What you will find

- **The map.** Every Italian data center on OpenStreetMap, with estimated emissions, range and reliability. You can choose a Region, a Province or a Municipality and share its address.
- **A site's card.** What is estimated, what the satellite measured, what a source declares, which data are missing and who can give them.
- **[The gaps](https://agentengineering.it/dc-monitor/mappa/lacune.html?lang=en).** Which data are already available, which we do not have, who holds them and a ready-made request to copy, for the whole country or for one area.
- **[How it works](https://agentengineering.it/dc-monitor/en/come-funziona/).** The sources, the algorithms and one site calculated step by step.

![A site's card: every figure says whether it is an estimate, a satellite measurement or a declaration](docs/immagini/scheda-en.jpg)

![Gaps page for Lombardy, with the missing data](docs/immagini/lacune-en.jpg)

## What these figures are not

Emissions are **estimated, never measured**. The Copernicus satellite checks whether the ground looks built and, for the largest sites, whether the air of the area changed after opening: it can refute an estimate or flag it as incomplete, not confirm it. The power of single sites is almost never public, so the value of one site is far more uncertain than the national total. Data from operators and public bodies are needed: that is what the gaps page is for.

The satellite data come from [Copernicus](https://agentengineering.it/dc-monitor/en/dati/copernicus/), the European Union's Earth observation programme: Sentinel-2 for the ground, Sentinel-5P for the air. The project is independent and the European Union has not endorsed or certified it.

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

The most useful way is to add or correct a data center on OpenStreetMap: the [Contributing](https://agentengineering.it/dc-monitor/en/contribuire/) guide explains how. An error in the data can be reported with [this form](https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml). The state of the work is in the [Roadmap](https://github.com/agent-engineering-studio/dc-monitor/issues/15), the project's commitments in the [manifesto](https://agentengineering.it/dc-monitor/mappa/manifesto-en.html).

## Licences

Code MIT. Data produced ODbL 1.0, with the attributions listed in the [data licence](LICENZA_DATI.en.md). © OpenStreetMap contributors. Contains modified Copernicus Sentinel data.
