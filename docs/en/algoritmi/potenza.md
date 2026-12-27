# From the map to power

How much power do the computers of a data centre have? Almost nobody publishes it. The map, though, says how big the building is, and that is where we start.

## The idea

More floor area, more computers, more power. The calculation uses a **density**: how many kilowatts of computers fit in one square metre. It is an assumption with three values, low, central and high, because density varies a lot from one data centre to another.

The power found here is only a starting point: it says how much a site weighs compared with the others. The right level comes with [calibration](calibrazione.md).

## The three cases

**Building.** The outline is known, and sometimes the number of floors.

    floor area = footprint × floors
    power      = floor area × density

If OpenStreetMap does not say how many floors there are, {{s:assumptions.default_levels|0}} is counted.

**Outline larger than the data centre.** Sometimes the map shows a whole complex, and the data centre is only part of it. If a source gives its area and a person has approved it, the calculation uses that. The site card shows both measures.

**Campus.** Only the land is mapped, not the buildings. {{s:assumptions.campus_coverage|%}} of it is assumed to be built.

    floor area = land × {{s:assumptions.campus_coverage}}
    power      = floor area × density

**Point.** The site is a mark on the map, with no size. Unless a source states the installed power, it gets a value that is the same for all: {{s:assumptions.point_mw.low}}, {{s:assumptions.point_mw.central}} or {{s:assumptions.point_mw.high}} MW.

The assumed density is {{s:assumptions.density_kw_m2.low}}, {{s:assumptions.density_kw_m2.central}} or {{s:assumptions.density_kw_m2.high}} kW per m².

## Duplicates go first

The same data centre can appear more than once on the map. Before the calculation:

1. a point inside a polygon is removed: it is the same site;
2. a campus that contains data centre buildings gives way to the buildings;
3. a building inside another building is removed.

## How the area is measured

Coordinates are degrees, not metres. They are projected onto a local plane, around the centre of the site, and the area is computed from the outline with Gauss's formula. Inner courtyards are subtracted. At the scale of a building the projection error is negligible.

## What today's data give

Geometry alone gives {{s:raw_it_mw_from_geometry|1}} MW for {{s:sites}} sites. The known national total is {{s:national_it_mw_reference|0}} MW. The gap may have at least two causes, which the data cannot tell apart: data centres missing from the map, and assumed densities that are too low.

## In the code

Function `raw_power_mw` in [estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py); reading, areas and duplicates in [osm.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/osm.py); assumptions in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py), class `Assumptions`.

## Limits

- A room of old servers and one for artificial intelligence can have very different densities.
- The number of floors counts as much as the footprint, and it is often missing.
- A building may also hold offices or warehouses: the calculation does not know.
