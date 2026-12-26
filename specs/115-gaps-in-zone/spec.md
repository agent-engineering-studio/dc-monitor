# Gaps by territory inside the installation's box

Date: 26 December 2026. Base: `main` at 262c653. Issue: #115 (with #113). Status: approved by the maintainer on 26 December 2026.

## Why

An authority installs dc-monitor on its own area with `DC_MONITOR_BBOX`. The gaps page already shows only the sites in the box and already filters them by region and municipality, so most of this item of the issue is done. What is missing is honesty about the edges: a box does not follow borders, and the page presents the part of a region inside the box as if it were the whole region.

Measured on the data published on 26 December 2026 (72 sites):

- Lombardy box from the issue: 39 sites. Lombardy 32 of 32, Trentino-Alto Adige 2 of 2, but Emilia-Romagna 4 of 10 and Veneto 1 of 4.
- A trial box around Piedmont (6.62,44.06,9.21,46.46): 31 sites. Lombardy 22 of 32; the municipality of Siziano 3 of 5.

Someone who picks Veneto today sees "Veneto (1)", an estimate, an Excel file named after Veneto and a letter listing one site. The page and the letter do not say that three more are mapped; the Excel file says that it holds only the sites in the box, but not how many are left out.

## Requirements

- **R1.** In an installation with a box and no territory chosen, the gaps page says that it covers only the sites in the box, and lists the regions in it with their number of sites. Each region in the list opens that region.
- **R2.** For a region or municipality only partly inside the box, the page says how many of its mapped sites are shown out of how many in the country's data ("4 of 10"), next to the estimate and in both menus.
- **R3.** For such a territory the page says that the estimate and the missing data concern only the sites in the box.
- **R4.** For such a territory every letter that lists sites says that the list covers only part of the territory and that other centres may exist. Letters for whole territories do not change.
- **R5.** The first sheet of the Excel file of a partly included region adds the same two numbers to the sentence about the box it already has.
- **R6.** A region or municipality with no site in the box does not appear, and the page does not say that it has none mapped.
- **R7.** Without a box, page, letters, API responses and Excel files are the same as today, including the public site.
- **R8.** Every new text is in Italian and English; the documentation in both languages describes the behaviour.

## Acceptance

- R1, R2, R3, R6: tests of the pure functions in `web/gaps.js` with a territory fully inside, partly inside and outside the box; a check in the browser with the Lombardy box on the published data, choosing Veneto and Lombardy.
- R2: a test compares the counts served by the API with a direct count on the full country data, for regions and municipalities, and for countries where the first level is the province.
- R4: tests on letters for a partial and a whole territory, for every recipient type, in the Italian, EU and generic packs.
- R5: a test reads the generated file with and without a box.
- R7: existing tests pass unchanged; the static site build shows no difference in its data.
- R8: the existing tests on matching keys and on the wiki.

## Must not happen

- A partial count read as the total for a region (P6).
- "Not in the box" written as "not mapped" or "does not exist" (P6).
- A partial estimate shown without its range (P2), or a recalculation of the national estimate (P4): only counts are added.

## Decisions

Proposed by the lead, to be approved with this spec:

- The box stays a filter. The page shows how many sites are left out, not which ones: an installation shows its own area. Discarded: showing the whole region when the box cuts it, because map and page would then disagree.
- The counts come from the API with the zone's data, because the page never receives the sites outside the box.
- The page keeps two levels, region and municipality, as decided in #127.
- Letters with no territory chosen stay general, as today.
- The last item of #115, the country pack, moves to its own issue (#158). It needs a national total with a source, laws and bodies for a specific country: separate data work, with a country to be chosen by the maintainer. This lets #115 close.

## Out of scope

- Cutting the installation by administrative border instead of a box.
- The regional registers of medium combustion plants, which stay in #113.
