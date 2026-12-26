# A second country: France

Date: 26 December 2026. Base: `main` at f2f44eb. Issue: #158 (from #115). Status: approved by the maintainer on 26 December 2026; revised the same day (R2, R3, R10 and their decisions) and approved again.

## Why

Another country can already be calculated, but it gets no regional totals, generic request letters and no hint of how far its estimate is from official figures. France is the first real test that the project is not tied to Italy.

Trial run on 26 December 2026, live Overpass data, no calibration: 352 sites plus 4 overseas ones left out, 962 MW of IT power (range 354–1,890), 7.58 TWh a year (range 1.49–23.84), 0.31 Mt CO₂ (range 0.06–0.99).

The issue asks for a national IT power total. We looked and found none that covers the whole country:

- **Arcep** (regulator), 2024: "près de 600 MW" of maximum admissible IT power, but only for 23 colocation operators with nearly 160 centres. Centres that organisations run for their own use are excluded.
- **SDES** (ministry statistics), 2023: total consumption "entre 4 et 6 TWh" in metropolitan France. It gives no power.
- **ADEME** (agency for the ecological transition), 2024: 8.16 TWh for 352 inventoried centres, and 10 TWh with server rooms in offices. It gives no power.

## Requirements

- **R1.** France stays uncalibrated. Page and summary keep saying so, and `national_it_mw.csv` says where we looked, when, and why the Arcep figure is not a national total.
- **R2.** Where official sources estimate a country's consumption, the summary and the map page show every figure next to the estimate, each with its own range, year, perimeter, source, licence and reading date. For France both: SDES, 4–6 TWh in 2023, and ADEME, 8.16 TWh in 2024.
- **R3.** The text beside them says that they are estimates by official sources, that they do not enter the calculation, and that year and perimeter differ from the estimate's. It never says that one confirms the other.
- **R4.** A country without such a figure shows nothing new. Italy's estimate and published data do not change.
- **R5.** The French analysis groups sites by region with the same region codes as the site's own `place`. Sites that fall in no region are counted as such, not dropped.
- **R6.** Every French site uses the national carbon intensity, and the page says that no regional one is used.
- **R7.** The gaps page uses a French pack: French laws and bodies, each with an official page and a reading date, explanations in Italian and English, letters in French.
- **R8.** A letter states a legal duty only if the article was read on an official page. What could not be read is left out of the letter and listed in the pull request.
- **R9.** A guide in Italian and English explains how to add a country: which files, which sources, what stays empty when no source exists, and who approves.
- **R10.** Overseas sites do not enter the French estimate, because they are on other grids. Page and summary say how many are left out and why.

## Acceptance

- R1, R4: tests on the national file; a run on recorded data gives the same Italian summary before and after.
- R2, R3: tests with the figure present, absent, and present without a source (which must be ignored); browser check in both languages.
- R5: a test on the generated boundaries checks that codes have no stray spaces and match those of `place`; a count on the trial run compares region by region.
- R6: a test on a French summary.
- R7, R8: the existing pack tests, extended to France and to its official domains; a person who reads French checks the letters.
- R10: tests with one overseas and one Corsican site; the trial run reports 4 left out.
- R9: the existing wiki tests; the maintainer follows the guide against the French files.

## Must not happen

- The Arcep figure used, or shown, as the national total (P6, P7).
- The official consumption presented as proof of the estimate, or as measured emissions (P1).
- A range hidden because the central value falls outside the official one (P2).
- "Not found" written as "France has no such data" (P6).

## Decisions

Proposed by the lead, to be approved with this spec:

- **France**, because the trial already works and official sources exist. The maintainer has not chosen the country explicitly: approving this spec chooses it.
- **No calibration**, confirmed by the maintainer over a parallel version (branch `paese-francia`) that calibrated on 1,035 MW derived from ADEME. SDES and ADEME disagree, and calibrating on one would hide it. R10 and the ADEME figure come from that branch. Discarded: Arcep's 600 MW, because it is partial. Discarded: deriving power from SDES consumption, because the result depends on our own assumptions: 5 TWh gives 634 MW with our central load (0.6) and PUE (1.5), and about 1,110 MW with the values implied by Arcep (load about 0.36, that is 1.9 TWh over 600 MW, and PUE 1.42).
- **Our load assumption does not change here.** Arcep's implied load is below our lowest value (0.4). That concerns every country, Italy included, so it becomes a separate issue.
- **No regional carbon intensity:** no source has been looked for, and France's national value is already low (41 g CO₂/kWh).
- **Boundaries** from Natural Earth, as for Italy. The source needs correcting: Île-de-France's code ends with a tab, and Corsica and the overseas regions use other codes than ISO.

## Sources

All read on 26 December 2026.

- Arcep, "Pour un numérique soutenable", 2026 edition: https://www.arcep.fr/fileadmin/user_upload/observatoire/enquete-pns/edition-2026/enquete-annuelle-pour-un-numerique-soutenable_edition2026_mai2026.pdf (pages 6 and 19). Terms: https://www.arcep.fr/mentions-legales.html, reproduction with source and date, no commercial use. Cited here, never copied into the data.
- SDES, consumption 2018–2023: https://www.statistiques.developpement-durable.gouv.fr/la-consommation-delectricite-des-centres-de-donnees-entre-2018-et-2023. Open licence under decree 2017-638, with source and date.
- Ministry page on data centre duties: https://www.ecologie.gouv.fr/politiques-publiques/efficacite-energetique-centres-donnees-datacenters. It cites Code de l'énergie, art. L. 236-1 to L. 236-3, and gives data centres as 2.2% of national consumption (ADEME, 2026), more than SDES's 1–1.5% for 2023.
- ADEME, "Prospective d'évolution des consommations des centres de données en France de 2024 à 2060", summary, January 2026: https://librairie.ademe.fr/index.php?controller=attachment&id_attachment=8478 (page 5). All rights reserved: only figures and short quotes.
- French laws were read on AIDA, the site of the public body Ineris; the addresses are in `web/countries/FR.json`. Légifrance refuses automated reading (403): a person compares the articles there, above all L. 124-1 ff., whose text on AIDA is partly old.
- Natural Earth v5.1.2, public domain.

## Out of scope

- Publishing France on the public site: a separate choice by the maintainer, once the data has been reviewed.
- An interface in French.
- Satellite verification, declared powers and generator registers for French sites.
