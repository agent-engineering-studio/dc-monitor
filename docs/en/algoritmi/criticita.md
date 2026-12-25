# Critical issues

The map can colour the sites by **critical issues**. It is not a ranking of who pollutes most: it is a list of places where data are missing or where it is worth looking more closely.

## The five signals

They are in order of priority: the first one present gives the site its colour, the card lists them all.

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

## What to do with them

Each signal points to the [Open data](https://agentengineering.it/dc-monitor/mappa/open-data.html#criticita) page, which says who holds the missing data and how to ask for them. The signals do not change the estimate.

## In the code

Functions `signals`, `air_mean` and `assess` in [criticality.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/criticality.py); thresholds in `CRITICALITY`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

## Limits

- No signal is not a certificate: it means that none of these five conditions turned out true with the data available.
- Few generators are drawn on OpenStreetMap. Combustion may be there and not show up.
- Without Copernicus credentials the air signal is missing.
