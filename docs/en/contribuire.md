# Contributing

You do not need to write code. The most useful thing is to draw a data center on OpenStreetMap: it comes in here at the next calculation and stays available to everyone.

## Adding a data center on OpenStreetMap

You need a free account and about ten minutes.

1. [Create an account](https://www.openstreetmap.org/user/new) on openstreetmap.org.
2. Find the place and press **Edit**: the editor opens in the browser. The first time it offers a short walkthrough.
3. If the building is already drawn, select it. Otherwise draw the outline of the roof on the editor's aerial imagery.
4. Add the tag. For a building: `building=data_center`. For the perimeter of a campus: `landuse=industrial` and `industrial=data_centre`. In both cases `telecom=data_center` works too.
5. Add `building:levels`, the number of floors, and `name` and `operator` if you know them. The estimate multiplies the floor area by the floors.
6. If you see a backup generator, draw it with `power=generator` and `generator:source`, for example `diesel` or `gas`.
7. Save and write what you did, for example "Added data center from aerial imagery".

Two rules: do not copy from Google Maps or other protected maps, and do not invent. Write the operator's name only if it is shown on site or in a public document. The full rules are on the [OpenStreetMap wiki](https://wiki.openstreetmap.org/wiki/Tag:telecom%3Ddata_center).

## Completing a site already on the map

The [What's missing](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=en) page lists what is missing on OpenStreetMap for each site, with a link to the editor. If the site is only a point and the building is already drawn, check that it really is the one, move the tags to the building and remove the point. Completed items disappear with the following month's update.

## Correcting an error

- **The place is not a data center?** Remove the tag on OpenStreetMap.
- **Is it still a building site?** Use `building=construction` with `construction=data_center`.
- **Is it this site's error?** [Report it here](https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml).

## Reporting a source

Look for a public document in which the operator declares a site's installed IT power, annual consumption or opening date. Then [report it](https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml) with the address and the exact sentence. A figure enters the estimate only after a person has checked it: the rules are in [Declared power](dati/potenze-dichiarate.md).

## Asking for a figure

The [What's missing](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=en) page says who holds each figure and which law concerns it. If you ask for a figure, tell us how it went: even a refusal is useful information. A body that wants to publish its own data can start from the [open data register](dati/registro.md).

The page does not write to the European Commission. You can do so under [Regulation (EC) 1049/2001](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32001R1049), without giving a reason. The data of single sites in the European database are however confidential under [Delegated Regulation (EU) 2024/1364](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32024R1364): today only the [totals per State](https://energy.ec.europa.eu/topics/energy-efficiency/energy-efficiency-targets-directive-and-rules/energy-efficiency-directive/energy-performance-data-centres_en) are public.

Two requests hold for the whole country:

- **To the European Commission:** publish power and consumption by site, or at least by region.
- **To the Ministry of the Environment:** gather the registers of combustion plants into a single national file.

Laws read on 23 December 2026.

## What useful data look like

- **Identity:** a stable code for the site, its location and the operator.
- **Installed IT power:** in kW, with the date and the perimeter, that is a building, a phase or the whole campus.
- **Annual consumption:** in kWh, read at the meter, with the PUE.
- **Renewable energy:** the share and how it is obtained.
- **Generators:** power, fuel and operating hours.
- **Format:** a CSV or JSON file, with an open licence, at a stable address, updated every year.

## Improving the code

The code is open source, under the MIT licence, [on GitHub](https://github.com/agent-engineering-studio/dc-monitor). To try it, start from the [guide](guida.md).
