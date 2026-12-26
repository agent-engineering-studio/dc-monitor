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

### On a Mac, with Colima and Claude

It is the same application that runs on a server: map, database, worker and MCP server. It lives in a virtual machine on the external disk and is turned on only when needed. The first time, follow [Mac with Colima and an external disk](https://agentengineering.it/dc-monitor/en/guida/#mac-with-colima-and-an-external-disk-optional): you install Colima and set `DATA_ROOT` and `DC_MONITOR_COLIMA=1` in `.env`.

1. **Turn it on**, with the disk connected, from the project folder. The image is built from the code you have in the folder:

        make mac-start
        make mac-status    # web, db, proxy, worker and mcp must be "Up"
        make smoke         # page and API respond

2. **Open the map** on http://127.0.0.1:8000. On https://localhost you go through the proxy, as on a server: the certificate is local and the browser warns you.

3. **Recalculate**, if you want new data or have changed the estimate code. With the Copernicus verification it can take twenty minutes or more. A report already approved goes back to draft:

        make job KIND=paese COUNTRY=IT
        make site-status COUNTRY=IT    # "pronto" (ready) when finished; then reload the page

4. **Connect Claude Code**, once only, with the application on:

        claude mcp add --transport http --scope user dc-monitor http://127.0.0.1:8765/mcp
        claude mcp get dc-monitor

    Then open a new session with `claude` and type `/mcp` to see whether `dc-monitor` is connected. Try "How much do Italian data centres emit, and with what range?" or "Which sites have a declared power, and from which source?". Claude reads and proposes, but approves nothing. For Claude Desktop see the [guide](https://agentengineering.it/dc-monitor/en/guida/#claude-desktop).

5. **Turn it off**, always before ejecting the disk. Data and database remain:

        make mac-stop

If something does not start, `make logs` shows the logs. If dc-monitor is on a server, Claude connects in the same way through an [SSH tunnel](https://agentengineering.it/dc-monitor/en/guida/#5-if-dc-monitor-runs-on-a-server).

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
