# National IT power

How much computing power is there in all Italian data centres together? The project uses a single number: {{s:national_it_mw_reference|0}} MW (megawatts) of installed IT power, from the Data Center Observatory of the Politecnico di Milano. IT power is the power of the servers, without cooling and other equipment.

## In brief

- **Published by**: Data Center Observatory of the Politecnico di Milano (Osservatorio Data Center).
- **Address**: https://www.osservatori.net/
- **Registration**: the project does not access the site automatically. The value is copied by hand.
- **Key**: none.
- **Cost**: none to use the value, which is already in the project. We have not checked whether the full report has to be paid for.
- **Licence**: no open licence stated. It is a single value, cited with its source.
- **How often it changes**: the file holds one value per country, with its year. For Italy it is 2025. It is updated by hand.
- **Read on**: 12 December 2026.

## What it is for here

It serves to **calibrate** the estimate, that is, to bring it to a known total. From [OpenStreetMap](openstreetmap.md) geometry alone gives {{s:raw_it_mw_from_geometry|1}} MW. To reach the national total the powers are multiplied by a factor, called k, which today is {{s:calibration_factor_k|2}}.

So OpenStreetMap only decides how the total is split among sites. A factor this high says that something is missing: unmapped sites, assumed densities that are too low, or both. With today's data they cannot be told apart.

Eligible [declared powers](potenze-dichiarate.md) are taken out of the total before the rest is shared. A documented maximum reduces the estimate of a site that would exceed it, and the excess stays «unattributed», like that of the sites not yet in service: today {{s:unattributed_it_mw|1}} MW. With the grid intensity ([Ember](ember.md) and [ISPRA](ispra.md)) this gives an estimate of {{s:total_mtco2_y.central|2}} million tonnes of CO₂ a year, with a range from {{s:total_mtco2_y.low|2}} to {{s:total_mtco2_y.high|2}}. See [how it works](../come-funziona.md).

## How to get it

1. The value is in [data_reference/national_it_mw.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/national_it_mw.csv), with year, kind of value, source and date read.
2. The initial load of the application, the worker and the multi-country run read the file on their own:

        python -m pipeline.run_all --countries IT

3. The single-country command does not read the file: the value is passed by hand.

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}
        make pipeline COUNTRY=IT NATIONAL_MW={{s:national_it_mw_reference|cmd}}

4. `summary_IT.json` shows `national_it_mw_reference` and `calibration_factor_k`.

## How the project uses it

The modules are [pipeline/national.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/national.py) and [pipeline/estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py).

- Fields of the file: `country`, `it_mw`, `year`, `value_kind`, `source_title`, `source_url`, `read_at`, `note`, `source_title_en`.
- `value_kind` says what the number stands for, for example installed power.
- A value without a source starting with `https://` is not used.
- With calibration the total power is treated as a given: the range of total energy and emissions comes from the load factor and the PUE (total energy of the site divided by that of the computers).
- If the value passed by hand differs from the one in the file, the sources mark it as «entered by hand».

## If it is missing

- Without a value the estimate is not calibrated: geometry alone is used, and the range also covers the uncertainty on power.
- This also happens with `python -m pipeline.run` or `make pipeline` without the value, even if the file contains it.
- In the file only Italy has a number. The rows of the other countries listed say that no reliable figure was found.
- Without calibration the estimate can be wrong in both directions. In Italy geometry alone gives less than the known total; in France the range is so wide (1.49 to 23.84 TWh in the trial of 26 December 2026) that it contains both official figures, although they differ from each other.

## Official consumption figures next to the estimate

For some countries there is no power total, but official sources estimate how much electricity data centres use. The file [data_reference/national_consumption.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/national_consumption.csv) collects these values. Today it holds only France, with two sources read on 26 December 2026 that disagree:

- [SDES](https://www.statistiques.developpement-durable.gouv.fr/la-consommation-delectricite-des-centres-de-donnees-entre-2018-et-2023), statistical service of the ministry of the environment: 4 to 6 TWh in 2023, in metropolitan France. Open licence, with source and date (published on 16 October 2025).
- [ADEME](https://librairie.ademe.fr/index.php?controller=attachment&id_attachment=8478), agency for the ecological transition: 8.16 TWh in 2024 for 352 inventoried centres. With server rooms in offices the same source reaches 10 TWh. All rights reserved: only the figures are cited.

The map shows both next to the estimate for the whole country. They are not part of the calculation and do not confirm the estimate, because year and perimeter differ. Nor are they used to work out the power: that would mean choosing one source against the other, and the result would depend on our own assumptions on load and PUE.

For France we found no national power total. The communications authority, [Arcep](https://www.arcep.fr/cartes-et-donnees/nos-publications-chiffrees/impact-environnemental/enquete-annuelle-pour-un-numerique-soutenable-edition-2026.html), gives about 600 MW in 2024, but only for 23 operators: it is not the total of the country. Reproduction allowed with source and date, no commercial use; read on 26 December 2026.

## Limits

- It is a single national number: it does not say where the power is.
- The power of sites absent from the map ends up on those present.
- The source given is the general address of the Observatory: the file holds no specific document and no copied sentence.
- The [scenario date](potenze-dichiarate.md) is tied to this number: power installed at the end of 2025.
