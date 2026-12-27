# Outlines larger than the data centre
2026-12-27. Base commit 91e63c9. Issue #199. Status: approved by Giuseppe Zileni on 2026-12-27.

## Why

Two of the three sites recovered by #192 get a wrong or implausible result, because their OpenStreetMap outline holds more than the data centre.

- OVH MIL1 (`r19065757`) is mapped as a walled lot of about 51,300 m². The mean NDVI of the lot is 0.519, so the site is "smentito" and counts as zero, while a source says it has been in service since October 2025.
- TIM Acilia (`r7129758`) is mapped as a complex of about 30,200 m². A 2022 source gives 7,900 m² for the data centre. The estimate makes it the largest site in Italy: 69.8 MW IT (26.2–130.8).

## Requirements

- **R1.** A site mapped only as land (`campus`) is never refuted by vegetation. When its recent NDVI is above the vegetated threshold, the building check is "non_verificabile", with a reason in both languages saying that the outline is a lot and that greenery does not show whether buildings are there.
- **R2.** For a campus, the outcomes "compatibile" and "mixed surface" stay as they are. For a site mapped as a building nothing changes: vegetation still refutes it.
- **R3.** A documented data centre area, with a verbatim quote, source, reading date and a person's approval, replaces the mapped area in the power estimate of that site. Without approval, or if it is not smaller than the mapped area, it is not used, and the reason is recorded.
- **R4.** The mapped area stays published and unchanged. The site card shows both areas, says which one the estimate uses and why, and links the source. Italian and English.
- **R5.** The calculation, the sensitivity analysis and the "without declared data" comparison use the same area for a site.
- **R6.** TIM Acilia enters with 7,900 m². The 10 MW value stays shown and inactive, as #195 decided.
- **R7.** A bundle of observations read by another installation gives the same outcomes, because classification is redone locally.

## Acceptance

- R1, R2: tests of the building check on known series, for campus and building; the recorded OVH series gives "non_verificabile" and the site receives power.
- R3, R5: tests on a site with an approved, an unapproved and a larger area; hand-computed power.
- R4: tests of the card functions; both languages looked at in the browser, at desktop and phone width.
- R6: test on the reference file; new Italian calculation.
- R7: test on a bundle holding a vegetated campus.
- All: the differences from the published data are shown to the maintainer before any data pull request.

## Must not happen

- A site's zero caused by greenery inside its wall (P6).
- The satellite presented as confirming OVH or any estimate (P1).
- An area used without a quoted source and a person's approval (P3, P7).
- A cap of 10 MW applied to TIM Acilia, or the area derived from that power.

## Decisions

- **Campuses cannot be refuted by vegetation** (proposed by the lead). The estimate already assumes that only 30% of a campus is built, so a green mean is expected. Price: a campus that is really still a field is no longer caught, and counts in the estimate until a source says it is not in service. Discarded: a higher threshold for campuses, because one site cannot tune it.
- **Use the source's area for TIM Acilia** (proposed by the lead). Discarded: activating the 10 MW cap, whose conditions in #195 are not met; leaving the site out, because the data centre exists; waiting for a correction on OpenStreetMap, because nobody here knows which building it is. The correction there stays welcome, and then the row is no longer needed.
- **Expected effect, before recalibration**: at today's factor TIM Acilia goes from 69.8 to about 18 MW and OVH MIL1 from 0 to about 36 MW. Both keep a wide range. The national total of 609 MW does not change, so the other sites move slightly.
- **OVH keeps "bassa" reliability.** Its 30% built share is an assumption, and no power was found.

## Sources

- ChannelCity, 7 April 2022, https://www.channelcity.it/news/19494/acronis-apre-a-roma-il-suo-primo-cloud-data-center-italiano.html, read 2026-12-27. Quote already in `declared_power.csv`: «l'area del Data Center di Acilia occupa un'estensione di 7.900 metri quadrati, di cui 3.600 dedicati alla sala dei sistemi di dati». It does not say whether this is ground or floor area.
- Baxtel, https://baxtel.com/data-center/ovh-milan, read 2026-12-27: OVH MIL1 in service since October 2025, no power shown.
- OpenStreetMap, ODbL: outlines of both relations, read 2026-12-27. The OVH outline is made of three `barrier=wall` ways.

## Out of scope

- The range of a capped site (#197).
- Drawing buildings or correcting outlines on OpenStreetMap.
- Finding the built part of a lot from satellite images.
