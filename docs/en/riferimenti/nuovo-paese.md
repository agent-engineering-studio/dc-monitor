# Adding a country

The calculation already works for any country mapped on OpenStreetMap. This page explains what to add so that the estimate has a comparison, totals by region and letters citing the right laws. The example is France, the first country added after Italy.

Every value comes with its source, licence and reading date, and a person approves it in the pull request. If a source cannot be found, the field stays empty and we write where we looked: not found does not mean there is none.

## 1. Try the calculation

    python -m pipeline.run --country FR --out /path/to/a/trial/folder

The command reads OpenStreetMap and the grid carbon intensity, the same for every site in the country. Without a national total the estimate is not calibrated, and the page says so.

## 2. Look for the national power total

It goes in `data_reference/national_it_mw.csv`. Before writing it, check three things:

- that it covers **the whole country**, not just some operators;
- that it is **IT power**, not total electrical power or connection requests;
- which year it refers to.

If there is none, leave `it_mw` empty and write in `note` where you looked, with the date in `read_at`. This is what happened in France: the figure we found covered only 23 operators.

## 3. Look for official consumption figures

It goes in `data_reference/national_consumption.csv`, with range, year, perimeter, source, licence and the sentence copied word for word. The map shows it next to the estimate, but the calculation does not read it. Do not use it to work out the power: the result would depend on our own assumptions. If the sources disagree, add them all, one row each, as for France. If there is none, add no rows.

## 4. Generate the region boundaries

    python -m pipeline.boundaries.genera ne_10m_admin_1_states_provinces.geojson FR

The input file is described in [Region boundaries](../dati/confini.md). Check that the codes are ISO 3166-2, the same ones written in the sites: Natural Earth sometimes uses others, and the corrections are in `ISO_CODES` inside `genera.py`. Add the country to the tests in `tests/test_boundaries.py`.

Sites on the coast or on a border may fall outside the outline: the analysis counts them as "non attribuito" (not assigned).

If the country has distant territories on another power grid, add the box of its main part to `MAINLAND` in `pipeline/config.py`: sites outside it do not enter the estimate, and the summary says how many there are.

## 5. Grid carbon intensity by region

This is optional. It needs an official, reusable source, like [ISPRA](../dati/ispra.md) for Italy. Without one, every site uses the national value and the page says so. For France we have not looked for it.

## 6. Write laws, bodies and letters

The pack is `web/countries/XX.json`. Copy `EU.json`, or `other.json` outside the Union, and then:

- read every law on an official page and write the date in `checked_at`. A law you could not read does not go in the letter;
- write the explanations in Italian and English, the letters in the country's language (`lang`), and have them checked by someone who knows it;
- if a letter has to be split by province, use `"by": "province"`. With `party` and `skipped` you give the local name, for example "Département";
- add a register in `registers` only if you have its official page;
- add the code to `PACKS` in `web/gaps.js` and the country's official websites in `tests/test_gaps_page.py`.

## 7. Check and publish

Run the tests and look at the map and the "Gaps" page in both languages. In the pull request, list the sources and everything you could not verify.

Publishing the country on the website is a separate choice: the project's maintainer makes it, after looking at the data.
