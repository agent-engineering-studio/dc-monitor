# ISPRA: emission factors

ISPRA is the Italian Institute for Environmental Protection and Research. Every year it calculates how much CO₂ (carbon dioxide) is linked to electricity in Italy. We use two of its tables: one by region and one by generation source, such as gas or coal.

## In brief

- **Published by**: ISPRA, «Settore elettrico: emissioni di CO2 e altri impatti», 2026 edition, Rapporti 430/2026.
- **Address**: https://emissioni.sina.isprambiente.it/wp-content/uploads/2026/07/R430-2026_emissioni-CO2-settore-elettrico.pdf
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment, it is a public document.
- **Licence**: «Riproduzione autorizzata citando la fonte» (reproduction authorised with the source cited).
- **How often it changes**: one edition a year. The values used here refer to 2024.
- **Read on**: 23 December 2026.

## What it is for here

**Regional factors.** The national average from [Ember](ember.md) is the same everywhere, but regions differ. The project uses the so-called method A: national Ember intensity × ISPRA factor of the region / ISPRA factor of Italy.

So the level stays that of the most recent year, and only the difference between regions is taken from ISPRA. For Lombardy the table gives 186.1 g of CO₂ per kWh, against 192.6 for Italy: the ratio is {{s:carbon_intensity_regional.ratios.IT-25|3}}. In Noviglio, in the calculation of {{es:generated_at|data}}, the intensity used is {{es:noviglio.ci_g_kwh|1}} g/kWh.

**Factors by source.** They only serve to calculate the intensity by bidding zone from [ENTSO-E](entsoe.md). Coal counts {{c:ZONAL.factors_g_kwh.B02|1}} g/kWh, natural gas {{c:ZONAL.factors_g_kwh.B04|1}}, oil products {{c:ZONAL.factors_g_kwh.B06|1}}, biomass {{c:ZONAL.factors_g_kwh.B01|1}}.

## How to get it

1. Open the PDF at the address above. No key is needed.
2. The regional factors are in table 2.3, column «Consumi elettrici» with imports shared out, the one ISPRA indicates as more realistic. The project already keeps them in [data_reference/regional_ci_IT.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/regional_ci_IT.csv).
3. The factors by source are in table 1.8. The project keeps them in [pipeline/config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).
4. Run the pipeline:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

5. In `summary_IT.json` the block `carbon_intensity_regional` reports the method and the ratios used. Each site has its own intensity.

When a new edition comes out, a person updates the CSV file and the year in `REGIONAL_CI` by hand. Once a year the worker checks whether the file is behind, but does not change it.

## How the project uses it

The module is [pipeline/carbon.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/carbon.py).

- The CSV file has three fields: `region_code` (international code of the region, for example `IT-25`), `region` and `g_co2_kwh`.
- The `IT` row is the national reference.
- The region of each site is found with the [boundaries](confini.md).
- A site outside every region keeps the national Ember average.
- Power that cannot be assigned to a site uses the national average.

## If it is missing

- If the file `regional_ci_IT.csv` is absent, or the regional boundaries are missing, all sites use the national average. The summary reports it with `performed` set to false.
- Today the regional file exists only for Italy. Other countries always use the national average.

## Limits

- For exchanges between regions ISPRA uses a model it calls «concettuale semplificato» (simplified conceptual).
- Values change a lot from one year to the next: Lazio went from 330.9 g/kWh in 2023 to 174.2 in 2024.
- In regions with a lot of hydropower the factor is very low.
- It is a yearly value, not an hourly one.
- The ratio is from 2024, the national level from the most recent Ember year: we assume that differences between regions stay similar.
