# One site, step by step

Let us redo the calculation for a real site: the **Noviglio** data centre, near Milan. It is the largest on the map and one of the most uncertain, so it shows both the method and its limits. All you need is a calculator.

The figures are those of the calculation of {{es:generated_at|data}}, kept fixed so that the steps always add up. The map may already show newer ones.

## 1. What the map says

OpenStreetMap draws its land, not the buildings: for the program it is a campus. The area is {{es:noviglio.footprint_m2|0}} m².

## 2. From area to power

{{es:s.assumptions.campus_coverage|%}} of the land is assumed to be built, with {{es:s.assumptions.density_kw_m2.central}} kW of computers per m².

    {{es:noviglio.footprint_m2|0}} m² × {{es:s.assumptions.campus_coverage}} × {{es:s.assumptions.density_kw_m2.central}} kW/m² / 1000 = {{es:noviglio.calibration.geometry_mw|1}} MW

## 3. Calibration

The sum of all sites must come to {{es:s.national_it_mw_reference|0}} MW. The factor is the same for all.

    {{es:noviglio.calibration.geometry_mw|1}} MW × {{es:noviglio.calibration.factor|3}} = {{es:noviglio.it_mw.central|1}} MW

In 2022 the operator announced a target of "48MW+". It is a minimum and it is about the future, so it neither replaces the estimate nor limits it. The rules are on the [calibration](calibrazione.md) page.

## 4. One year of electricity

    {{es:noviglio.it_mw.central|1}} MW × {{es:s.assumptions.load_factor.central}} (load) × {{es:s.assumptions.pue.central}} (PUE) × 8760 hours = {{es:noviglio.mwh_y.central|0}} MWh

## 5. The CO₂

The site is in Lombardy. The intensity is the national one, adjusted for the region:

    {{es:s.carbon_intensity_g_kwh|2}} × {{es:s.ratio_lombardia|4}} = {{es:noviglio.ci_g_kwh|1}} g/kWh

    {{es:noviglio.mwh_y.central|0}} MWh × {{es:noviglio.ci_g_kwh|1}} g/kWh / 1000 = {{es:noviglio.tco2_y.central|0}} t of CO₂ a year

The products may differ slightly in the last digits, because the program rounds only at the end.

## 6. The range

With density, load and PUE all low or all high the result is:

- **Power:** from {{es:noviglio.it_mw.low|1}} to {{es:noviglio.it_mw.high|1}} MW.
- **Estimated emissions:** from {{es:noviglio.tco2_y.low|0}} to {{es:noviglio.tco2_y.high|0}} tonnes a year.

The range is huge, and it does not cover everything: the built share of the land stays fixed at {{es:s.assumptions.campus_coverage|%}}. That is why the reliability is **low**. There is also a mismatch in time: the site opened in 2026, while the national total being split is from the end of 2025. This is the case covered by the rule on [sites not yet in service](calibrazione.md#sites-not-yet-in-service), which takes a site out of the estimate once a person approves the source. The calculation above shows the method, without that rule. The central value should not be read as "Noviglio emits this much": it is the share it gets under these assumptions.

## 7. The satellite

- **Building.** The recent vegetation index is {{es:noviglio.verification.building.ndvi_recent|2}}, below the threshold of {{es:s.rules.ndvi_built|2}}. The vegetation has been gone since {{es:noviglio.verification.building.built_since|mese}}: before that there was a field.
- **Air.** The data centre opened in September 2026. The comparison needs {{es:s.rules.no2_after_gap_months}} months of start-up and at least {{es:s.rules.min_months}} more of observations: until then this check cannot be made.

The state is **consistent**, "building seen" on the map: the satellite found no contradiction. It says nothing about the tonnes.

## 8. What if it were 48 MW?

It is a scenario, kept out of the estimate. If the site had {{es:noviglio.sensitivity.it_mw|0}} MW, with a range from {{es:noviglio.sensitivity.scenario_it_mw.low|0}} to {{es:noviglio.sensitivity.scenario_it_mw.high|0}}, another {{es:noviglio.sensitivity.moved_mw|1}} would move to unattributed power and its estimated emissions would be {{es:noviglio.sensitivity.scenario_tco2_y.central|0}} tonnes a year, from {{es:noviglio.sensitivity.scenario_tco2_y.low|0}} to {{es:noviglio.sensitivity.scenario_tco2_y.high|0}}. National power would stay the same.

## What it teaches

The missing figure is the installed power, with its date. With that number, published by the operator, the range of the power would shrink to ±{{c:DECLARED.range|%}}. That of the emissions would stay wide until the PUE and the load, or the energy used, are known too. The [What's missing](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=en) page explains that the law already requires its publication.

You can open [the Noviglio card on the map](https://agentengineering.it/dc-monitor/?lang=en#paese=IT&sito=way/945724439) and read what is known about it today.
