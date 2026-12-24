# dc-monitor

**Italiano** · [English](en/index.md)

dc-monitor mappa i data center italiani presenti su OpenStreetMap, ne **stima** le emissioni dovute all'elettricità che consumano e usa i satelliti del programma europeo Copernicus come verifica. Il codice è aperto, con licenza MIT; i dati prodotti sono sotto ODbL 1.0.

[Apri la mappa](https://agentengineering.it/dc-monitor/mappa/){ .md-button .md-button--primary } [Metodologia e limiti](https://agentengineering.it/dc-monitor/mappa/metodologia.html){ .md-button }

## Una stima, non una misura

Un data center inquina soprattutto attraverso l'elettricità che consuma. Quelle emissioni escono dalle centrali che alimentano la rete, non dall'edificio, e nessun satellite le vede sopra il sito. Per questo il numero principale è una stima, con un conto che chiunque può rifare:

    emissioni = potenza IT × fattore di carico × PUE × 8760 ore × intensità della rete

Ogni numero porta la sua forbice e la sua etichetta di affidabilità. Le ipotesi sono dichiarate, una per una, nella [documentazione tecnica](readme.md).

## Che cosa fa il satellite

Copernicus non conferma le tonnellate stimate: controlla due ingredienti del conto e può smentirli.

- **Sentinel-2** dice se dentro l'impronta mappata c'è un edificio o terreno vegetato, e da quando la vegetazione è sparita.
- **Sentinel-5P** confronta il biossido di azoto sopra il sito con lo sfondo della regione, prima e dopo l'apertura: un aumento è l'indizio di una combustione sul posto che la stima dalla rete non contiene.

Ogni sito riceve uno di quattro stati: coerente, sottostimato, smentito, non verificabile. Il satellite può azzerare una stima o segnalarla come incompleta, mai certificarne il valore.

## La mappa di questo sito

La [mappa](https://agentengineering.it/dc-monitor/mappa/) è in sola lettura: mostra i risultati per l'Italia, presi dall'ultima istantanea approvata da una persona, con la verifica Copernicus e il livello NO2 di Sentinel-5P. La data di ogni fonte è nel piè di pagina della mappa. La versione completa esegue i calcoli e si installa con Docker [sul proprio computer](readme.md#come-si-esegue) o [su un server](readme.md#messa-in-esercizio): aggiunge altri paesi, lo storico di ogni esecuzione e l'intensità oraria della rete con un token ENTSO-E personale e il dialogo con Claude sui dati, tramite un server MCP locale. La [guida](guida.md) accompagna passo per passo.

## Per approfondire

- [Guida](guida.md): installare la versione completa, fare il primo calcolo, collegare Claude.
- [Documentazione tecnica](readme.md): modello, fonti, verifica Copernicus, limiti, installazione.
- [Manifesto](manifesto.md): gli impegni del progetto.
- [Licenza dei dati](licenza-dati.md): attribuzioni richieste da ogni fonte.
- [Codice su GitHub](https://github.com/agent-engineering-studio/dc-monitor) e [roadmap](https://github.com/agent-engineering-studio/dc-monitor/issues/15).

*Contains modified Copernicus Sentinel data. Siti: © OpenStreetMap contributors, ODbL. Intensità della rete: Ember, CC BY 4.0, via Our World in Data.*
