# L'analisi dei risultati

Dopo la stima, il programma si fa alcune domande. Dove si concentrano le emissioni? Quale ipotesi pesa di più? Quali valori sembrano strani? Che cosa è cambiato dall'ultima volta?

## Dove si concentrano

Le stime si sommano per regione, operatore, tipo di mappatura e affidabilità. Un sito senza operatore o fuori da ogni regione va nella voce «non attribuito», così la somma torna sempre.

- I primi {{a:concentration.top}} siti fanno il **{{a:concentration.share|%}}** delle emissioni stimate dei siti sulla mappa.
- La prima regione è {{a:by_region.0.label}}, con {{a:by_region.0.sites}} siti e il **{{a:by_region.0.share|%}}** della potenza stimata.

I nomi degli operatori si confrontano senza maiuscole, accenti e forma societaria: «Aruba S.p.A.» e «aruba spa» sono lo stesso. Molti siti però non hanno un operatore su OpenStreetMap, quindi la somma per operatore dice ancora poco.

## Quale ipotesi pesa di più

Si cambia un'ipotesi alla volta, dal valore basso a quello alto, e si tengono le altre al centro.

- **Fattore di carico e PUE** spostano il totale: il risultato cresce nella stessa proporzione.
- **Densità, copertura dei campus e potenza dei punti** non spostano la potenza totale, che è fissata, e cambiano di circa l'1% le emissioni totali, perché le regioni hanno reti diverse. Spostano la divisione fra i siti.
- **Senza calibrazione** la densità diventa l'ipotesi più importante, e il totale sarebbe molto più basso.

La copertura dei campus si prova dal {{c:ANALYSIS.campus_coverage_bounds.0|%}} al {{c:ANALYSIS.campus_coverage_bounds.1|%}}, solo in questa analisi.

## I valori da ricontrollare

Il programma segnala alcuni casi a chi legge. Non toglie siti e non corregge nulla.

- Potenza dalla sola geometria oltre {{c:ANALYSIS.raw_mw_max|0}} MW.
- Impronta oltre {{c:ANALYSIS.footprint_m2_max|0}} m²: forse il poligono è un terreno, non un edificio.
- Due siti a meno di {{c:ANALYSIS.near_sites_m|0}} m: forse sono lo stesso, disegnato due volte.
- Operatore mancante.

## Che cosa è cambiato

Ogni calcolo si confronta con il precedente: siti nuovi, siti spariti, siti con emissioni stimate cambiate di oltre il {{c:ANALYSIS.change_min|%}}, siti che cambiano stato di verifica.

C'è poi un secondo controllo, prima della pubblicazione. Se il numero di siti cambia di oltre il {{c:PUBLISH.max_sites_change|%}}, se il totale delle emissioni cambia di oltre il {{c:PUBLISH.max_total_change|%}} o se sparisce la verifica dal satellite, il programma si ferma finché una persona non ha letto le differenze.

## Quanti siti mancano dalla mappa

Un elenco di data center noti da altre fonti si confronta con OpenStreetMap. Oggi l'elenco ha solo {{s:coverage.known}} siti, e non basta a dire quanto la mappa sia completa. La scheda [siti noti](../dati/siti-noti.md) spiega le regole del confronto.

## Nel codice

Tutto è calcolo, senza modelli linguistici: [analysis.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/analysis.py), [coverage.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/coverage.py) e, per la pubblicazione, [publish.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/publish.py). Soglie in `ANALYSIS`, `COVERAGE` e `PUBLISH`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

## Limiti

- L'analisi non corregge gli errori della stima: li rende visibili.
- Un sito che cambia molto può dipendere da una correzione su OpenStreetMap, non da un cambiamento reale.
