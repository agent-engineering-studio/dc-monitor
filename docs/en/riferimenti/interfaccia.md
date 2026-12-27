# Interface

How the map and the other pages are made, and why.

## Interface

Colours, spacing, radii and type scale are CSS properties defined once in `:root`, in `web/style.css`. The page writes no colours in JavaScript: `app.js` also reads the colour of each status from the stylesheet, so there is a single source. Fonts are the system ones, so there is no font file to serve or license.

The dark theme follows the system setting (`prefers-color-scheme`). The dark tokens apply, the map background switches to Protomaps' dark greyscale variant, and MapLibre's controls and attribution follow the theme. If the setting changes with the page open, the map is redrawn. Contrast is calculated with the WCAG formula for both themes: at least 4.5:1 for text and at least 3:1 for status symbols and control borders. Divider lines are decorative and stay lighter.

The size of the circles comes from the estimate: the more estimated CO₂, the larger the circle. Their colour says how much we know about the site or, with "Air of the area" chosen, how much NO₂ Sentinel-5P read in the area of the site, on average over the last twelve months. With this choice, red with a ring means at least 100 µmol/m², that is the "air already loaded" signal described in [Checks, critical issues and tests](verifica.md); the threshold is our choice, not a legal limit. Before, the map could also be coloured by satellite result, reliability and critical issues: three readings were confusing, and they now sit in the site card and in the list filters. The world view is coloured by reliability, because NO₂ is not available there.

Each class can be recognised without colour too, from the shape of the circle, on the map, in the list and in the card:

- high reliability, declared power: filled circle with an outer ring;
- "building seen" (status `coerente` in the data) and medium reliability: filled circle;
- "NO₂ rising" (`sottostimato`): filled circle with an outer ring;
- "building not seen" (`smentito`) and very low reliability: empty circle with a thick stroke;
- "not checkable" (`non verificabile`) and low reliability: circle with a faint fill.

