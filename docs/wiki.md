# Il progetto

**Italiano** · [English](en/wiki.md)

Quanto inquinano i data center italiani? dc-monitor lo **stima**, sito per sito, con dati pubblici e un conto che chiunque può rifare.

[Apri la mappa](https://agentengineering.it/dc-monitor/?lang=it){ .md-button .md-button--primary } [Come funziona](come-funziona.md){ .md-button }

## A che cosa serve

I data center consumano molta elettricità, e per i siti italiani non abbiamo trovato dati pubblici su quanta CO₂ ne deriva, sito per sito. Senza dati si può solo allarmare o rassicurare. Questo progetto serve a:

- **capire** l'ordine di grandezza, con un conto aperto e la sua incertezza;
- **vedere** che cosa manca nel proprio Comune o nella propria Regione;
- **chiedere** quei dati a chi li ha, con la legge da citare e un testo pronto.

È utile a chi abita vicino a un data center, a chi amministra un territorio, a chi fa informazione o ricerca.

## Stimato, misurato, dichiarato

Sulla scheda di ogni sito un'etichetta dice da dove viene il dato:

- **Stima nostra**: potenza, consumo ed emissioni di CO₂. È un calcolo, con la sua forbice. Non abbiamo trovato misure delle emissioni dei singoli siti.
- **Misurato dal satellite**: la vegetazione sul terreno e il biossido di azoto (NO₂) nell'aria. Mai la CO₂ del data center.
- **Dichiarato da una fonte**: per esempio il massimo di potenza scritto in un comunicato, con il collegamento.
- **Dato pubblico**: superficie da OpenStreetMap, intensità della rete da Ember e ISPRA.

## I numeri di oggi

- **{{s:sites}} siti** trovati su OpenStreetMap in Italia.
- **{{s:total_mtco2_y.central|2}} milioni di tonnellate di CO₂ all'anno**, stimate. La forbice va da {{s:total_mtco2_y.low|2}} a {{s:total_mtco2_y.high|2}}.
- **{{s:total_twh_y.central|1}} TWh di elettricità all'anno**, stimati. La forbice va da {{s:total_twh_y.low|1}} a {{s:total_twh_y.high|1}}.

Dati calcolati il {{s:generated_at|data}}.

## Una stima, non una misura

Un data center inquina soprattutto attraverso l'elettricità che consuma. Quelle emissioni escono dalle centrali che alimentano la rete, non dall'edificio, e nessun satellite le vede sopra il sito. Per questo il numero principale è una stima:

    emissioni = potenza IT × fattore di carico × PUE × 8760 ore × intensità della rete

Ogni numero porta la sua forbice e la sua etichetta di affidabilità.

I satelliti europei Copernicus controllano due ingredienti del conto: se sul terreno c'è davvero un edificio, e se l'aria attorno è cambiata dopo l'apertura, un confronto possibile solo per pochi siti. Possono smentire una stima o segnalarla come incompleta, non confermarne il valore.

I dati satellitari sono di Copernicus, il programma dell'Unione europea di osservazione della Terra: «Contains modified Copernicus Sentinel data». Questo progetto è indipendente: l'Unione europea non lo ha approvato né certificato. Vedi [Copernicus](dati/copernicus.md).

## Da dove cominciare

- **Vuoi capire i numeri?** [Come funziona](come-funziona.md) spiega il percorso dai dati al sito, con uno schema.
- **Vuoi rifare un conto a mano?** [Un sito passo per passo](algoritmi/esempio.md) mostra ogni passaggio su un caso vero.
- **Vuoi sapere da dove vengono i dati?** [Le fonti](dati/index.md) hanno una scheda ciascuna: indirizzo, licenza, ruolo nel calcolo.
- **Vuoi scaricare i dati?** [I file dei dati](dati/file.md) spiega ogni campo. Le parole tecniche sono nel [glossario](glossario.md).
- **Vuoi calcolare tutto da te?** La [guida](guida.md) accompagna nell'installazione. Le [chiavi](dati/chiavi.md) che servono sono gratuite.
- **Vuoi vedere solo il tuo territorio?** Sulla [mappa](https://agentengineering.it/dc-monitor/) scegli Regione, Provincia o Comune: totale ed elenco cambiano, e l'indirizzo si può condividere.
- **Vuoi sapere che cosa manca nel tuo territorio?** La pagina [Lacune](https://agentengineering.it/dc-monitor/mappa/lacune.html) dice a chi chiedere i dati e prepara il testo della richiesta.
- **Vuoi aiutare?** La pagina [Contribuire](contribuire.md) spiega come aggiungere un data center o segnalare una fonte.
- **Vuoi tutti i dettagli?** Sono nella [documentazione tecnica](riferimenti/calcolo.md) e nella pagina di [metodologia](https://agentengineering.it/dc-monitor/mappa/metodologia.html).

Il codice è aperto, con licenza MIT, [su GitHub](https://github.com/agent-engineering-studio/dc-monitor). I dati prodotti sono sotto [ODbL 1.0](licenza-dati.md). Gli impegni del progetto stanno nel [manifesto](https://agentengineering.it/dc-monitor/mappa/manifesto.html).

*Contains modified Copernicus Sentinel data. Siti: © OpenStreetMap contributors, ODbL. Intensità della rete: Ember, CC BY 4.0, via Our World in Data.*
