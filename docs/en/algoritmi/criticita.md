# Critical issues

The card of each site lists its **critical issues**, and the list of sites can be filtered by each. It is not a ranking of who pollutes most: it is a list of places where data are missing or where it is worth looking more closely.

## The five signals

They are in order of priority: the card lists them all this way. On the map, with "Air of the area", the colour depends on just one: «air already loaded».

1. **Underestimated.** NO₂ around the site rose after opening: there may be combustion on site. Today: {{s:criticality.by_signal.sottostimato}}.
2. **Refuted.** Where the map shows a data centre there is still vegetated land. Today: {{s:criticality.by_signal.smentito}}.
3. **Combustion without a check.** There are combustion generators on the map, or the estimated power reaches {{s:criticality.thresholds.no2_min_it_mw}} MW, and no NO₂ comparison succeeded. Today: {{s:criticality.by_signal.combustione}}.
4. **Air already loaded.** The air of the area already has a lot of NO₂, whatever the cause. Today: {{s:criticality.by_signal.aria}}.
5. **Blind spot.** The satellite cannot check the site, because it is a point with no size or because it is small with a lot of estimated power. Today: {{s:criticality.by_signal.cieco}}.

The sites with no signal are {{s:criticality.none}}. A site can have more than one.

## How loaded air is computed

The territory is divided into cells of {{c:CRITICALITY.air_cell_deg}} degrees, about 11 × 8 km. For the cell of each site the mean of Sentinel-5P NO₂ over the last {{s:criticality.thresholds.air_months}} full months is taken. At least {{c:CRITICALITY.air_min_months}} usable months are needed. The signal turns on from {{s:criticality.thresholds.air_loaded_umol_m2|0}} µmol/m².

That threshold is not a legal limit: it is a choice made by looking at the Italian sites, to highlight the areas with the most loaded air. It says what the air of the area is like, not how much NO₂ the data centre produces.

## When a small site is a blind spot

A point always is. A footprint below {{s:verification.rules.min_footprint_m2|0}} m² is one only if the estimated power reaches {{s:criticality.thresholds.blind_min_mw|0}} MW. If instead the check is missing because of clouds or a service that is down, it is not a blind spot: the card gives the reason.

## How to close each signal

The [What's missing](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=en) page says who holds the data. The [Contributing](../contribuire.md) guide explains how to correct the map and report a source.

<a id="gap-sottostimato"></a>

### Underestimated

A data center powered by the grid produces no NO₂ on site; backup generators and cogeneration do, and the estimate does not count them. For that site it is therefore probably too low, but the signal does not say by how much.

- **What is missing:** thermal input, fuel and operating hours of the plants.
- **Who has it:** the authority that authorises emissions into the air ([Legislative Decree 152/2006, art. 269](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2006-04-03;152~art269)). For plants from 1 to 50 MW thermal ([Directive (EU) 2015/2193](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32015L2193)) the law provides for a public register ([Legislative Decree 152/2006, art. 273-bis](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2006-04-03;152~art273bis)).
- **What you can do:** ask for the register, or draw the generators you see.

<a id="gap-smentito"></a>

### Refuted

It can be an error on the map, a project not yet built or a building drawn in the wrong place. The site gets no power in the estimate.

- **What is missing:** knowing whether the site exists, is under construction or is only a project.
- **Who has it:** the municipality, with the building permits. For the largest projects, the State or the Region with the environmental assessment.
- **What you can do:** if you know the place, correct OpenStreetMap.

<a id="gap-combustione"></a>

### Unchecked combustion

Usually the opening date is missing: without it there is no before and after to compare. Or the site opened too recently.

- **What is missing:** the date of entry into operation and the generators' data.
- **Who has it:** the operator, which must already publish the date if the site has at least 500 kW of IT power, with the exceptions below ([Decree-Law 131/2024, art. 16](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legge:2024-09-16;131~art16)). For the generators, the authority that authorises them.
- **What you can do:** report a public document with the opening date.

<a id="gap-aria"></a>

### Air already loaded

It is about the area: traffic, industry and heating weigh far more. It matters because a generator that starts there adds to air with less headroom.

- **What is missing:** ground-level NO₂, which the satellite does not see on its own, and how much comes from each source.
- **Who has it:** the regional or provincial environment agency, with its stations ([Legislative Decree 229/2026](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2026-11-11;229), in force from 29 December 2026). The sources are in the inventories of ISPRA and the Regions.
- **What you can do:** compare the card with the nearest station.

<a id="gap-cieco"></a>

### Blind spot

It is the easiest gap to close.

- **What is missing:** the outline of the building and the installed IT power.
- **Who has it:** the outline is visible on aerial imagery. Power and floor area must be published by the operator, from 500 kW up, with the same exceptions.
- **What you can do:** draw the building on OpenStreetMap. At the next calculation the satellite checks it, if it is large enough.

The operators' duty to publish comes from [Directive (EU) 2023/1791](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32023L1791). Data covered by trade secrets and centres for defence and civil protection are excluded. According to the [Ministry's guidance](https://mase.gov.it/sites/default/files/Archivio_Energia/Efficienza_Energetica/faq_datacenter.pdf), the data go on the operator's website.

The signals do not change the estimate. Laws read on 23 and 25 December 2026.

## In the code

Functions `signals`, `air_mean` and `assess` in [criticality.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/criticality.py); thresholds in `CRITICALITY`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

## Limits

- No signal is not a certificate: it means that none of these five conditions turned out true with the data available.
- Few generators are drawn on OpenStreetMap. Combustion may be there and not show up.
- Without Copernicus credentials the air signal is missing.
