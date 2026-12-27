# Glossary

The words that come up across the site, briefly explained. Each entry also says what it means here, because some are used in a narrower sense than usual.

## Electricity

- **IT power, in MW.** The electrical power installed for the computers alone: the most they can draw. It leaves out cooling and other equipment. On average only part of it is used: see the load factor.
- **Energy, in MWh or TWh.** Power used over time: 1 MW for one hour makes 1 MWh. One TWh is a million MWh.
- **Load factor.** The share of IT power used on average over the year. Here it is an assumption: {{s:assumptions.load_factor.central}}, with a range from {{s:assumptions.load_factor.low}} to {{s:assumptions.load_factor.high}}.
- **PUE.** All the energy of the site divided by the energy of the computers alone. With {{s:assumptions.pue.central}}, the central value assumed here (range from {{s:assumptions.pue.low}} to {{s:assumptions.pue.high}}), the part above 1 is cooling and other equipment. The closer to 1, the less energy is needed beyond the computers.
- **On-site generation.** Electricity produced on the spot, by panels, turbines or generator sets. The generators' direct emissions are not in the estimate.
- **Bidding zone.** One of the parts the Italian power grid is divided into, each with its own price. Here it only shows how much the electricity produced changes from place to place.

## Emissions

- **CO₂ and tonnes per year.** The carbon dioxide attributed to the electricity used in one year. Mt means millions of tonnes.
- **Carbon intensity of the grid, in g/kWh.** The grams of CO₂ for every kilowatt-hour produced. It is low where there is plenty of renewable or nuclear energy, high where coal and gas are burned. For Italy the national value used is {{s:carbon_intensity_g_kwh|0}} g/kWh, then corrected by region.
- **Scope 2.** In emissions accounting, those due to purchased electricity. They are the only ones estimated here. Direct emissions of the site (Scope 1) and those of construction and supplies (Scope 3) are left out.
- **Location-based.** The calculation uses the electricity actually in that grid, even if the operator bought renewable energy certificates. The calculation that looks at contracts is called market-based.

## How to read an estimate

- **Estimate.** A number calculated from declared assumptions, not measured.
- **Range.** The low and high values around the central one, obtained by changing the assumptions together. It is not a statistical margin of error: the true value may fall outside it.
- **Reliability.** How much is known about the shape of the site. Medium: the building outline is there. Low: only the land. Very low: only a point. It is high only if the operator has declared the installed power.
- **Footprint.** The area of the outline drawn on the map, in square metres.
- **Power density.** The kW of IT power assumed for every square metre. It is the assumption that turns an area into a power.
- **Calibration and factor k.** The step that brings the sum of the sites to the known national total. Factor k is the multiplier: today {{s:calibration_factor_k|2}}.
- **Unattributed power.** The part of the national total not assigned to any site, because a documented maximum prevents it or because the site was not yet in service. Today it is {{s:unattributed_it_mw|1}} MW.
- **Declared power.** A value published by the operator or in an official document, with its source quoted. A target or an announced minimum does not limit the estimate.
- **Scenario.** A "what if?" test on a single site. It does not change the estimate.

## What the satellite sees

- **Copernicus.** The European Earth observation programme. Its satellites are called Sentinel and the data are free.
- **Sentinel-2.** It photographs the ground, with detail down to 10 metres. It is used to see whether the ground looks built.
- **NDVI.** An index from −1 to 1 that says how much vegetation there is. From {{s:verification.rules.ndvi_vegetated|2}} up it is read here as vegetated land, up to {{s:verification.rules.ndvi_built|2}} as built or bare ground.
- **Sentinel-5P.** It observes gases in the air, with pixels a few kilometres wide. Too large to single out one building.
- **NO₂, nitrogen dioxide.** A gas produced by combustion: traffic, heating, industry. It is not CO₂ and does not say how much of it a data center emits.
- **µmol/m².** Micromoles per square metre: how much NO₂ is above one square metre, from the ground up to about ten kilometres (the troposphere). It cannot be compared with legal limits, which concern the air people breathe.
- **Check status.** The outcome of the checks. Consistent: the ground looks built and no successful check contradicts it; often NO₂ could not be compared. Refuted: there is vegetation where the site should be. Underestimated: NO₂ increased after opening. Not checkable: the check cannot be done. None of these confirms the estimated tonnes.
- **Critical issue.** A signal that says where a figure is missing or where a closer look is worthwhile. It is not a ranking of polluters.

## Data and licences

- **OpenStreetMap.** The free map of the world, drawn by volunteers. The sites come from here: what is missing there is missing here too.
- **Overpass.** The service used to query OpenStreetMap data.
- **ODbL.** The licence of the data produced. They can be reused citing the source, and whoever publishes a derived database must use the same licence.
- **Snapshot.** The data published on the site, fixed at the date of the calculation. Today's is of {{s:generated_at|data}}.
- **Gap.** A figure the estimate needs and that we have not found in a usable public source. The [What's missing](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=en) page says who holds it.
- **GeoJSON.** A text format for data with a position. Mapping programs such as QGIS open it.
