# The project

[Italiano](../wiki.md) · **English**

How much do Italian data centres pollute? dc-monitor **estimates** it, site by site, with public data and a calculation anyone can redo.

[Open the map](https://agentengineering.it/dc-monitor/?lang=en){ .md-button .md-button--primary } [How it works](come-funziona.md){ .md-button }

## What it is for

Data centres use a lot of electricity, and for the Italian sites we found no public data on how much CO₂ that causes, site by site. Without data one can only alarm or reassure. This project helps to:

- **understand** the order of magnitude, with an open calculation and its uncertainty;
- **see** what is missing in your municipality or region;
- **ask** those who hold the data, with the law to cite and a ready-made text.

It is useful to people who live near a data centre, to public administrators, to journalists and researchers.

## Estimated, measured, declared

On every site's card a label says where the data come from:

- **Our estimate**: power, consumption and CO₂ emissions. It is a calculation, with its range. We found no measurements of the emissions of single sites.
- **Measured by satellite**: the vegetation on the ground and nitrogen dioxide (NO₂) in the air. Never the data centre's CO₂.
- **Declared by a source**: for example the maximum power written in a press release, with the link.
- **Public data**: floor area from OpenStreetMap, grid intensity from Ember and ISPRA.

## Today's figures

- **{{s:sites}} sites** found on OpenStreetMap in Italy.
- **{{s:total_mtco2_y.central|2}} million tonnes of CO₂ a year**, estimated. The range goes from {{s:total_mtco2_y.low|2}} to {{s:total_mtco2_y.high|2}}.
- **{{s:total_twh_y.central|1}} TWh of electricity a year**, estimated. The range goes from {{s:total_twh_y.low|1}} to {{s:total_twh_y.high|1}}.

Data computed on {{s:generated_at|data}}.

## An estimate, not a measurement

Most of a data centre's emissions come from the electricity it uses. They are released at the power plants that feed the grid, not at the building, and no satellite can see them above the site. So the main figure is an estimate:

    emissions = IT power × load factor × PUE × 8760 hours × grid carbon intensity

Every figure comes with its range and its reliability label.

The European Copernicus satellites check two inputs of the calculation: whether there really is a building on the ground, and whether the air around it changed after opening, a comparison possible for only a few sites. They can contradict an estimate or flag it as incomplete, not confirm its value.

The satellite data come from Copernicus, the European Union's Earth observation programme: "Contains modified Copernicus Sentinel data". This project is independent: the European Union has not endorsed or certified it. See [Copernicus](dati/copernicus.md).

## Where to start

- **Want to understand the figures?** [How it works](come-funziona.md) explains the path from the data to the site, with a diagram.
- **Want to redo a calculation by hand?** [One site, step by step](algoritmi/esempio.md) shows every step on a real case.
- **Want to know where the data come from?** Each of [the sources](dati/index.md) has its own page: address, licence, role in the calculation.
- **Want to download the data?** [The data files](dati/file.md) explains every field. Technical words are in the [glossary](glossario.md).
- **Want to compute everything yourself?** The [guide](guida.md) walks you through installation. The [keys](dati/chiavi.md) you need are free.
- **Want to see only your area?** On the [map](https://agentengineering.it/dc-monitor/?lang=en) choose Region, Province or Municipality: total and list change, and the address can be shared.
- **Want to know what is missing in your area?** The [Gaps](https://agentengineering.it/dc-monitor/mappa/lacune.html?lang=en) page says whom to ask for the data and prepares the text of the request.
- **Want to help?** The [Contributing](contribuire.md) page explains how to add a data center or report a source.
- **Want every detail?** See the [technical documentation](riferimenti/calcolo.md) and the [methodology](https://agentengineering.it/dc-monitor/mappa/methodology.html) page.

The code is open source under the MIT licence, [on GitHub](https://github.com/agent-engineering-studio/dc-monitor). The data it produces are under [ODbL 1.0](licenza-dati.md). The project's commitments are in the [manifesto](https://agentengineering.it/dc-monitor/mappa/manifesto-en.html).

*Contains modified Copernicus Sentinel data. Sites: © OpenStreetMap contributors, ODbL. Grid intensity: Ember, CC BY 4.0, via Our World in Data.*
