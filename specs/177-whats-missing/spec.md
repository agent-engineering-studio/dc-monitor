# "Cosa manca": show and explain the data, on the page and on the map

27 December 2026. Base commit e717bdc. Issue #177. Status: approved by the maintainer on 27 December 2026.

## Why

The maintainer finds the gaps page hard to read: it is a list of numbers and long paragraphs, half of it about letters and a Word template. The page should show what is known, what is not and why it matters. The map should do the same.

Data of 26 December 2026, 72 sites: usable declared power on 4, usable declared consumption on 1, generators on none, floor area on 48, operator on 45, ground air on 28, opening date on 13. Each site lacks 3 to 7 of the 7 data.

## Requirements

Page

- **R1.** The page is called "Cosa manca" ("What's missing") in the menu, in its title and in every link from the site, the README and the wiki. Its address is `cosa-manca.html`. `lacune.html` leads there and keeps the territory or site in the address.
- **R2.** It opens with one sentence that says, for the chosen territory, on how many mapped sites power and consumption are declared and usable.
- **R3.** First chart, "what we know": one bar per datum, as long as the number of sites, split into known, published but not enough, public but not reusable, searched and not found, not yet searched. Numbers are written on the chart.
- **R4.** Second chart, a diagram of the calculation: IT power × server use × cooling (PUE) × grid intensity = CO₂. Each box says whether the value is declared, estimated, an assumption or a published figure, and on how many sites. Generators are drawn apart, as not counted.
- **R5.** Third chart, "what a datum changes": the range of a site with declared consumption next to one with an estimated power, each with its figures and reliability label.
- **R6.** Fourth chart, regions by data: for each region and datum, sites with the datum out of the total. Choosing a region filters the page. It is absent when a region, municipality or site is open.
- **R7.** Each datum has one short explanation: what it is for, who holds it, the law that concerns it. Where we searched is one click away.
- **R8.** Letters, choice of data to ask for, the Word template, its generator and every link to it are removed. The Excel file, the open data register and the way to report a source stay.
- **R9.** The page for one site (#172) keeps working, with the same count as the card.

Map

- **R10.** The panel shows the national or territorial estimate as a range chart, like the site card, with its reliability.
- **R11.** The panel shows estimated CO₂ by region as bars with their ranges; choosing one filters the map. Sites that cannot be placed are counted in a line.
- **R12.** A two-way switch chooses what the colour means: "Quanto ne sappiamo" (how many of the 7 data we have, default) or "Aria della zona" (today's colouring). The legend has one sentence for the chosen view.
- **R13.** The NO₂ layer is shown only with "Aria della zona".

Everywhere

- **R14.** Estimates and data files do not change.
- **R15.** Italian and English together. Every chart has an equivalent sentence or list for screen readers, works without colour, on phone and desktop, in both themes.

## Acceptance

- R2–R6, R9–R12: pure functions tested on known values and on the published Italian data; the parts of each bar add up to the number of sites.
- R1, R8: a test that old addresses lead to the new page with their territory, and that no file mentions the letters or the template.
- R13, R15: browser check on the real data, both languages, themes and sizes.
- R14: no change under `pages/data/`; estimate tests unchanged.

## Must not happen

- "Missing" read as "does not exist" (P6): the states of the search keep their names.
- A range without its reliability label (P2), or "how much we know" read as how much a site pollutes.
- The comparison in R5 read as a rule for every site: it names the two sites.

## Decisions

- New address with a redirect: links already shared keep working. Discarded: changing only the label.
- Who holds a datum stays, without instructions to write to them: it explains the gap. The maintainer asked to remove requests and the Word file.
- "Quanto ne sappiamo" is the default colour of the map: it is the message of the project, and it avoids reading NO₂ as the sites' pollution. Proposed by the lead. This replaces the choice of #113 to keep NO₂ always on.
- No new chart library: the page keeps its own SVG and CSS.

- The comparison in R5 picks, by rule and not by hand, the largest site with declared consumption and the named site whose central estimate, from its floor area, is closest to it. On the published data: Leonardo and Equinix Milan ML3. The preview used Avalon 3, whose central estimate is three times larger: the comparison would have overstated the effect.
- Class "4 or more" on the map: no site has more than 4 of the 7 data today, and five shades of one hue stay distinguishable.

## Out of scope

- New sources, new estimates, other countries' laws. Other countries keep working with the same charts.