The page says what the satellite saw with facts, not with the word "consistent", which read as a confirmation of the estimate (issue #113). For the same reason "building seen" is ink-coloured, not green. In the data, the API and the address the statuses keep their names.

The map fills almost the whole screen. The top bar leads to "Sites", "What's missing" (what is missing in an area, described below), "Manifesto", "How it works" and the language switch; with more than one country it also has the country choice. A small box shows the estimated total with its range, the choice of what the colour of the circles means with its legend, and the bars of estimated CO₂ by region. Everything else (power, consumption, method, calibration, sources, download) opens from "More figures, sources and data". The legend lists only the classes present. Loading, no data and errors appear in the box; on error there is a "Retry" button. On narrow screens the box sits at the bottom with the total, and a button opens the legend. The attribution stays visible, except on narrow screens while a card or the list covers the map.

Checked on 25 December 2026 with headless Chrome on the published data, at 1440×900, 900×700 and 390×844, in both themes and both languages: no errors, no requests to external domains, no horizontal scrolling.

### What the colour means

The size of a circle always comes from the estimated CO₂. The colour is chosen in the box (issue #177):

- **How much we know**, the initial choice: how many of the seven data needed we have for that site, from none to four or more. It is a single hue, from light to dark (the opposite in the dark theme), readable in grey too. It does not say how much a site pollutes, and the legend says so;
- **Air of the area**: the NO₂ measured by Sentinel-5P in the area of the site, above or below our threshold. Only with this choice does the map also show the monthly NO₂ layer, with its scale, month and the sentence that these are not the data centers' emissions.

Below, the bars of **estimated CO₂ by region** show the range of each, added up with the same rule as the chosen territory. A click chooses the region. A region without an estimate says so in words, because it is not zero. Sites without an area are counted apart. The calculations are in `web/charts.js`.

### Choosing a territory

At the top of the box you choose a Region, a Province or a Municipality (issue #115). The map moves there; total, range, legend and list concern only that territory, and the link "What's missing here" opens the "What's missing" page on the same Municipality or Region; that page has no provinces, so from a Province it opens its Region. It works the same way locally and in the static version, because it uses only the sites already downloaded.

- **Levels.** Only territories with at least one mapped site are shown. Province and Municipality appear after the first choice; the Province narrows down the Municipalities and can be skipped. Where OpenStreetMap lacks a level, like regions in Ireland, the choice starts from the next one. If the sites have no places yet, the choice does not appear. On narrow screens, with the box closed, the Province is shown only if chosen.
- **Total.** `web/territory.js` adds up the sites with the rule of `web/sums.js`, the same as the pipeline; a test compares the two calculations. The power installed in a territory is not known: it is an estimated share of the national one, and the page says so. Coverage, changes and unattributed power hold only for the whole country and are not shown for a territory.
- **Address.** The choice can be shared, for example `#paese=IT&regione=IT-25` or just `#paese=IT&comune=015146`: the region is derived. The codes are those of OpenStreetMap (ISO 3166-2 and ISTAT), or the name where the code is missing. An unknown value is ignored. "Back" returns to the previous territory.
- **Filters.** Search and filters of the list work inside the territory, and clearing them does not change it. The data download stays complete; next to it appears the Excel file of the region (issue #129), even with a province or municipality chosen.

### Estimates and declared data

In the panel, above "More figures, sources and data", a section lists the Italian sites with a declared value used in the estimate (issue #167). For each one it shows the value, the estimate the model would give without it, the difference and whether the value falls inside the range; the farthest come first, measured on the ratio between the two values: double and half count the same. At the top it says how many sites have declared power and electricity use, with the rule of "What's missing" (`declaredCounts` in `web/gaps.js`). With a territory chosen it covers only that one. The site card shows the same. The rules are in `web/compare.js`: inside or outside is decided on the figures shown. The section does not appear with data published before this feature.

### Site card

Clicking a circle opens the site card: on the right on wide screens, in place of the box, with the NO2 scale, if on, moving to the left; as a bottom sheet on narrow ones. If needed the map moves the site into the free part, and marks it with a double light and dark ring, visible on any background. Next to each title a label says where the data come from, always in words and not only with colour:

- **CO₂ emissions, "our estimate"**: the range drawn with its central value, the sentence that it is a calculation and not a measurement, and the reliability;
- **How we get to this figure** (issue #172): one step at a time, from the mapped area to the power derived from it, the power used, electricity and CO₂, each with its range. Powers share the same scale. A declared value takes the place of the calculated step, labelled "from a source". A declared power that the estimate does not use stays visible as a diamond on the same bar, with its link, and the reason opens on request. The rules are in `web/steps.js`;
- **Ground and air, "measured by satellite"**: four questions. Is there a building? What is the air like in this area, with the NO₂ between the lowest and highest of the sites, our threshold and, where there is one, the nearest ground station. Does this NO₂ come from the data center? The satellite cannot tell: the value is the mean of a 0.1° cell (about 11 × 8 km at the latitude of Milan), which the map draws while the card is open. What about CO₂? Copernicus cannot measure it today. The before and after opening comparison appears only where it worked. If only one check worked the label is "only the ground measured" or "only the air measured"; if neither, "no useful measurement";
- **Operator and opening, "from a source"**, only if there is a source (issue #126): the figure and the link, next to OpenStreetMap and never in its place. A link inferred by us carries "perhaps" and does not remove the operator from the missing data;
- **Data missing for this site**: only the number, with the link to the "What's missing" page opened on that site.

A site without a name takes that of its municipality, for example "Data center in Ferrera Erbognone".

Below, on request, open:

- "All estimated values and where they come from", with everything that follows up to the satellite;
- estimated emissions and IT power, each with its range drawn: the bar runs from the low to the high value and the tick marks the central one, so it shows on which side the range is wider;
- declared power, if any, with its source and the reason why it is used or not;
- consumption, estimated or declared by the operator with its source, with its range and, under "Data used in the calculation", grid intensity, mapping type and floor area. "Other data, not used in the calculation" holds the on-site generation mapped in OSM, the market zone intensity and the related warnings;
- "How the estimate changed": the site's estimated emissions over successive runs, with the range as an area, from the PostGIS archive (`/api/sites/<id>/history`). Without an archive the card says the history is not available; with only one run, that it will appear from the next one;
- "The satellite, month by month": outcome and reason of the two checks, and the fixed sentence that the satellite checks the surface and the air around the site and does not measure the data center's emissions;
- "Before and after the works, from the satellite" (issue #185): at sites where the vegetation was removed, two Sentinel-2 images of the same box, with the date, the site outline and the sentence that they show the surface and not the emissions. If one is missing, the card says that the images are not available;
- below, the charts of the monthly series (issue #57). The first shows the Sentinel-2 NDVI inside the footprint, with the two thresholds (vegetated 0.40, built or bare soil 0.25) and the month in which the vegetation appears removed. The second shows the Sentinel-5P site/background NO2 ratio with the before and after windows used by the comparison and the "same as surroundings" line. The months the rules do not use, because cloudy or with fewer than 5 observed days, stay visible as hollow points. Below the charts appears the latest month with satellite data. Every chart has a sentence summarising its content, read by screen readers too. The charts are SVG drawn by the page, without libraries, with the colours of the light and dark theme. The pipeline writes the series with `--verify` in `data/observations_XX.json`, and the page reads them from `/api/countries/XX/sites/<id>/observations`. Without a check the section says there are no observations;
- "Critical issues": the site's signals, with the link to how to fill each gap;
- the link to OpenStreetMap, shown only if it has the form `https://www.openstreetmap.org/node|way|relation/<number>`. Name and operator come from OpenStreetMap and enter the page only as text.

The chosen site is written into the address, for example `#paese=IT&sito=way/945724439`: the link can be shared and reopens the card on load, and the browser's Back button closes it. An identifier that does not exist in the data, or a different country, opens nothing and the address is cleaned.

With the keyboard: with focus on the map the arrow keys move it and Enter opens the card of the visible site nearest the centre. On opening, focus goes to the card title; Esc or the close button closes it and focus returns where it was, usually the map. The list of sites, described below, gives full keyboard and screen reader access.

Checked on 16 December 2026 with headless Chromium (Playwright), on desktop and mobile, in both themes and in greyscale, with a site whose name and operator contain HTML tags and scripts: they stay text and no element is created.

### "What's missing" page

`web/cosa-manca.html` (issues #113, #127 and #177) shows in charts what we know about data centers and what we do not. It opens on the whole country; region and municipality are an optional filter, remembered by the page address. A site's card opens it on that site alone (`cosa-manca.html#IT/sito/w86005985`, issue #172). The old address, called "lacune", leads here and keeps language, area and site.

- **What we know and what we do not**: one bar per figure, as long as the number of sites and split by state. The states are "known"; "published, but not enough", when a source exists but does not give what is needed; "public, but not usable for the single site"; "looked for and not found"; "not looked for yet". The last three come from `data_reference/source_searches.csv`: for each site the most specific row counts, among site, region and country. The page never says that a figure does not exist. Opening a row shows what the figure is for, who holds it, the law, the source of the known values and where we looked.
- **How we get to the CO₂**: power × server use × cooling × emissions of the grid. Each box says whether the value is declared, estimated, an assumption or a published figure. Where the operator declares the electricity use, that value replaces the first three. Generators stand apart, because they are not counted.
- **What a real figure changes**: the range of the largest site with declared electricity use, next to that of the site with the closest central estimate among those estimated from the floor area. It is an example, and the page says so.
- **Region by region**: how many sites of each region have each figure. Choosing a region opens the page there; with an area or a site open the grid is not shown.

The satellite checks are in a separate block, because they are not data someone can publish. At the end the page says what the data allow and do not allow us to claim, for those who alarm and for those who reassure alike.

That block splits each limit by cause, with the number of sites and what can solve it (issue #183). Where available, it shows the two Copernicus maps of built surface, with year and limits. Right after, "What is missing on OpenStreetMap" counts the missing items; opened on one site, it lists the items, the buildings already drawn to be checked and the link to the editor. With data computed before this change the two parts do not appear.

- **The rules are the same in every country and on the card.** `datumState` in `web/facts.js` decides the state of an item; `web/gaps.js` counts the sites and `web/charts.js` prepares the charts, with pure functions. An operator tied to the site only by our own inference counts as "published, but not enough".
- **An old snapshot produces no false gaps.** If the data have no record of searches the page only says "missing"; if opening dates or stations were not read, those items do not appear.
- **A box never passes a part off as the whole.** In an installation with `DC_MONITOR_BBOX` the page says that it covers only the sites in the box and lists the areas in it. For a Region or Municipality cut by the box it says how many sites are shown out of how many are mapped, for example "4 of 10", and warns that the estimate and the missing data concern only those. The Excel file has the same two numbers. Which sites are left out is not said; if the area of some is not known yet, the page and the file warn that the total may be higher. An area with no site in the box does not appear, and the page points out that it may have some outside.
- **Laws and bodies live in a pack per country**, `web/countries/XX.json`: `recipients` for who holds the data, `data` for each item, `registers` for the registers. Today there are the Italian one (`IT.json`) and the French one (`FR.json`). The other States of the Union use `EU.json`, with the common rules only; the rest of the world uses `other.json`, with no legal references. In both cases the page warns that national laws are missing.
- **The register of medium combustion plants** is marked public only with the address of the official page. Without proof it is "not verified", never "absent". As of 25 December 2026 we found two public registers, both partial: the Province of Ancona, and Basilicata for installations with an integrated environmental authorisation. On 26 December 2026 a third was added: the Metropolitan City of Turin publishes as open data the name, address and date of medium plants with a general permit, without power, fuel and hours. For the other regions with sites the page says where we looked without finding one to consult.
- **Who authorises emissions depends on the Region.** Where the pack knows it (`regions` in `recipients.authority`, with the official page and the date), the page says so in the generators row: usually the Province or Metropolitan City, in Tuscany and Campania the Region, in Emilia-Romagna Arpae.

To add a country there is a [guide](nuovo-paese.md). The tests check that every law points to an official text. The Italian and European laws in the packs were read on 25 December 2026, the French ones on 26 December 2026 on AIDA, the website of the public body Ineris: Légifrance does not accept automated reading. For air quality the page cites Legislative Decree 229/2026, which replaces Legislative Decree 155/2010 from 29 December 2026.

### "Manifesto" page

`web/manifesto.html` and `web/manifesto-en.html` (issues #128, #178 and #182) are a general text that anyone can sign and share under CC BY 4.0. It has six parts: what we ask; what the law already says, with a link to every article; Regions to learn from; what we ask of the State, Regions, Municipalities and operators; the goals of a civic community; the share buttons. Legal duties and requests are in different parts. The buttons for X, Facebook, LinkedIn and email are plain links, with no social network scripts, and all carry the same text. Facebook does not accept a prewritten text: it shows the page's card, which has that text as its description (`og:description`). The text is fixed and the page uses no scripts. How many sites have declared power and electricity use is shown in "What's missing" and in the map panel. When a law changes, both pages and the reading date are updated together.

The old addresses `web/dati-aperti.html` and `web/open-data.html` stay as redirects: the anchors of the signals lead to the [criticality page](../algoritmi/criticita.md), everything else to the Manifesto. The OpenStreetMap guide is in [Contributing](../contribuire.md).

### List of sites

"Sites", in the top bar, opens the list of sites, which makes every site reachable even when its circle is covered by a larger one, with the keyboard and with a screen reader. Each row shows name, operator, estimated emissions with their range and the reliability label; name and operator enter only as text. Clicking a row or pressing Enter on it centres the map on the site and opens the card; on closing, focus returns to the row or, in windows under 1100 pixels, where list and card open one at a time, to the "Sites" button.

- Search by name and operator, ignoring case and accents.
- Filters by satellite result (only if the check was run), reliability of the estimate and mapping type. The filters apply to the map and to the legend counts too, and with the list closed the button says how many sites are shown, for example "Sites (12 of 72)".
- Sorting by estimated emissions, estimated IT power or name; sites without a name go last.
- Above the list: how many sites are shown out of the total and their sum, with the range calculated by `web/sums.js` with the same rule as `pipeline/analysis.py` (see [Analysis of the results](calcolo.md#analysis-of-the-results)); a test compares the two calculations. The page reads the assumptions from the summary, so the rule is not copied with other numbers. Without filters the sum is the total of the mapped sites: the national one also includes the unattributed power.
- The list shows 50 rows at a time, with a "Show more" button.
- Search, filters and sorting are kept in the address next to country and site, for example `#paese=IT&stato=coerente&tipo=building&ordine=nome`. Unexpected values are ignored and the search is cut at 80 characters.

Checked on 16 December 2026 with headless Chromium (Playwright) on the 71 Italian sites and on a synthetic file of 3000 sites: with 3000 sites a search, a change of filter or sorting and one more page take about 33 ms, redrawing included.

### Languages

The page is available in Italian and English. The switch is in the top bar. The language is chosen in this order: the `?lang=it` or `?lang=en` parameter in the address, the choice saved in the browser, the browser language (Italian if preferred, English otherwise). Changing language does not reload the page: it updates `<html lang>`, the number and date formats, country names and the map labels.

The interface texts are in `web/i18n/it.json` and `web/i18n/en.json`, with the same keys, and enter the page only through `textContent`. The pipeline writes the texts it produces in both languages: next to `method_note`, the summary has `method_note_en`; every source has `name_en` and, where needed, `license_en` and `attribution_en`; every satellite check reason has `reason_en`, and the on-site generation note has `note_en`. Italian stays the main field; with data produced before this change the English page shows the Italian text where the English one is missing. The methodology page exists as `metodologia.html` and `methodology.html`, linked to each other. The README, manifesto and data licence have their English version in the `.en.md` files, the `docs/` pages in `docs/en/`; the Italian text prevails until the translation is updated.

Tests check that the two dictionaries have the same keys and the same placeholders, that they contain no HTML, that every key used by the pages exists, and that no text in either language says that the satellite confirms or measures emissions.

### NO2 layer on the map

With "Air of the area" (issue #177) the map shows the monthly mean of the Sentinel-5P tropospheric NO2 column (issue #7). You choose the month. The box keeps in view the scale in µmol/m² and the fixed sentence: this is the air of the whole area, from traffic, heating and industry, not the data centers' emissions. Resolution and the full Copernicus attribution are in "More figures, sources and data". The layer sits below the site circles, which stay clickable.

The pipeline writes the images with `--no2-layer` (`pipeline/no2_layer.py`), which requires Copernicus credentials. The scheduled monthly run updates them when the credentials are there. The pipeline asks the Process API for one PNG per month over the country's box, already projected in Web Mercator like the map. The monthly mean is computed over all orbits with valid data, as in the check. The API serves the images from `/api/countries/XX/no2/YYYY-MM.png`, and the index from `/api/countries/XX/no2`.

- The browser never talks to Copernicus and receives no credentials or instance identifiers. The Content-Security-Policy does not change.
- The quota is used once per month and per country, not for every visitor. A month already written is not requested again. Only the last two months are re-read, if read in an earlier month.
- If the service does not answer, the images already written stay, even when the rendering has changed: new ones replace them only if they cover at least as many months. Without images the box says why the layer is missing, and the rest of the map works.

The scale is fixed, from 0 to 200 µmol/m², the same for every month, so two months can be compared by eye. The colours are reversed cividis, distinct from the circles. Up to 30 µmol/m² the image is transparent, then the opacity grows with the value: the map stays clean and the most loaded areas stand out. A transparent pixel can therefore be lightly loaded air or missing data. The transparency is written in the images: those generated before issue #113 also tint clean air, until they are generated again with `--no2-layer`.

The alternative considered was a WMS instance created in the Copernicus Data Space dashboard, with a relay in the API. It would have required a call to the service for every tile seen by every visitor, and an instance identifier to protect.

Costs measured on 23 December 2026: one month over Italy (250 × 326 pixels, about 5 km) costs 3.1 processing units and about 40 seconds. The twelve months written at every run therefore cost about 37 units at the first run, then about 6 a month.

**Terms of use, read on 23 December 2026.** Sentinel data are available "on a free, full and open basis" and are governed by the European Commission's legal notice (Copernicus Data Space terms, https://dataspace.copernicus.eu/terms-and-conditions, chapter 3; legal notice, https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). The legal notice allows reproduction, distribution, "communication to the public" and "adaptation, modification and combination with other data", within the law. Whoever publishes modified data must show the sentence "Contains modified Copernicus Sentinel data [Year]", which appears in the layer's legend, in the summary of sources and in the results package. The service FAQ says commercial services can also be built on the data (https://documentation.dataspace.copernicus.eu/FAQ.html). The terms forbid redistributing the web portal's material, such as the site's texts and images, not Sentinel data processed through the APIs. On the free quota they only forbid opening several accounts to get around it. The FAQ asks whoever uses the APIs in published work to cite the paper describing the service (Kovács et al., Scientific Data, 2026). For a written clarification there is the support form (https://helpcenter.dataspace.copernicus.eu/hc/en-gb/requests/new).

## Map background

The map uses MapLibre GL JS with vector tiles in PMTiles format: a single file, `data/tiles/basemap.pmtiles`, served by the same API and read by the page in pieces with HTTP Range requests. The style is Protomaps' grey one, plain, so that the coloured circles stay readable. Fonts and icons are in `web/vendor/basemaps/`. The page contacts no other domain.

The file is downloaded once with:

    make tiles

The command extracts Italy, up to zoom 12, from the public Protomaps build of 12 December 2026 (about 585 MB, not committed to the repository). Beyond zoom 12 MapLibre enlarges the same tiles, with less detail. Area, zoom and build are changed with `BBOX`, `MAXZOOM` and `PROTOMAPS_BUILD`. At zoom 13 the file weighs 1.2 GB, at zoom 14 2.3 GB.

The variable `DC_MONITOR_BASEMAP` chooses the background: `pmtiles` uses the file, `osm` the public tiles of tile.openstreetmap.org, `auto` (default) uses the file if it exists and otherwise the public tiles. Public tiles are for development only: the OpenStreetMap Foundation usage policy offers the service without guarantees, forbids bulk downloading and may block heavy users without notice. The Content-Security-Policy allows the tile.openstreetmap.org origin only in `osm` mode.

Known limit: the copied fonts cover the Latin alphabet only. Names in other alphabets, which appear outside Italy, are drawn with the system font and the browser console shows a warning for every missing range.
