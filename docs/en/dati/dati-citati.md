# Cited consumption, operators and openings

Some figures missing on OpenStreetMap are already public elsewhere: on a page of the operator, in a press release, in a newspaper. The project collects them by hand, with the sentence copied word for word, and puts them next to the site.

## In brief

- **Published by**: the individual operators and newspapers. The project collects them in three files.
- **Address**: [consumption](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/declared_energy.csv), [operators and openings](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/site_facts.csv), [searches made](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/source_searches.csv).
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment.
- **Licence**: cited figures, each with its source.
- **How often it changes**: when a person adds or corrects a row. Operators publish consumption once a year, by 15 May.
- **Read on**: 25 December 2026.

## What it is for here

It keeps us from calling "missing" a figure that can already be read.

- **Consumption**: whoever runs a data centre with at least 500 kW of computer power must publish its data every year, under article 16 of Italian Decree-Law 131/2024. So far we have found only one, CINECA's: 17,631 MWh in 2024 in Casalecchio di Reno. It takes the place of the calculated energy, with a range of ±{{c:DECLARED.energy_range|%}}. Emissions remain an estimate, because they depend on the grid intensity.
- **Operator**: only where OpenStreetMap has none.
- **Opening**: the month the centre went into service.
- **Searches made**: where we looked and what we found. "Not found" does not mean the figure is not there.

## How to get it

1. Find a public source with an https address. Commercial directories are not accepted.
2. Copy the sentence word for word and note the read date.
3. Add the row to the right file with a pull request.

## How the project uses it

The modules are [pipeline/declared.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/declared.py), [pipeline/site_facts.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/site_facts.py) and [pipeline/searches.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/searches.py). Each site gets the fields `declared_energy`, `operator_cited` and `opening_cited`, described in [The files to download](file.md).

A consumption is **eligible** only if its year is that of the scenario or the one before, if it covers the same perimeter as the site and if a person has checked it. It then replaces the calculated energy of the site; power and confidence do not change.

## If it is missing

The field is not there and the estimate stays as it was. A row of operators, openings or searches without a source or with a wrong field stops the calculation. An incomplete consumption stays excluded, with the reason.

## Limits

- CINECA's point on the map is called "Leonardo", which is in Bologna instead. The maintainer decided that it marks the centre in Casalecchio, where it is drawn. The figure leaves one room out.
- A source may talk about the whole campus, or about a building other than the one drawn: that is why consumption goes through a check.
- The best way to fix a missing operator is still to write it on OpenStreetMap.
