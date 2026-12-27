# dc-monitor

**Italiano** · [English](README.en.md)

Quanta CO₂ emettono i data center? Nessuno lo pubblica. dc-monitor li mappa con dati aperti, ne **stima** le emissioni con ogni ipotesi in chiaro, e dice quali dati mancano e a chi chiederli. Si comincia dall'Italia; il metodo si può applicare ad altri paesi, tranne per ora quelli con più zone di rete, come gli Stati Uniti.

[![Apri la mappa](docs/immagini/apri-mappa.svg)](https://agentengineering.it/dc-monitor/)

![Mappa dei data center in Italia con il totale stimato e la sua forbice](docs/immagini/mappa-it.jpg)

## A che cosa serve

A capire l'ordine di grandezza delle emissioni, a vedere quali dati mancano nel proprio territorio e a chiederli a chi li ha. È pensato per chi abita vicino a un data center, chi amministra, chi fa informazione o ricerca.

Ogni dato dice da dove viene:

- **stimato da noi**: potenza, consumo ed emissioni di CO₂, con la forbice;
- **misurato dal satellite**: vegetazione sul terreno e NO₂ nell'aria, mai la CO₂ del data center;
- **dichiarato da una fonte**: per esempio un massimo di potenza in un comunicato.

## Che cosa trovi

- **La mappa.** Ogni data center italiano presente su OpenStreetMap, con le emissioni stimate, la forbice e l'affidabilità. Si può scegliere una Regione, una Provincia o un Comune e condividerne l'indirizzo.
- **La scheda di un sito.** Che cosa è stimato, che cosa ha misurato il satellite, che cosa dichiara una fonte, quali dati mancano e chi può darli.
- **[Cosa manca](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html).** Che cosa sappiamo e che cosa no, con grafici: quali dati ci sono, chi ha quelli che mancano e quanto cambierebbero la stima, per tutto il paese, un territorio o un sito.
- **[Come funziona](https://agentengineering.it/dc-monitor/come-funziona/).** Le fonti, gli algoritmi e un sito calcolato passo per passo.

![Scheda di un sito: ogni dato dice se è una stima, una misura del satellite o una dichiarazione](docs/immagini/scheda-it.jpg)

![Pagina «Cosa manca»: per ogni dato quanti siti lo hanno e a che punto è la ricerca](docs/immagini/cosa-manca-it.jpg)

## Che cosa questi numeri non sono

Le emissioni sono **stimate, mai misurate**. Il satellite Copernicus controlla se il terreno risulta costruito e, per i siti più grandi, se l'aria della zona è cambiata dopo l'apertura: può smentire una stima o segnalarla come incompleta, non confermarla. La potenza dei singoli siti quasi mai è pubblica, quindi il valore di un sito è molto più incerto del totale nazionale. Servono i dati dei gestori e degli enti pubblici: la pagina «Cosa manca» esiste per questo.

I dati satellitari vengono da [Copernicus](https://agentengineering.it/dc-monitor/dati/copernicus/), il programma dell'Unione europea di osservazione della Terra: Sentinel-2 per il terreno, Sentinel-5P per l'aria. Il progetto è indipendente e l'Unione europea non lo ha approvato né certificato.

## Provarlo sul tuo computer

Serve Docker. In pochi minuti hai la mappa con i dati calcolati da te:

    cp .env.example .env    # scegli almeno DC_MONITOR_DB_PASSWORD
    make run                # la mappa è su http://127.0.0.1:8000

La [guida](https://agentengineering.it/dc-monitor/guida/) accompagna passo per passo, comprese le chiavi gratuite e il collegamento a Claude.

### Su un Mac, con Colima e Claude

È la stessa applicazione che gira su un server: mappa, base di dati, worker e server MCP. Sta in una macchina virtuale sul disco esterno e si accende solo quando serve. La prima volta segui [Mac con Colima e disco esterno](https://agentengineering.it/dc-monitor/guida/#mac-con-colima-e-disco-esterno-facoltativo): si installa Colima e si scrivono `DATA_ROOT` e `DC_MONITOR_COLIMA=1` in `.env`.

1. **Accendi**, con il disco collegato, dalla cartella del progetto. Basta un comando:

        make mac-start

    Costruisce l'applicazione dal codice che hai nella cartella, la avvia e controlla che rispondano mappa, API e server per Claude. Rifà il calcolo dell'Italia solo se serve: dati mancanti o del mese scorso, ultimo calcolo fallito, codice della stima o fonti cambiati. Il calcolo prosegue da solo, può richiedere venti minuti o più e riporta il report in bozza.

2. **Apri la mappa** su http://127.0.0.1:8000. Se è in corso un calcolo mostra i dati che ci sono: ricarica la pagina quando finisce. Su https://localhost passi dal proxy, come su un server: il certificato è locale e il browser avvisa.

3. **Collega Claude Code**, una volta sola, con l'applicazione accesa:

        claude mcp add --transport http --scope user dc-monitor http://127.0.0.1:8765/mcp
        claude mcp get dc-monitor

    Poi apri una nuova sessione con `claude` e scrivi `/mcp` per vedere se `dc-monitor` è collegato. Prova con «Quanto emettono i data center italiani, e con quale forbice?» oppure «Quali siti hanno una potenza dichiarata, e da quale fonte?». Claude legge e propone, ma non approva nulla. Per Claude Desktop vedi la [guida](https://agentengineering.it/dc-monitor/guida/#claude-desktop).

4. **Spegni**, sempre prima di espellere il disco. Dati e base di dati restano:

        make mac-stop

Se qualcosa non parte, `make logs` mostra i registri. `make site-status` dice a che punto è il calcolo. Se dc-monitor è su un server, Claude si collega nello stesso modo attraverso un [tunnel SSH](https://agentengineering.it/dc-monitor/guida/#5-se-dc-monitor-e-su-un-server).

## Documentazione

- [Il calcolo nei dettagli](https://agentengineering.it/dc-monitor/riferimenti/calcolo/): fonti, formule, ipotesi, limiti.
- [Verifica, criticità e prove](https://agentengineering.it/dc-monitor/riferimenti/verifica/): che cosa controlla il satellite e che cosa è stato provato.
- [Installazione ed esercizio](https://agentengineering.it/dc-monitor/riferimenti/installazione/): comandi, chiavi, server, zona geografica.
- [Archivio, lavori, report e pubblicazione](https://agentengineering.it/dc-monitor/riferimenti/servizi/): base di dati, worker, server MCP, sito.
- [Interfaccia](https://agentengineering.it/dc-monitor/riferimenti/interfaccia/) e [licenze e controlli del codice](https://agentengineering.it/dc-monitor/riferimenti/progetto/).

I testi stanno in `docs/`, le ipotesi numeriche in `pipeline/config.py`.

## Partecipare

Il modo più utile è aggiungere o correggere un data center su OpenStreetMap: la guida [Contribuire](https://agentengineering.it/dc-monitor/contribuire/) spiega come. Un errore nei dati si segnala con [questo modulo](https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml). Lo stato dei lavori è nella [Roadmap](https://github.com/agent-engineering-studio/dc-monitor/issues/15), gli impegni del progetto nel [manifesto](https://agentengineering.it/dc-monitor/mappa/manifesto.html).

## Licenze

Codice MIT. Dati prodotti ODbL 1.0, con le attribuzioni elencate nella [licenza dei dati](LICENZA_DATI.md). © OpenStreetMap contributors. Contains modified Copernicus Sentinel data.
