# Calibration

The powers worked out from the map do not add up to the national total. Calibration corrects them all together, so that the sum gives the known value.

## The idea

The power of all Italian data centres together is known: {{s:national_it_mw_reference|0}} MW. The map says how to split it. If a site, by floor area, is worth twice another, it gets twice the power.

    k = national total / sum of the powers from geometry
    calibrated power = power from geometry × k

Today k is **{{s:calibration_factor_k|2}}**. The further k is from 1, the more caution is needed: the map may be incomplete, the assumed densities too low, or both.

## Declared values first

A [power declared](../dati/potenze-dichiarate.md) by the operator, if it meets the requirements, replaces the estimate and is never rescaled. It is taken off the total, and only the rest is split among the other sites.

    k = (national total − declared power) / sum of the other powers from geometry

If the declared values alone exceeded the national total, one of the sources would be wrong: the other sites would stay at the geometric estimate and the summary would flag it. Today the sites with such a figure are {{s:declared_power.sites_used}}.

## A ceiling where it is documented

Data centres missing from the map leave their power to those that are there. A site can then receive more than it could hold. If a source says "up to" a certain value, and a person has verified that it applies to that site, when the estimate would exceed it that value becomes the top of the estimate. The low and central values go down in the same proportion, because a maximum says what the power does not exceed, not what it is.

That is the case of the Eni building in Ferrera Erbognone. In the calculation of {{es:generated_at|data}}, calibration would give it {{es:eni.calibration.calibrated_mw|1}} MW; with the documented maximum the central value goes down to {{es:eni.it_mw.central|0}}, with a range from {{es:eni.it_mw.low|0}} to {{es:eni.it_mw.high|0}} and medium reliability.

A target or an announced minimum is not a ceiling. "At least 48 MW" does not say there is no more.

## Unattributed power

What a ceiling takes away does not move to the other sites: no data say where it is. It stays in the national total as **unattributed power**, today {{s:unattributed_it_mw|1}} MW. It is not power we know to be missing: it is the part that cannot honestly be assigned to anyone.

## Sites not yet in service

The national total is that of the end of 2025. A site that opened later, or was still under construction at that date, is not part of it: it stays on the map, but **out of the estimate**. This takes a cited source and a person's approval, row by row, in [service_status.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/service_status.csv).

The power that the split would have given it does not go to the other sites: it becomes unattributed power. That way the other numbers do not rise without new data.

If the source says that a part was already active, the site stays in the estimate. If it does not say, the card states so.

## "What if?"

For a very uncertain site one can ask what would change with another power. That is a **scenario**: it redoes the calculation with the same data and changes a single assumption. The main estimate never reads it. One is defined, on Noviglio, described in the [example](esempio.md): it is not computed when the site is out of the estimate.

## Without a national total

For a country whose total power is unknown, k is 1: only geometry remains, which for Italy alone would give a total very different from the known one.

## In the code

Functions `estimate` and `allocate` in [estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py); rules for declared values in [declared.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/declared.py); scenarios in `SCENARIOS`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

There is also a general limit to the factor k for each site, `max_site_factor`. It is off, because no data justify a value.

## Limits

- The national sum is as right as the figure it starts from.
- The power of a single site can be far from the truth: the factor k is the same for all.
- A new data centre on the map takes power from the others, even if nothing has changed in reality.
