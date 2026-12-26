# Italy: show the difference between the estimate and declared data

26 December 2026. Base commit 8e83506. Issue #167. Status: approved by the maintainer on 26 December 2026.

## Why

When an operator declares the power or consumption of a site, the value replaces the estimate and the estimate disappears. A visitor cannot see how far off the model would have been, which is the best available clue to how much to trust the other sites.

Trial on 26 December 2026: the 72 published sites, 609 MW national total, load 0.35 / 0.5 / 0.7. Each site was recalculated without its own declared data, all others unchanged:

- CINECA, Casalecchio di Reno: declared 15,725 MWh in 2025, estimated 11,188 (1,253–75,183). Declared 1.85 MW, estimated 1.7 (0.3–6.8).
- Aruba IT2, Arezzo: declared 1.2 MW, estimated 2.4 (0.9–4.6).
- Aruba IT1, Arezzo: declared 2.0 MW, estimated 5.3 (2.0–10.0).
- Aruba Data Center A, Rome: declared 3.0 MW, estimated 10.4 (3.9–19.5): outside the range.

## Requirements

- **R1.** For every Italian site whose declared power or consumption is used, the published data also carry what the model would estimate without that site's declared power, consumption and PUE. All other sites and the national total stay as they are.
- **R2.** The site card shows the declared value and the estimate with its range side by side, the difference, and whether the declared value falls inside the range. Inside or outside is decided on the figures as shown, so the page never contradicts itself.
- **R3.** The map panel has a section "Stime e dati dichiarati" / "Estimates and declared data" that lists these sites, largest difference first, and opens the card of each one. In a chosen territory it lists only the sites there. With none, it says that no usable declared data was found, not that none exist.
- **R4.** The section says how many sites have a comparison out of the total, and that so few cannot give the accuracy of the model for Italy. It shows no average error or score.
- **R5.** The text says the values are declared by operators, not measured by dc-monitor, and carries what each source says about them. For Aruba: the maximum power the modules can deliver, so actual use may be lower. It also says that nobody publishes the measured emissions of a site.
- **R6.** Values that are not used in the estimate (targets, permitted power, unclear kind) get no comparison. They stay visible with the reason, as today.
- **R7.** The estimate does not change: totals, ranges and power of every site are the same before and after.
- **R8.** Texts and documentation are in Italian and English.

## Acceptance

- R1, R6: tests on known values, with one site that has only power, one with power and consumption, one with a target. Removing one site's data leaves the others' declared data in place.
- R2: tests for inside, outside and exactly on the edge after rounding.
- R3, R4: page tests with some sites, with none, and with a chosen territory; browser check in both languages, on desktop and phone.
- R5, R8: tests on the texts and on the keys of both languages.
- R7: a run for Italy before and after; only the new fields and the date differ.

## Must not happen

- The comparison presented as proof that the estimate is right, or declared data called "measured" (P1).
- An estimate shown without its range (P2).
- A site without declared data shown as having no difference (P6).
- The comparison feeding back into the estimate or its assumptions (P4).

## Decisions

Proposed by the lead, approved with the spec.

- **One site at a time.** Discarded: removing all declared data at once, which would mix the effects of different sites.
- **Power with power, consumption with consumption.** Emissions are not compared: no site publishes measured ones.
- **Satellite and ground NO₂ stay out.** They measure the air, not a data centre's emissions.
- **Italy only.** Other countries have no declared values yet.

## Sources

No new source: `data_reference/declared_power.csv` and `declared_energy.csv`, with quotes and reading dates.

## Out of scope

- Changing the model. In the trial it is too high for the three Aruba sites: whether density or calibration should change is a separate decision, with more data.
- Searching for new declared data.
- The report and the Excel files.
