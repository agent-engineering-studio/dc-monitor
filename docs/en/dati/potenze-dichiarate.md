# Power declared by operators

Sometimes whoever runs a data centre says in a press release how much power it has, or will have. These sentences are precious, but they do not all say the same thing. The project collects them by hand, with the quotation, and decides with written rules what to do with them.

## In brief

- **Published by**: the individual operators. The project collects them in one file.
- **Address**: https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/declared_power.csv
- **Registration**: not needed.
- **Key**: none.
- **Cost**: no payment.
- **Licence**: cited figures, each with its source.
- **How often it changes**: when a person adds or corrects a row. Today there are fourteen rows.
- **Read on**: 24 to 27 December 2026.

## What it is for here

An **eligible** figure replaces the estimate derived from [OpenStreetMap](openstreetmap.md): the site gets high confidence, with a range of ±{{c:DECLARED.range|%}}, and the rest of the [national total](potenza-nazionale.md) is shared among the others.

A figure that is a documented **maximum** does not replace the estimate, but caps it from above. See [how it works](../come-funziona.md).

Fourteen rows: four, CINECA's and three from Aruba, are installed powers and replace the estimate; Eni's limits it. The other nine are only shown: the source speaks of a target or of a whole campus, or does not say what kind of power it is. Two examples, with the estimates computed on {{es:generated_at|data}}:

- **Noviglio**: {{es:noviglio.declared_it_mw|0}} MW announced by Compass. The sentence is «The 2.3 million square foot Noviglio-located site aims to support 48MW+ of IT load with construction to begin in 2023.» It is a target, and the «+» makes it a minimum: it neither replaces nor caps. The estimate stays at {{es:noviglio.it_mw.central|0}} MW, with a range from {{es:noviglio.it_mw.low|0}} to {{es:noviglio.it_mw.high|0}} and low confidence.
- **Eni Ferrera Erbognone**: «5.200 mq utili, fino a 30MW di potenza IT, concentrazione di potenza elettrica fino a 50kW/mq» (5,200 usable square metres, up to 30 MW of IT power). It is a design maximum: without it the central value of the estimate would be {{es:eni.calibration.calibrated_mw|0}} MW; with the cap it is {{es:eni.it_mw.central|0}}, with a range from {{es:eni.it_mw.low|0}} to {{es:eni.it_mw.high|0}} and medium confidence.

## How to get it

1. Find a public source with an https address: press release, permit document, sustainability report.
2. Copy the sentence word for word and note perimeter, kind of value and dates.
3. Add the row to `data_reference/declared_power.csv` with a pull request.
4. Run the pipeline, which reads the file on its own:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

5. In `sites_IT.geojson` each matched site has the `declared` block, with outcome and reason.

An assistant connected to the MCP server (a channel between the project and a language model) can read a source and propose the row. The proposal goes into `proposals/proposed_power.csv`: the estimate does not read it, and only a person copies it into the file.

## How the project uses it

The module is [pipeline/declared.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/declared.py).

Main fields: `osm_id`, `it_mw`, `power_kind`, `value_type`, `perimeter`, `pue`, `reference_date`, `published_date`, `source_url`, `quote`, `read_at`, `note`, `bound_kind`, `scope_check`, `scope_note` and `scope_source_url`.

A figure is **eligible** only if:

- it is IT power, that of the computers;
- it is installed power, not a target, authorised or full build-out;
- it refers to the same perimeter as the site;
- its date is not later than {{s:declared_power.reference_date|data}} and not older than {{c:DECLARED.max_age_days|0}} days;
- it has an https source.

A figure **caps** the estimate only if:

- it is IT power, with an https source;
- the source gives it as a maximum («up to»);
- it is a full build-out or authorised power;
- it applies to the site or to a perimeter that contains it;
- a person has checked it (`scope_check`), with a note in two languages and a source.

A **total electrical power** can also cap the estimate, because that of the computers is part of it. A single value is enough, and it can also be the installed one; the other conditions do not change.

Two different maxima for the same site cap nothing. What the cap takes away does not go to other sites: it stays «unattributed». A site refuted by the satellite, or [not yet in service](../algoritmi/calibrazione.md#sites-not-yet-in-service) at the date of the estimate, stays at zero, whatever figure it has.

## If it is missing

Without the file, or without a row for a site, the calibrated geometry estimate applies. An excluded figure stays visible on the site card with the reason. A row that does not find its site is listed among the unmatched ones in the summary.

## Limits

- Today four figures are installed IT powers with perimeter and date, all for 2025: CINECA in Casalecchio di Reno (1.85 MW), Aruba IT1 and IT2 in Arezzo (2 and 1.2 MW) and Aruba Data Center A in Rome (3 MW). Aruba computes its figure as the maximum IT power that can be delivered: the power in use may be lower.
- For CINECA, for 2024 the source left one room out; for 2025 it does not say whether it is included.
- For Eni the configuration changed in 2024, with the announcement of an upgrade. The press release gives no new maximum: the absence of contrary evidence is not the operator's agreement. Whoever finds it insufficient removes `verificato` from the row.
- A separate scenario asks what would change if Noviglio were exactly {{es:noviglio.declared_it_mw|0}} MW. It is an assumption of the project, outside the main estimate, and it is not computed when the site itself is out of the estimate.
