# Registro open data

Il registro raccoglie, regione per regione, i dati aperti sui data center che abbiamo costruito. Una pubblica amministrazione può scaricarli, metterli nel proprio portale e aggiungere quelli che mancano.

## Le regioni

{{registro:regioni}}

Una regione che non è nell'elenco non ha data center nei nostri dati, che vengono da OpenStreetMap. Non vuol dire che non ne abbia: può prendere il file da completare di un'altra regione, tenere la prima riga e scrivere le proprie.

## Che cosa c'è già

- `sites.csv` e `sites.geojson`: i siti con tutto ciò che sappiamo. Potenza, consumi ed emissioni sono stime con la loro forbice, salvo dove una colonna dice che il dato è dichiarato.
- `sources.csv`: la fonte di ogni valore citato.
- `missing.csv`: che cosa manca a ogni sito, dove si è cercato e a chi chiederlo.
- `fields.csv`: che cosa vuol dire ogni colonna, in italiano e in inglese.

## Che cosa si può completare

`template.csv` ha una riga per sito. Le prime cinque colonne sono già scritte e servono a riconoscerlo. Le altre sono vuote: gestore, indirizzo, anno, potenza installata, consumo, PUE, acqua, generatori, superficie, data di apertura e fonte. Sono le voci della scheda nel [modello Word](https://agentengineering.it/dc-monitor/mappa/templates/richiesta-dati.docx).

Tre regole:

- vuoto vuol dire «non noto», mai zero;
- numeri senza separatore delle migliaia, con il punto per i decimali; date come AAAA-MM-GG;
- una riga per data center e per anno, con lo stesso `site_id` negli anni.

Quello che sappiamo da altre fonti non è già scritto nel file, perché l'ente lo ripubblicherebbe come dato proprio: sta in `sites.csv`, con la fonte in `sources.csv`.

## Come aprire i file

I CSV sono in UTF-8, con la virgola fra le colonne e il punto per i decimali. Con un doppio clic Excel in italiano può leggerli male.

- **LibreOffice:** all'apertura scegli UTF-8, separatore virgola, lingua inglese, e tipo testo per `municipality_code`, che altrimenti perde lo zero iniziale. Al salvataggio mantieni il formato.
- **Excel:** usa Dati > Da testo/CSV con origine UTF-8 e delimitatore virgola. Importa `municipality_code` come testo e i numeri con impostazioni locali inglesi. Dopo il salvataggio controlla il file: può contenere il punto e virgola fra le colonne e la virgola nei decimali.

## Come pubblicarlo in un portale CKAN

1. Crea un dataset e carica il file completato come risorsa CSV.
2. Scrivi licenza CC BY 4.0, frequenza annuale, temi ambiente ed energia, e il tuo ente come titolare.
3. Ogni anno aggiungi le righe nuove allo stesso indirizzo, senza togliere quelle vecchie.
4. [Segnalaci l'indirizzo](https://github.com/agent-engineering-studio/dc-monitor/issues). Un dato entra nella stima solo con la sua fonte e dopo il controllo di una persona.

Per i file già pronti c'è `catalog.ttl`, la descrizione nel profilo italiano dei cataloghi pubblici, [DCAT-AP_IT](https://docs.italia.it/italia/daf/linee-guida-cataloghi-dati-dcat-ap-it/it/stabile/index.html). Ha tutte le proprietà obbligatorie del profilo.

Un portale CKAN con le estensioni `ckanext-harvest` e `ckanext-dcat` può importarla da solo: si crea una sorgente di tipo «Generic DCAT RDF Harvester» con l'indirizzo della scheda, per esempio `https://agentengineering.it/dc-monitor/mappa/opendata/IT/IT-25/catalog.ttl`, e la configurazione `{"rdf_format": "text/turtle"}`. A ogni nuova lettura il dataset si aggiorna, senza doppioni.

Lo abbiamo provato il 26 dicembre 2026 su un CKAN 2.11 locale: le schede delle 10 regioni sono state importate con licenza, formati e parole chiave. Non l'abbiamo provato con l'estensione italiana `ckanext-dcatapit` né sul portale di un ente.

## Le licenze

**I nostri file** derivano da OpenStreetMap e sono sotto ODbL 1.0: chi li modifica e li ripubblica usa la stessa licenza e cita le [fonti](../licenza-dati.md).

**I dati che un ente aggiunge** sono suoi, e la licenza la sceglie l'ente. Per i nuovi dati aperti delle PA le [linee guida AgID](https://www.agid.gov.it/sites/default/files/repository_files/lg-open-data_v.1.0_1.pdf), al requisito 20, chiedono CC BY nell'ultima versione, oggi la 4.0.

Nel file da completare vengono da OpenStreetMap solo le prime cinque colonne, e vanno citate. Secondo le indicazioni della [OpenStreetMap Foundation](https://osmfoundation.org/wiki/Licence/Community_Guidelines/Substantial_-_Guideline) un estratto unico di meno di 100 elementi non è sostanziale; estrazioni ripetute però si sommano. Sono indicazioni della comunità, non un parere legale: in caso di dubbio l'ente può sostituire nome e Comune con i propri.

## Dove stanno i file

Gli indirizzi qui sopra non cambiano. Gli stessi file, con tutte le versioni passate, sono [nel repository](https://github.com/agent-engineering-studio/dc-monitor/tree/main/pages/data/opendata). Si aggiornano da soli quando si pubblicano nuovi dati, con gli stessi controlli della mappa: li compone `pipeline/opendata.py`.
