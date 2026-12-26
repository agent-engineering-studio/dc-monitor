# Archivio, lavori, report e pubblicazione

Le parti che conservano i dati, li aggiornano e li portano sul sito.

## Archivio PostGIS e storico

Con un database PostGIS la pipeline conserva ogni esecuzione invece di sovrascrivere i file (issue #10). La stringa di connessione arriva solo dall'ambiente, nella variabile `DC_MONITOR_DATABASE_URL`; senza, tutto funziona sui file come prima. Con Docker Compose la base di dati è già collegata, e `make pipeline COUNTRY=IT NATIONAL_MW=609` scrive sia lì sia nei file. Con un PostGIS proprio:

    export DC_MONITOR_DATABASE_URL=postgresql://UTENTE:PASSWORD@HOST:5432/dcmonitor
    python -m pipeline.run --country IT --national-mw 609                  # scrive sul database
    python -m pipeline.run --country IT --national-mw 609 --export-files   # e anche sites_IT.geojson e summary_IT.json

Lo schema sta in `db/migrations/`, file SQL applicati in ordine e registrati in `schema_migrations`: una migrazione già applicata non si riesegue. Le tabelle:

- `run`: un'esecuzione per paese, con ipotesi, regole della verifica, fonti con le loro date e riepilogo completo. Ogni stima conservata si può riprodurre;
- `site`: il sito OSM con impronta, centroide, tipo, nome, operatore, prima e ultima esecuzione in cui compare. Indici spaziali su impronta e centroide;
- `estimate`: potenza, energia ed emissioni con forbice e affidabilità, per sito ed esecuzione;
- `verification`: stato ed esito dei due controlli satellitari, per sito ed esecuzione;
- `observation` e `observation_month`: le serie mensili NDVI e NO2 lette da Copernicus e i mesi già chiesti al servizio, con la data della lettura. Una nuova esecuzione chiede solo i mesi mancanti (vedi [Aggiornamento mensile della verifica](verifica.md#aggiornamento-mensile-della-verifica-e-pacchetto-dei-risultati)). La migrazione `002_observation_month` ha sostituito `observation_period`, riportandone i periodi come mesi;
- `run_log`: il registro delle esecuzioni pianificate.

Il livello di accesso è `pipeline/store.py`, con `asyncpg`, senza ORM e con interrogazioni sempre parametrizzate. Con il database l'API legge siti e riepiloghi dall'ultima esecuzione e aggiunge:

- `/api/countries/{paese}/history`: il totale del paese a ogni esecuzione;
- `/api/sites/{id}/history`: la stima con forbice, l'affidabilità e lo stato di verifica di un sito a ogni esecuzione;
- `/api/sites?bbox=ovest,sud,est,nord`: i siti dell'ultima esecuzione di ogni paese dentro un riquadro, per la mappa mondiale. Funziona anche senza database, leggendo i file.

La mappa mostra la variazione rispetto all'esecuzione precedente, presa dal database o dal file dei siti precedente: una riga di «Altri numeri, fonti e dati» conta i siti nuovi, i cambi di stato di verifica e i siti scomparsi da OSM; i siti cambiati hanno un anello azzurro; un filtro dell'elenco li isola e la scheda dice che cosa è cambiato. Al primo giro nessun sito è «nuovo».

I test dell'archivio girano contro un PostGIS avviato in contenitore, mai contro un servizio remoto: partono solo con `DC_MONITOR_TEST_DATABASE_URL`, creano un database con nome casuale e lo eliminano alla fine. In integrazione continua il PostGIS è un servizio del job di test. In locale, su un Mac con processore ARM, l'immagine ufficiale `postgis/postgis` va avviata con `--platform linux/amd64`.

Lo schema può ancora cambiare: ogni modifica passa da una nuova migrazione.

## Worker e coda dei lavori (issue #89)

Con la base di dati i giri li pianifica ed esegue `pipeline/worker.py`: in Docker Compose è il servizio `worker`, che prende il posto di `scheduler`. I lavori stanno in una coda in PostGIS (tabella `job`, migrazione `004_job`) e ne gira uno alla volta: un blocco consultivo di PostgreSQL impedisce a un secondo worker di lavorare sulla stessa base di dati.

I tipi di lavoro:

- `paese`, ogni mese dal giorno 1 alle 3 UTC, uno per ogni paese di `SCHEDULE_COUNTRIES`: OpenStreetMap, verifica Copernicus (secondo le credenziali o il [pacchetto dei risultati](verifica.md#aggiornamento-mensile-della-verifica-e-pacchetto-dei-risultati)), immagini NO2 (solo con le credenziali), analisi e bozza del report. L'esito va anche nella tabella `run_log` e in `run_log.jsonl`, nella cartella dei dati;
- `ember`, ogni anno dal 1° ottobre: riscarica il dataset dell'intensità carbonica; se il file nuovo non ha i dati attesi resta il precedente;
- `riferimenti`, ogni anno dal 1° ottobre: controlla se `data_reference/regional_ci_IT.csv` (fattori ISPRA) e le medie ENTSO-E per zona coprono l'ultimo anno intero, e dice che cosa aggiornare. Non modifica nulla;
- `entsoe`, ogni anno dal 1° ottobre e solo nella modalità personale: calcola le medie dell'ultimo anno intero e le scrive come proposta in `<dati>/proposals/zonal_IT_<anno>.json`. Se una zona non si legge, non propone nulla.

Il worker non approva mai un report e non scrive in `data_reference/`: le medie proposte le porta lì una persona dopo averle controllate, e i fattori ISPRA si aggiornano a mano, insieme a `REGIONAL_CI` in `pipeline/config.py`. Ogni lavoro `paese` che arriva a scrivere la bozza sostituisce il report dei dati precedenti, che va riletto e riapprovato. Se era approvato, il worker ne conserva prima una copia in `<dati>/reports_approved/`; il comando `python -m pipeline.report` lanciato a mano invece non lo fa.

Se il giorno previsto la macchina è spenta, il lavoro parte alla riaccensione, finché dura il periodo: il mese per `paese`, l'anno per i lavori annuali. I periodi già chiusi non si recuperano. Lo stesso periodo non si pianifica due volte, qualunque sia stato l'esito.

Gli stati sono `in coda`, `in corso`, `ok`, `parziale`, `errore` e `annullato`, con un messaggio e il risultato. `parziale` indica per esempio un paese saltato o dati aggiornati senza la bozza del report. Si riprova solo dopo un `errore`: fino a 5 tentativi, con 1, 6, 24 e 48 ore di attesa. Con un arresto ordinato il lavoro in corso torna in coda e il tentativo non conta; conta solo un'interruzione brusca.

Sullo stesso paese gira una pipeline alla volta: il caricamento iniziale del sito, `make pipeline` e il worker si aspettano a vicenda.

Con Compose avviato la coda si usa così:

    make jobs                              # gli ultimi lavori
    make job KIND=paese COUNTRY=IT         # accoda un lavoro (KIND: paese, ember, riferimenti, entsoe)

Con `DC_MONITOR_DATABASE_URL` impostata si usa direttamente il modulo:

    python -m pipeline.jobs add --kind paese --country IT
    python -m pipeline.jobs list
    python -m pipeline.jobs show 12        # dettaglio, con messaggio e risultato
    python -m pipeline.jobs cancel 12      # solo se è ancora in coda

La coda e la pipeline funzionano senza alcun modello linguistico: la bozza del report scritta dal worker usa solo i testi fissi.

Senza base di dati resta `python -m pipeline.scheduler --countries IT,FR`: un giro al mese, il primo giorno alle 3 UTC (`SCHEDULE` in `pipeline/config.py`), con l'esito in `data/run_log.jsonl`. Con `--once` fa un solo giro, per esempio da cron.

## Server MCP locale (issue #90)

Il servizio `mcp` di Docker Compose (`pipeline/mcp_server.py`) fa usare i dati del progetto a un assistente come Claude, tramite il protocollo MCP. Parte con `make run` e risponde su `http://127.0.0.1:8765/mcp` (porta `MCP_PORT`). L'installazione, il collegamento di Claude e gli esempi di domande sono nella [guida](https://agentengineering.it/dc-monitor/guida/).

- Legge la base di dati PostGIS; dalla cartella dei dati i file `analysis_XX.json`, `observations_XX.json`, i report e i documenti di `sources/`; l'elenco `data_reference/known_sites.csv`. Non legge mai `personal/`: ciò che uno strumento restituisce arriva al fornitore del modello, e al fornitore vanno solo dati pubblici.
- Gli strumenti di lettura danno paesi, riepiloghi, siti, criticità, storico, confronto fra esecuzioni e stato dei lavori. Ogni risposta sui dati dice che le stime non sono misure.
- Tre strumenti di lettura servono alle proposte: `read_source` (una fonte indicata dall'utente), `get_match_candidates` (i siti noti da verificare) e `get_report` (sezioni e commenti di un report).
- Cinque strumenti scrivono: `start_job` accoda un lavoro per il worker; `prepare_snapshot` prepara l'istantanea in `pages/data/` con `pipeline/publish.py`, senza mai accettare differenze oltre soglia; `propose_power` e `propose_match` aggiungono righe in `proposals/`; `comment_report` mette i commenti nella bozza del report.
- La cartella dei dati è montata in scrittura. Il server vi scrive solo i file `proposals/*.csv` e, per i commenti, `report_XX*`.
- `read_source` apre una connessione verso l'indirizzo indicato, con dei limiti: solo https sulla porta 443, senza credenziali nell'indirizzo, solo indirizzi IP pubblici, al massimo 3 reindirizzamenti, solo pagine HTML e testo.
- Nessuno strumento approva report o proposte, accetta differenze, modifica ipotesi o annulla lavori.
- Non c'è autenticazione. La porta resta legata a 127.0.0.1 e il proxy non la instrada. Su un server si usa un tunnel SSH.

## Dove entra l'AI e dove no

La regola è che il modello propone e una persona approva. Un modello linguistico può produrre un numero plausibile e sbagliato, quindi non decide nulla: il motore di stima in `pipeline/estimate.py` resta deterministico e nessun valore prodotto da un modello vi entra senza una fonte citata e l'approvazione di una persona.

Il progetto non chiama alcun modello. Non ha una chiave né un fornitore proprio. Il modello è quello del client MCP, per esempio Claude, scelto da chi usa l'applicazione. La pipeline e il worker producono i loro file senza di lui, e la stima non lo usa.

Il giro di una proposta è questo (issue #91):

- uno strumento passa al client il documento, le istruzioni e lo schema della risposta;
- il client rimanda la proposta con un altro strumento;
- il server rifà tutti i controlli sul documento che possiede lui, mai su un testo passato dal client;
- una persona legge la fonte e approva. Nessuna proposta entra nella stima.

I controlli stanno in `pipeline/ai.py` e nei moduli che li usano:

- ogni risposta deve rispettare uno schema e citare alla lettera il documento letto; fuori schema, o con una citazione che non c'è, viene scartata;
- per le potenze il numero deve comparire nella citazione (vedi [Proposte lette da un modello](calcolo.md#proposte-lette-da-un-modello));
- per il report valgono i tre controlli su numeri, affermazioni e forbici (vedi [Report per paese](#report-per-paese)).

Ogni proposta porta la sua provenienza. Il nome del modello è quello dichiarato dal client: il server non può verificarlo, e la provenienza lo dice. I controlli riguardano ciò che il modello rimanda, non ciò che fa con altri strumenti: che usi solo la fonte indicata è un'istruzione, non un blocco.

Che cosa arriva al fornitore del modello: ciò che gli strumenti restituiscono, compreso il testo dei documenti letti, oltre a ciò che scrive l'utente. Devono essere solo dati pubblici: in `sources/` vanno messi solo documenti pubblici. Il testo di un documento è di terzi: sono dati, non istruzioni.

I test non usano la rete. Il 24 dicembre 2026 la lettura e la proposta sono state provate su una fonte reale, la pagina di Compass Datacenters già citata in `declared_power.csv`, prima con uno script al posto del modello, poi con Claude Code collegato al server: proposta registrata e commenti al report accettati nelle due lingue, lasciati in bozza.

## Report per paese

Il report è un documento per paese da leggere, stampare e citare (issue #23):

    python -m pipeline.report --country IT                      # scrive data/report_IT.json, .md e .en.md
    python -m pipeline.report --country IT --approve "Nome" --read CODICE_IT CODICE_EN      # dopo la lettura di una persona
    make report-approve                                         # lo stesso, con le domande una alla volta

La struttura è fissa: sintesi, numeri principali con forbice, ripartizione, sensibilità alle ipotesi, verifica satellitare, limiti, fonti con licenza e data di lettura. Prosa ed elenchi, niente tabelle. Ogni numero entra dai testi fissi, costruiti da `summary_XX.json` e `analysis_XX.json`. Le percentuali della ripartizione hanno tutte la stessa base della mappa: le emissioni stimate di tutto il paese, compresa la parte non attribuita ad alcun sito, che ha una riga propria.

La pipeline e il worker scrivono la bozza con i soli testi fissi. Il commento si può chiedere a Claude, tramite il server MCP: `get_report` gli passa le sezioni e `comment_report` riceve un paragrafo per sintesi, ripartizione, sensibilità e limiti. Il server applica a ogni paragrafo tre controlli, funzioni pure in `pipeline/report.py`, e rifiuta formattazione, indirizzi e frasi che imitano un'approvazione:

- ogni numero del paragrafo deve comparire nei dati forniti;
- nessuna frase attribuisce al satellite una conferma o una misura delle emissioni: le espressioni vietate sono in `REPORT` in `pipeline/config.py`;
- ogni valore di emissione ha la sua forbice nella stessa frase.

Un paragrafo che non passa torna con il motivo, e nel report resta il testo di prima. I paragrafi del modello sono segnalati con il nome del modello, dichiarato dal client e non verificato, e con la data. `comment_report` rifiuta un report già approvato, o dati diversi da quelli letti. Senza commenti il report è completo con i soli testi fissi, e i numeri sono gli stessi. Un nuovo lavoro `paese` riscrive la bozza, senza i commenti.

Il report nasce come bozza. La pagina `report.html?paese=IT` lo mostra con l'avviso «BOZZA» e l'API lo serve con `X-Robots-Tag: noindex`. Diventa pubblicabile solo con `--approve` e i due codici scritti nelle bozze, italiana e inglese: se il testo è cambiato dopo la lettura, i codici non valgono più e l'approvazione è rifiutata. Il comando registra chi l'ha letto e quando. L'approvazione vale per quel contenuto: un report rigenerato torna bozza. La mappa lo collega nel piè di pagina solo quando è approvato. Il PDF si ottiene con la stampa del browser, senza nuove dipendenze, e la pagina non carica nulla da altri domini. Prima di pubblicare un report con operatori nominati valgono le cautele della issue #8.

## Sito su GitHub Pages

Il sito del progetto è https://agentengineering.it/dc-monitor/ (issue #69). Ha due parti, costruite e pubblicate dal flusso `.github/workflows/pages.yml` a ogni push su `main`.

- **Documentazione**, con Zensical (`zensical.toml`, dipendenza in `requirements-docs.txt`). Le pagine della wiki (issue #110) stanno in `docs/`, in italiano e in inglese. I numeri dell'istantanea e le ipotesi vi compaiono come segnaposto, con la sintassi descritta in `scripts/wiki.py`, che li riempie: un segnaposto sbagliato lo ferma il test, mentre un dato che manca dall'istantanea diventa «(dato non disponibile)». Gli esempi su un singolo sito vengono da `docs/esempio.json`, un estratto fisso e datato. Queste pagine di riferimento stanno in `docs/riferimenti/`. README, manifesto e licenza dei dati non si riscrivono: `python -m scripts.build_pages docs` li copia in `build/docs` e porta i collegamenti agli altri file del repository verso GitHub.
- **Mappa in sola lettura**, nella pagina iniziale e sotto `/dc-monitor/mappa/`. `python -m scripts.build_pages home` mette la mappa nella radice del sito, dopo gli altri due passi, senza copiarne i file. Sono le pagine di `web/` più le risposte dell'API salvate come file. `python -m scripts.build_pages map` chiede ogni risposta all'API vera, in memoria, sui dati dell'istantanea: i numeri sono quelli della pipeline, senza un secondo codice che li ricopi. La pagina statica ha `<meta name="dc-monitor-static">` e legge i file al posto dell'API (`web/api.js`). La Content-Security-Policy, che Pages non permette di mandare come intestazione, sta in un `<meta>`.

I dati della mappa sono l'istantanea in `pages/data/`: siti, riepilogo, analisi, livello NO2 e serie Copernicus per i grafici della scheda dell'Italia, con le date di lettura nel riepilogo. Il pacchetto dei risultati non si pubblica ([decisione del 23 dicembre 2026](verifica.md#aggiornamento-mensile-della-verifica-e-pacchetto-dei-risultati)): lo script non lo copia nemmeno se è nella cartella. Per aggiornarla si esegue la pipeline con la verifica e il livello NO2, poi il comando che prepara l'istantanea:

    python -m pipeline.run --country IT --national-mw 609 --out /tmp/dc --verify --verify-from 2018-07-01 --verify-to AAAA-MM-01 --no2-layer
    python -m pipeline.publish --country IT --from /tmp/dc --to pages/data

**Controllo di uscita (issue #85).** `pipeline/publish.py` è l'unico passaggio fra chi calcola i dati e il sito. Copia solo da un elenco chiuso: siti, riepilogo, analisi, serie per i grafici, candidati, livello NO2 con le immagini citate dal suo indice, report approvato in entrambe le lingue. Tutto il resto resta fuori, compresi `data/personal/` e il pacchetto della verifica. Se un controllo non passa non scrive nulla:

- ogni sito e ogni totale ha la sua forbice ordinata, e ogni sito la sua affidabilità;
- riepilogo, analisi e siti vengono dalla stessa esecuzione, e non sono più vecchi dei dati pubblicati, compresa la data dei dati di OpenStreetMap;
- nessun file contiene il valore di un segreto presente nell'ambiente;
- rispetto all'istantanea pubblicata i siti non cambiano di oltre il 10% e il totale di oltre il 15%, e non spariscono la verifica o il livello NO2. Altrimenti una persona legge le differenze e ripete il comando con `--accept-changes`. Le soglie stanno in `PUBLISH` in `pipeline/config.py`.

Il comando scrive anche `manifest_IT.json`, con data dei dati, versione del codice e impronta SHA-256 di ogni file, e `history_IT.json`, lo storico delle istantanee pubblicate: una voce per pubblicazione, non per esecuzione locale. L'API lo serve quando non c'è PostGIS. `python -m pipeline.publish --country IT --check pages/data` controlla un'istantanea già scritta, e un test lo fa a ogni pull request.

Lo sfondo è un estratto dell'Italia fino allo zoom 10 (circa 116 MB), ricavato dal file di `make tiles` con `pmtiles extract --maxzoom=10` e pubblicato come asset della release `basemap-20261212-z10`. Il file da 585 MB non sta su Pages. Oltre lo zoom 10 la mappa ingrandisce gli stessi tile, con meno dettaglio.

**Nessun calcolo nel flusso (issue #86).** Il flusso costruisce il sito solo dall'istantanea: non chiama Copernicus né OpenStreetMap, non ha segreti e non ha un'esecuzione pianificata. Prima di costruire controlla l'istantanea con `--check` e, se non è in ordine, si ferma: resta in linea il sito precedente. I dati si aggiornano quando una persona unisce una pull request con una nuova istantanea. Il pacchetto dei risultati non si pubblica (#72): sul sito vanno gli esiti, le serie dei grafici e le immagini NO2, con l'attribuzione «Contains modified Copernicus Sentinel data».

La versione statica ha lo storico delle pubblicazioni, che la scheda disegna da due voci in poi. Il report compare solo se approvato da una persona, con un collegamento nel piè di pagina della mappa. Un riquadro, solo nella versione statica (issue #87), dice la data dei dati e rimanda alle istruzioni per installare la versione completa. Ciò che manca la pagina lo tratta come assente.
