# The satellite check

The satellite does not see a data centre's CO₂: that is released at the power plants, elsewhere. But it can answer two simpler questions. Is there really a building? Has the air around it changed since it opened?

## How the state is decided

{{svg:verifica}}

The questions are asked in this order, and the first "yes" decides. Today the sites are: consistent {{s:verification.by_status.coerente}}, underestimated {{s:verification.by_status.sottostimato}}, refuted {{s:verification.by_status.smentito}}, not checkable {{s:verification.by_status.non verificabile}}. On the map they read "building seen", "NO₂ rising", "building not seen" and "not checkable".

- **Consistent** means "no contradiction found". It does not say that the estimated value is right. The building check is enough to get it: for most sites the air comparison is not possible.
- **Refuted** zeroes the estimate, and the site's power is split among the others.
- **Underestimated** leaves the estimate as it is and warns that a part may be missing.

## First question: building or vegetation?

Sentinel-2 photographs the ground in colour and in infrared. Plants reflect a lot of infrared and little red. The NDVI index measures this difference:

    NDVI = (infrared − red) / (infrared + red)

1. For each month the mean inside the site outline is computed, without clouds, shadows and snow. A month counts only if at least {{s:verification.rules.s2_min_valid_fraction|%}} of the pixels are clean.
2. The mean of the last {{s:verification.rules.recent_months}} months is taken, a full year, so as not to mistake a freshly ploughed field for a building.
3. From {{s:verification.rules.ndvi_vegetated|2}} up it is vegetated land. Up to {{s:verification.rules.ndvi_built|2}} it is built or bare ground. In between nothing is decided. If only the land is mapped, greenery is not enough to refute: it may be the lawn around the buildings.

The last month with vegetation also says **when** the works began.

The check is not made for points, for footprints below {{s:verification.rules.min_footprint_m2|0}} m² and with fewer than {{s:verification.rules.min_months}} usable months.

## Second question: has the air changed?

Nitrogen dioxide (NO₂) comes from combustion. A data centre powered by the grid produces almost none; one with turbines or generators always running does. Sentinel-5P observes NO₂ every day, but its pixels are several kilometres wide.

1. For each month the value over the site is divided by that of the surroundings, a box about one degree wide. This way the traffic of the nearby city and the season weigh much less.
2. The mean of that ratio in the {{s:verification.rules.no2_before_months}} months before opening is compared with that of the {{s:verification.rules.no2_after_months}} months after, skipping the first {{s:verification.rules.no2_after_gap_months}} of start-up.
3. If the ratio after opening is at least {{s:verification.rules.no2_increase|2}} times the one before, the site is flagged.

Opening is the documented date, if there is one. Otherwise it is the start of the works seen by Sentinel-2.

The comparison is made only from {{s:verification.rules.no2_min_it_mw}} estimated MW up, with at least {{s:verification.rules.min_months}} usable months before and after. A month counts with at least {{s:verification.rules.no2_min_days}} observed days. That is why few sites are checked.

## How reliable the thresholds are

They were tested on 23 December 2026 on sites with a known history and on twelve places that are not data centres.

- **Building:** 13 known sites out of 14 gave the expected result. In the fourteenth the building is recognised, but not the date of the works: the land already had no vegetation. None of the four fields came out as built. Car parks and warehouses, instead, almost all came out as built: the satellite sees the surface, not what is inside.
- **NO₂:** on 9 sites the ratio changed between −8% and +3%, without exceeding the threshold. For none of them are always-running generators documented. Whether the check can see real combustion is **not yet proven**.

## In the code

Rules in [verify.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/verify.py), class `Rules` and functions `building_check`, `no2_check` and `status`. Requests in [sentinel2.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/sentinel2.py) and [s5p.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/s5p.py). The threshold test is repeated with `python -m scripts.calibrate_rules`.

## Limits

- A construction site, a yard and a finished building look alike.
- A Sentinel-5P pixel includes roads, homes and industry.
- "Not checkable" is frequent, and it is not a judgement on the site.
