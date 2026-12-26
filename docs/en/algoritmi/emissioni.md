# From power to CO₂

Once the power of the computers is known, three steps are missing: how hard they work, how much energy the rest of the building needs, and how much CO₂ the grid produces for each kilowatt-hour.

## The formula

    energy (MWh/year)    = IT power (MW) × load factor × PUE × 8760 hours
    emissions (t/year)   = energy (MWh) × grid intensity (g/kWh) / 1000

- **Load factor:** a data centre does not always run flat out. On average {{s:assumptions.load_factor.central|%}} of the installed power is assumed, with a range from {{s:assumptions.load_factor.low|%}} to {{s:assumptions.load_factor.high|%}}. The comparisons with public data are in the [details of the calculation](../riferimenti/calcolo.md#where-the-load-factor-comes-from).
- **PUE:** all the energy of the site divided by that of the computers alone. {{s:assumptions.pue.central}} is assumed. For example, a PUE of 1.5 means half a kilowatt-hour more, for cooling and equipment, for each kilowatt-hour of the computers. The range goes from {{s:assumptions.pue.low}} to {{s:assumptions.pue.high}}. If an operator has an eligible figure with its own PUE, that one is used.
- **8760** is the number of hours in a year.

If the operator has published the yearly consumption and a person has checked it, that figure is used in place of the first line, with a range of ±{{c:DECLARED.energy_range|%}}. See [Declared consumption and searches made](../dati/dati-citati.md).

## Grid intensity

It says how many grams of CO₂ are emitted on average for each kilowatt-hour. The Italian value from [Ember](../dati/ember.md) is {{s:carbon_intensity_g_kwh|2}} g/kWh. Regions differ, though, and the [ISPRA](../dati/ispra.md) factors say by how much:

    intensity of a site = Ember national value × (ISPRA for the region / ISPRA for Italy)

In Lombardy the ratio is {{s:carbon_intensity_regional.ratios.IT-25|3}}, so just below the mean. In Sardinia it is {{s:carbon_intensity_regional.ratios.IT-88|2}}, in Trentino-Alto Adige {{s:carbon_intensity_regional.ratios.IT-32|2}}. A site outside every region, and unattributed power, use the national value.

## Why three values

Each assumption has a low, a central and a high value. The low result takes them all low, the high one all high. It tests how much the result depends on the assumptions; it is not a statistical margin: it does not say how likely the true value is to lie inside.

**For one site** the range comes from density, load and PUE. The number of floors, the built share of campuses and the grid intensity have a single value instead: the real uncertainty is wider.

**For the Italian total** power is a known figure, and only load and PUE count. That is why the range of the total is narrower than that of the single sites.

**For part of the sites**, such as a region, the range is in between: the part can be worth more only if the rest of Italy is worth less, because the total does not change.

## Today's total

- Electricity: {{s:total_twh_y.central|2}} TWh a year, from {{s:total_twh_y.low|2}} to {{s:total_twh_y.high|2}}.
- Estimated emissions: **{{s:total_mtco2_y.central|2}} million tonnes of CO₂ a year**, from {{s:total_mtco2_y.low|2}} to {{s:total_mtco2_y.high|2}}.

## What is left out

The method is called *location-based*: it looks at the local grid, not at contracts. Those who buy certified renewable energy get the same value as those who do not. On-site generators, water, the construction of the building and the making of the computers are also left out.

Next to the estimate, a site's card shows the mean of its [bidding zone](../dati/entsoe.md). It is extra information and does not change the calculation.

## In the code

Functions `energy_mwh`, `emissions_tco2`, `total_energy` and `total_emissions` in [estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py); intensity in [carbon.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/carbon.py).

## Limits

- Intensity is a yearly mean: at night and in winter the grid is different.
- Load and PUE are assumptions, the same for all, where the operator has not declared its PUE.
