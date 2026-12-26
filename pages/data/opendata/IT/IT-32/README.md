# Data center: Trentino-Alto Adige/Südtirol

Dati del 2026-12-26. Siti: 2. [English below](#english)

## Da scaricare

- [sites.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-32/sites.csv) e [sites.geojson](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-32/sites.geojson): i siti con tutto ciò che sappiamo. Potenza, consumi ed emissioni sono **stime**, con valore basso, centrale e alto, salvo dove una colonna dice che il dato è dichiarato.
- [sources.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-32/sources.csv): la fonte di ogni valore citato.
- [missing.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-32/missing.csv): che cosa manca a ogni sito e a chi chiederlo.
- [fields.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-32/fields.csv): che cosa vuol dire ogni colonna.

## Da completare

[template.csv](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-32/template.csv) ha una riga per sito. Le prime cinque colonne sono già scritte e servono a riconoscerlo; le altre sono per chi ha i dati.

1. Compila ciò che sai. **Vuoto vuol dire «non noto», mai zero.** Numeri senza separatore delle migliaia, con il punto per i decimali. Prima leggi [come aprire i file](#aprire-i-file).
2. Aggiungi una riga per ogni data center che manca, lasciando vuoti `site_id` e `osm_url`.
3. Pubblicalo nel tuo portale con licenza CC BY 4.0, frequenza annuale, temi ambiente ed energia.
4. [Segnalaci l'indirizzo](https://github.com/agent-engineering-studio/dc-monitor/issues): un dato entra nella stima solo con la fonte e dopo il controllo di una persona.

## Aprire i file

I CSV sono in UTF-8, con la virgola fra le colonne e il punto per i decimali. Con un doppio clic Excel in italiano può leggerli male.

- **LibreOffice:** all'apertura scegli UTF-8, separatore virgola, lingua inglese, e tipo testo per `municipality_code`. Al salvataggio mantieni il formato.
- **Excel:** usa Dati > Da testo/CSV con origine UTF-8 e delimitatore virgola. Importa `municipality_code` come testo e i numeri con impostazioni locali inglesi. Dopo il salvataggio controlla il file: può contenere il punto e virgola fra le colonne e la virgola nei decimali.

## Licenza

I file di dc-monitor derivano da OpenStreetMap e sono sotto [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/): © OpenStreetMap contributors, elaborazione dc-monitor. Contengono dati Copernicus Sentinel modificati (2018-2026). Le altre fonti sono elencate [qui](https://agentengineering.it/dc-monitor/licenza-dati/).

In `template.csv` vengono da OpenStreetMap solo le prime cinque colonne: citalo. I dati che aggiungi sono tuoi e la licenza la scegli tu; per i nuovi dati delle PA le linee guida AgID chiedono CC BY 4.0. Non è un parere legale.

[catalog.ttl](https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-32/catalog.ttl) descrive questi file nel profilo DCAT-AP_IT, per i cataloghi che lo importano, come CKAN.

## English

Data of 2026-12-26. Sites: 2. `sites.csv` and `sites.geojson` hold what we know: power, energy and emissions are **estimates** with a low, central and high value, unless a column says the figure is declared. `sources.csv` gives the source of each cited value, `missing.csv` what is missing and `fields.csv` the meaning of each column. Values in words are in Italian.

`template.csv` is for whoever holds the data: one row per site, the first five columns already written.

1. Fill in what you know. **Empty means "not known", never zero.** Numbers without a thousands separator, with a point for decimals.
2. Add a row for each missing data center, leaving `site_id` and `osm_url` empty.
3. Publish it on your own portal under an open licence such as CC BY 4.0, once a year.
4. [Tell us the address](https://github.com/agent-engineering-studio/dc-monitor/issues): a figure enters the estimate only with its source and after a person has checked it.

The CSV files are in UTF-8, with commas between columns. When importing them, read `municipality_code` as text, or it loses its leading zero.

Our files are under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), © OpenStreetMap contributors. They contain modified Copernicus Sentinel data (2018-2026). The other sources are listed [here](https://agentengineering.it/dc-monitor/en/licenza-dati/). In `template.csv` only the first five columns come from OpenStreetMap: credit it. The data you add are yours and you choose the licence. This is not legal advice.
