# Declared consumption and searches made

Some operators publish how much energy their data centers use. The project collects these figures by hand, with the sentence copied word for word, and also notes where it looked without finding them. Operators and openings are in [Known sites](siti-noti.md).

## In brief

- **Published by**: the individual operators. The project collects them in two files.
- **Address**: [consumption](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/declared_energy.csv), [searches made](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/source_searches.csv).
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment.
- **Licence**: cited figures, each with its source.
- **How often it changes**: when a person adds or corrects a row. Operators publish consumption once a year, by 15 May.
- **Read on**: 25 December 2026.

## What it is for here

It keeps us from calling "missing" a figure that can already be read.

- **Consumption**: whoever runs a data centre with at least 500 kW of computer power must publish its data every year, under article 16 of Italian Decree-Law 131/2024. So far we use only one, CINECA's: 15,725 MWh in 2025 in Casalecchio di Reno. It takes the place of the calculated energy, with a range of ±{{c:DECLARED.energy_range|%}}. Emissions remain an estimate, because they depend on the grid intensity.
- **Searches made**: where we looked and what we found. "Not found" does not mean the figure is not there.

## How to get it

1. Find a public source with an https address. Commercial directories are not accepted.
2. Copy the sentence word for word and note the read date.
3. Add the row to the right file with a pull request.

## How the project uses it

The modules are [pipeline/declared.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/declared.py) and [pipeline/searches.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/searches.py). A site with a declared consumption gets the field `declared_energy`, described in [The files to download](file.md).

A consumption is **eligible** only if its year is that of the scenario or the one before, if it covers the same perimeter as the site and if a person has checked it. It then replaces the calculated energy of the site; power and confidence do not change.

## If it is missing

The field is not there and the estimate stays as it was. A row of searches without a source or with a wrong field stops the calculation. An incomplete consumption stays excluded, with the reason.

## Limits

- CINECA's point on the map is called "Leonardo", which is in Bologna instead. The maintainer decided that it marks the centre in Casalecchio, where it is drawn. For 2024 the source left one room out; for 2025 it does not say whether it is included.
- A source may talk about the whole campus, or about a building other than the one drawn: that is why consumption goes through a check.
