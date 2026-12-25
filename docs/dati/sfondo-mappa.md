# Sfondo della mappa

Sotto i cerchi dei data center c'è una mappa grigia con strade, città e confini. Non dice nulla sulle emissioni: serve a orientarsi. Viene da Protomaps, che trasforma i dati di OpenStreetMap in un unico file.

## In breve

- **Chi lo pubblica**: Protomaps, con dati di [OpenStreetMap](openstreetmap.md).
- **Indirizzo**: https://protomaps.com; le versioni giornaliere stanno in https://maps.protomaps.com/builds/
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: il comando del progetto scarica il file senza pagamenti né account.
- **Licenza**: ODbL 1.0 per i dati, con attribuzione «Protomaps © OpenStreetMap contributors». Stile BSD a tre clausole, caratteri Noto Sans con licenza SIL Open Font License, icone MIT.
- **Quanto spesso cambia**: la versione è fissata nel progetto. Cambia solo se qualcuno la aggiorna.
- **Letto il**: versione del 12 dicembre 2026.

## A che cosa serve qui

È lo sfondo, e non entra in alcun calcolo. Il formato PMTiles raccoglie le piastrelle della mappa (tiles, i riquadri che il browser disegna) in un solo file. La pagina ne legge a pezzi solo la parte che serve. Tutto arriva dalla stessa origine del sito: il browser non contatta altri domini.

Sopra lo sfondo ci sono i siti e, a richiesta, le immagini NO₂ di [Copernicus](copernicus.md). Come leggere la mappa è spiegato in [come funziona](../come-funziona.md).

## Come si ottiene

1. Serve Docker, un programma che esegue applicazioni in contenitori.
2. Scarica lo sfondo, indicando la data di una versione recente, per esempio quella di ieri. Protomaps conserva solo le versioni degli ultimi giorni: quella predefinita nel progetto, del 12 dicembre 2026, non si scarica più.

        make tiles PROTOMAPS_BUILD=AAAAMMGG

3. Il comando estrae l'Italia fino al livello di dettaglio 12, circa 585 MB, in `tiles/basemap.pmtiles` nella cartella dei dati. Il file non va nel repository.
4. Area, dettaglio e versione si cambiano con `BBOX`, `MAXZOOM` e `PROTOMAPS_BUILD`:

        make tiles PROTOMAPS_BUILD=AAAAMMGG MAXZOOM=13

## Come lo usa il progetto

Lo leggono [api/main.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/api/main.py), [web/app.js](https://github.com/agent-engineering-studio/dc-monitor/blob/main/web/app.js) e [scripts/build_pages.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/scripts/build_pages.py).

La variabile `DC_MONITOR_BASEMAP` sceglie lo sfondo:

- `auto`, il valore predefinito: usa il file se c'è, altrimenti le piastrelle pubbliche di OpenStreetMap;
- `pmtiles`: usa il file;
- `osm`: usa le piastrelle pubbliche di tile.openstreetmap.org, adatte solo allo sviluppo.

Il sito pubblico su GitHub Pages usa un estratto più leggero, fino al livello 10, circa 116 MB. È allegato alla release `basemap-20261212-z10` del repository, da cui il flusso di pubblicazione lo scarica. Oltre quel livello la mappa ingrandisce gli stessi disegni, con meno dettaglio. Con il tema scuro del sistema anche lo sfondo diventa scuro. La lingua delle etichette segue quella della pagina.

## Se manca

- Nell'applicazione in modalità `auto`, senza il file lo sfondo arriva da tile.openstreetmap.org. Il server ammette quell'indirizzo solo in questa modalità.
- In modalità `pmtiles` senza il file, o nella mappa statica costruita senza `--tiles`, restano i siti senza sfondo.
- Se il flusso di pubblicazione non riesce a scaricare il file, la costruzione si ferma.
- La stima e i dati non cambiano in nessun caso.

## Limiti

- È una fotografia a una data: una strada nuova non compare finché non si cambia versione.
- Il file a dettaglio pieno è troppo grande per GitHub Pages.
- Allo zoom 13 il file pesa 1,2 GB, allo zoom 14 2,3 GB.
- I caratteri inclusi coprono solo l'alfabeto latino. Gli altri nomi usano il carattere del sistema.
- I server pubblici di OpenStreetMap non offrono garanzie e possono bloccare chi ne fa un uso pesante.
