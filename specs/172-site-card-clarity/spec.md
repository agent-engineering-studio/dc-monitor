# Site card: charts first, what the satellite can say, gaps on their own page

26 December 2026. Base commit e391423. Issue #172. Status: approved by the maintainer on 26 December 2026.

## Why

The maintainer read the card of Avalon 3 (`way/86005985`) and could not tell three things: how sure the emission figure is, whether the NO₂ on the map comes from the site, and why Copernicus does not measure its CO₂. The card is mostly text, and data we have is mixed with data we lack. The missing data are nearly the same for every site, so repeating them on 72 cards adds length and no information.

Data of 26 December 2026: 72 sites; the before/after NO₂ comparison is impossible on 69, on 65 of them because the estimated power is below 20 MW; 8 sites have a declared power that the estimate does not use.

## Requirements

- **R1.** The emissions block opens with a chart of the range, with the central value marked and the three figures written. One sentence says it is our calculation, not a measurement. The reliability label stays next to it.
- **R2.** A second chart shows in steps how the figure is reached: mapped area, power from the area, power after the national adjustment, electricity, CO₂. Each estimated step after the area shows its range. Steps follow the site: a declared power or consumption replaces the calculated step and is labelled as declared; a site that is only a point says that its power is a standard value.
- **R3.** If a source gives a power that the estimate does not use, the power step also shows that value, with "not used" and the link to the source. The reason is one click away.
- **R4.** The satellite block has two parts with a question as title: "Is there a building?" and "What is the air like here?". The first answers in one sentence.
- **R5.** The air part has a chart placing the site's NO₂ between the lowest and highest of the mapped sites, with our threshold marked and named as ours. Where there is a ground station, its yearly mean is written below with its own unit, not on the same scale.
- **R6.** The air part answers directly: "Does this NO₂ come from the data centre? The satellite cannot tell", and why: the value is the mean of an area of about 11 × 8 km, with traffic, heating and industry in it.
- **R7.** With a card open, the map draws the cell whose air the card describes: the one of about 11 × 8 km already used for the site's NO₂ (`air_cell_deg`), which contains the site but is not centred on it. A label says so. It disappears when the card closes.
- **R8.** The sentence "Il satellite non misura la CO₂ del sito: non conferma la stima" is replaced by a short explanation: Sentinel-5P measures NO₂ and other gases, not CO₂; the CO₂ we estimate comes mostly from the power plants that supply the site, not from the building; NO₂ can only hint at generators running on site. It links to the methodology, which also mentions the future CO2M mission.
- **R9.** The before/after comparison appears on the card only where it was possible. Elsewhere it is in the monthly details, with its reason, and in the satellite limits of the gaps page.
- **R10.** "Dati che mancano" leaves the card. One line remains, "Data missing for this site: N", with a link to the gaps page opened on that site.
- **R11.** The gaps page can be opened on one site. It shows what is missing for it, the state of each search, a declared value not used with its reason, and a request that names only that site. The page for a territory stays as it is.
- **R12.** Estimates, data files and the state of each missing datum do not change.
- **R13.** Texts and documentation are in Italian and English. Every chart has a sentence with the same content for screen readers and works without colour, on phone and desktop, in both themes.

## Acceptance

- R1–R3: tests on known sites: building, campus, point, declared power, declared consumption, unused declared power (Avalon 3), site out of the estimate.
- R4–R6, R8, R9: tests on the chosen sentences for sites with and without NO₂, comparison and station.
- R7: test that the cell drawn is the one the pipeline used, for sites at two latitudes and next to a cell edge; browser check on opening and closing.
- R10, R11: the count on the card equals the items on the gaps page for all 72 sites; an unknown site in the address falls back to the country.
- R12: published files are identical before and after.
- R13: key comparison of both languages; browser screenshots in both languages, themes and sizes.

## Must not happen

- NO₂ presented as the site's emission, or used to derive its CO₂ (P1).
- A bar without its range or label (P2); a site out of the estimate drawn as zero emissions (P6).
- A declared value hidden because it does not agree with the estimate: Avalon 3 declares 3.2 MW, we estimate 10.4 (3.9–19.5).
- "Missing" read as "does not exist" (P6).
- The cell on the map read as the area polluted by the site.

## Decisions

Proposed by the lead, approved with the spec.

- **One line about gaps stays on the card.** Without it a reader could think the data are complete. Discarded: removing every mention.
- **The unused declared power stays visible on the card**, in one line; its explanation moves. It is information about the site, not only a gap.
- **No CO₂ from the satellite.** Discarded: converting NO₂ to CO₂, because the NO₂ over a site is the sum of all sources.
- **Charts are SVG drawn by the page**, as today, without libraries.

## Sources

- Sentinel-5P mission, Copernicus SentiWiki: https://sentiwiki.copernicus.eu/web/s5p-mission (read on 26 December 2026).
- CO2M, Copernicus SentiWiki: https://sentiwiki.copernicus.eu/web/co2m (read on 26 December 2026): first satellite planned for 2027, 2 × 2 km pixels. The same page also says 2025 in another paragraph; the CEOS database gives November 2027: https://database.eohandbook.com/database/missionsummary.aspx?missionID=1033 (read on 26 December 2026).

## Out of scope

- Changing the estimate, the thresholds or the national adjustment.
- New satellite data. The report and the Excel files.
