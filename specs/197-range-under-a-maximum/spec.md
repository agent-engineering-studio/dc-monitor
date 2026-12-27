# The range of an estimate limited by a documented maximum

27 December 2026. Base commit 91e63c9. Issue #197. Status: approved by the maintainer on 27 December 2026.

## Why

A documented maximum ("up to 30 MW") says only that the power is not higher. Today `allocate` stops low, central and high at that value, so the maximum becomes the most likely value, and the range can disappear. A reader takes it for a certain figure.

Trial on 27 December 2026, 609 MW national total. Eni uses the 72 published sites; TIM Acilia uses the 75 sites read after #192, with its 10 MW maximum (#195) switched on for the trial only:

- Eni, Ferrera Erbognone: before the maximum 52.8 MW central. Today 30 MW (19.8–30). With this spec 16 MW (6–30).
- TIM Acilia: before the maximum 65.9 MW (24.7–123.5). Today 10 MW (10–10). With this spec 5.3 MW (2–10).

## Requirements

- **R1.** When the high value of a site's calibrated estimate exceeds its applicable maximum, the high value becomes the maximum, and low and central are reduced by the same factor. The proportions of the range stay those of the site's own estimate.
- **R2.** When the high value does not exceed the maximum, the site's estimate does not change.
- **R3.** What is taken off the central value stays in the unattributed power, under `documented_limits`. No other site changes, and the national IT power stays the same.
- **R4.** The rule is the same for a maximum of IT power and for a total electrical power (#195). Installed declared powers, sites not in service and sensitivity scenarios behave as today.
- **R5.** The site card says that the maximum is the top of the range and not the most likely value, and that low and central were reduced in proportion. It never says that the estimate "stops at" the maximum when the central value is lower.
- **R6.** Snapshots published before this change stay readable, and the card describes them without claiming the new rule was applied.
- **R7.** The methodology page, the wiki and the reference pages explain the rule and declare it as an assumption, in Italian and English. The Eni example shows figures computed with the rule.

## Acceptance

- R1, R2: tests on known values with the high value above, equal to and below the maximum, with the central value above and below it, and with the whole range above it. A small change in the maximum never causes a jump in the result.
- R3: test that mapped plus unattributed power equals the national total, and that the other sites are identical before and after.
- R4: the same test with both kinds of power; the existing tests on installed powers, service status and scenarios pass unchanged.
- R5, R6: tests on the card's texts with new data, with an old snapshot and in both languages; browser check of the Eni card.
- R7: wiki and language-key tests; reading of both languages.
- Whole change: a run for Italy before and after. Only Eni, the unattributed power and the aggregates that include them differ.

## Must not happen

- A maximum presented as the installed or most likely power (P1, P2).
- A limited site shown without a range (P2).
- The reduced central value presented as declared by the operator: it is still our estimate (P7).
- The removed power given to other sites, or described as power known to be missing (P6).

## Decisions

Proposed by the lead, approved with the spec.

- **Scale the whole range.** It keeps the only information we have on the site's uncertainty, adds no new number, and has no jumps.
- **It also applies when only the high value exceeds the maximum**, so the central value drops a little even though the maximum does not contradict it. Discarded: cutting only the high value in that case, which makes the central value fall suddenly, by almost half, as soon as it passes the maximum.
- **Discarded: stopping only the high and central values** (today's rule, with a lower low value). The maximum would remain the central value.
- **Discarded: a fixed share of the maximum** (for example 50%). It would be a new number without a source.
- **Reliability labels do not change.** They depend on how the site is mapped.

Known limit: once a maximum applies, the result depends on the maximum and on the assumed density range, no longer on the mapped area. For a building that is always about 20%, 53% and 100% of the maximum.

## Effect on published figures

The national total stays at 1.14 Mt CO₂ a year (0.64–1.92). For Eni the central estimate goes from about 54,000 to 29,000 t CO₂ a year, and the range from 20,000–91,000 to 6,000–91,000. Unattributed power goes from 151.4 to 165.4 MW. These figures reach the site only with a separate data pull request, which is on hold until the Acilia outline is corrected (#192, #195).

## Out of scope

- Switching on the Acilia maximum, or correcting its outline on OpenStreetMap.
- New density, load or PUE assumptions, and the calibration factor.
- Recalculating and publishing the data.
