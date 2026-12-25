# Analysing the results

After the estimate, the program asks itself some questions. Where do emissions concentrate? Which assumption weighs most? Which values look odd? What has changed since last time?

## Where they concentrate

Estimates are summed by region, operator, kind of mapping and reliability. A site with no operator or outside every region goes under "unattributed", so the sum always adds up.

- The top {{a:concentration.top}} sites make **{{a:concentration.share|%}}** of the estimated emissions of the sites on the map.
- The first region is {{a:by_region.0.label}}, with {{a:by_region.0.sites}} sites and **{{a:by_region.0.share|%}}** of the estimated power. Region names are in Italian, as in the data.

Operator names are compared without capitals, accents and company form: "Aruba S.p.A." and "aruba spa" are the same. Many sites, though, have no operator on OpenStreetMap, so the sum by operator still says little.

## Which assumption weighs most

One assumption at a time is changed, from the low to the high value, keeping the others at the centre.

- **Load factor and PUE** move the total: the result grows in the same proportion.
- **Density, campus coverage and the power of points** do not move total power, which is fixed, and change total emissions by about 1%, because regions have different grids. They move the split among sites.
- **Without calibration** density becomes the most important assumption, and the total would be much lower.

Campus coverage is tried from {{c:ANALYSIS.campus_coverage_bounds.0|%}} to {{c:ANALYSIS.campus_coverage_bounds.1|%}}, only in this analysis.

## Values to check again

The program flags some cases to the reader. It removes no sites and corrects nothing.

- Power from geometry alone above {{c:ANALYSIS.raw_mw_max|0}} MW.
- Footprint above {{c:ANALYSIS.footprint_m2_max|0}} m²: the polygon may be a plot of land, not a building.
- Two sites less than {{c:ANALYSIS.near_sites_m|0}} m apart: they may be the same one, drawn twice.
- Missing operator.

## What has changed

Each calculation is compared with the previous one: new sites, vanished sites, sites whose estimated emissions changed by more than {{c:ANALYSIS.change_min|%}}, sites that change verification state.

There is then a second control, before publication. If the number of sites changes by more than {{c:PUBLISH.max_sites_change|%}}, if total emissions change by more than {{c:PUBLISH.max_total_change|%}} or if the satellite check disappears, the program stops until a person has read the differences.

## How many sites are missing from the map

A list of data centres known from other sources is compared with OpenStreetMap. Today the list has only {{s:coverage.known}} sites, and it is not enough to say how complete the map is. The [known sites](../dati/siti-noti.md) page explains the rules of the comparison.

## In the code

It is all calculation, with no language models: [analysis.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/analysis.py), [coverage.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/coverage.py) and, for publication, [publish.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/publish.py). Thresholds in `ANALYSIS`, `COVERAGE` and `PUBLISH`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

## Limits

- The analysis does not correct the errors of the estimate: it makes them visible.
- A site that changes a lot may depend on a correction in OpenStreetMap, not on a real change.
