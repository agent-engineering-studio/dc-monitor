# Siti noti

Sono due piccoli elenchi di data center di cui si sa qualcosa da altre fonti. Il primo serve a capire quanti ne mancano sulla mappa. Il secondo, con la storia di alcuni siti, serve a mettere alla prova le regole del satellite. Nessuno dei due aggiunge potenza alla stima.

## In breve

- **Chi lo pubblica**: Wikidata, una base di dati libera legata a Wikipedia, per il primo elenco. Comunicati, stampa ed elenchi di settore per il secondo.
- **Indirizzo**: https://www.wikidata.org/ e https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/calibration_sites.csv
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento.
- **Licenza**: Wikidata è CC0 1.0, cioè libera senza condizioni. Le date di taratura sono citate ciascuna con la sua fonte.
- **Quanto spesso cambia**: quando qualcuno rilancia il comando di Wikidata o aggiunge righe a mano.
- **Letto il**: Wikidata 16 dicembre 2026; date di taratura 23 dicembre 2026, gestori 25 dicembre 2026.

## A che cosa serve qui

**Copertura.** [known_sites.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/known_sites.csv) si confronta con [OpenStreetMap](openstreetmap.md). Nell'istantanea i siti noti sono {{s:coverage.known|0}}: {{s:coverage.presente|0}} presenti, {{s:coverage.generico|0}} generici (c'è un edificio senza il tag da data center) e {{s:coverage.assente|0}} assenti.

**Taratura.** [calibration_sites.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/calibration_sites.csv) contiene 60 dati su 25 siti: gestore, inizio lavori, entrata in esercizio, potenza, uso del suolo precedente. Serve a controllare le soglie di [Copernicus](copernicus.md). Dove la fonte indica il mese di entrata in esercizio, quella data entra anche nel confronto NO₂.

**Gestore e apertura.** Dallo stesso file la scheda di un sito prende il gestore e la data di apertura, con il collegamento alla fonte. Stanno accanto a ciò che dice OpenStreetMap, mai al suo posto. Se il legame fra la fonte e l'edificio è una nostra deduzione, la scheda scrive «forse» e il gestore resta fra i dati che mancano.

Il calcolo è in [come funziona](../come-funziona.md).

**Perché non PeeringDB.** È un elenco molto più ampio, ma i suoi termini d'uso, letti il 16 dicembre 2026, vietano di riprodurre o passare a terzi i dati senza un permesso scritto.

## Come si ottiene

1. Aggiorna le voci di Wikidata, senza chiavi (oggi il comando conosce solo l'Italia):

        python -m pipeline.coverage --refresh-wikidata IT

2. Altre righe si aggiungono a mano, con fonte https, licenza e data di lettura.
3. Esegui la pipeline:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

   Per aggiungere solo gestori, aperture e potenze citate a dati già calcolati, senza rifare la stima:

        python -m pipeline.cited --country IT

   Il comando aggiorna i file, cioè ciò che va sul sito. Una mappa locale che legge dalla base di dati li mostra dal calcolo successivo.

4. Il confronto va in `candidates_IT.json` e nel campo `coverage` del riepilogo.
5. Per ripetere la taratura, senza rete:

        python -m scripts.calibrate_rules

## Come lo usa il progetto

I moduli sono [coverage.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/coverage.py) e [calibration.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/calibration.py).

Un sito noto è:

- **presente** se c'è un data center OpenStreetMap entro {{c:COVERAGE.match_near_m|0}} m, o entro {{c:COVERAGE.match_far_m|0}} m con almeno il {{c:COVERAGE.name_min_similarity|%}} delle parole di nome o operatore in comune;
- **generico** se c'è solo un edificio o un'area senza quel tag entro {{c:COVERAGE.generic_m|0}} m;
- **assente** negli altri casi. Se c'è un data center vicino con un altro nome, è segnato da controllare.

Gli oggetti generici si cercano solo quando la pipeline legge OpenStreetMap dal vivo.

Il secondo file ha per ogni dato la frase copiata alla lettera. La raccolta del 23 dicembre 2026 è stata fatta da un modello linguistico che ha letto le fonti; solo alcune citazioni sono segnate come ricontrollate sulla pagina. La taratura usa anche 12 controlli negativi: campi, parcheggi e capannoni che non sono data center.

## Se manca

- Senza `known_sites.csv`, o senza righe per un paese, non c'è il blocco di copertura né il file dei candidati. La stima non cambia.
- Senza `calibration_sites.csv`, il confronto NO₂ usa come apertura il mese in cui Sentinel-2 vede sparire la vegetazione, che indica l'inizio dei lavori.
- Se gli oggetti generici non si leggono, compare un avviso e il confronto prosegue senza.

## Limiti

- Due siti noti non dicono nulla sulla copertura reale.
- I candidati non si copiano in OpenStreetMap in automatico: li corregge una persona che ha verificato il sito.
- Alcune fonti di taratura sono schede di elenchi, più deboli di un comunicato.
- Molte potenze in quel file sono obiettivi o non sono dette potenza IT: non entrano nella stima.
- Per un'idea dei dati che la stima usa davvero, vedi [potenze dichiarate](potenze-dichiarate.md).
