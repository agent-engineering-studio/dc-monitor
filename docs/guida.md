# Guida: installare dc-monitor e collegare Claude

**Italiano** · [English](en/guida.md)

Questa guida è per chi non conosce il progetto. Porta dall'installazione alle prime domande a Claude sui dati.

dc-monitor mappa i data center presenti su OpenStreetMap e ne stima le emissioni. Le emissioni sono **stimate**, non misurate. Ogni numero ha una forbice e un'etichetta di affidabilità. Il satellite può smentire una stima o segnalarla come incompleta, non confermarne il valore.

## 1. Che cosa aggiunge la versione installata

Il [sito pubblico](https://agentengineering.it/dc-monitor/mappa/) è in sola lettura e mostra dati già calcolati. La versione installata aggiunge:

- il dialogo con Claude sui dati, tramite un server MCP locale (MCP è il protocollo con cui un assistente usa strumenti esterni);
- l'avvio dei calcoli;
- proposte di potenza lette da una fonte, confronto dei nomi e commenti al report, da approvare a mano;
- lo storico di ogni esecuzione;
- altri paesi;
- l'intensità oraria della rete per zona, nella modalità personale;
- uno sfondo della mappa più dettagliato, se lo scarichi.

## 2. Installazione

Servono Docker con Compose, `git` e `make`.

### Su un Mac

1. Installa e avvia Docker, per esempio Docker Desktop.
2. Scarica il progetto:

        git clone https://github.com/agent-engineering-studio/dc-monitor.git && cd dc-monitor

3. Crea il file di configurazione:

        cp .env.example .env

4. Genera una password:

        openssl rand -hex 32

5. Apri `.env` e scrivila in `DC_MONITOR_DB_PASSWORD`. È l'unico valore obbligatorio. Questa forma contiene solo cifre e lettere, quindi non rompe l'indirizzo di connessione alla base di dati. Il file `.env` non va mai nel repository.
6. Avvia:

        make run

La mappa risponde su https://localhost e su http://127.0.0.1:8000. Sui Mac con processore ARM la base di dati gira in emulazione.

### Su un server

I passi sono gli stessi. In più:

1. In `.env` scrivi in `DC_MONITOR_DOMAIN` il nome pubblico del server. Il certificato HTTPS viene richiesto da solo.
2. Dopo `make run`, controlla che il sito risponda, con il nome del tuo server:

        curl -f https://nome-del-server/api/health

Su Linux la cartella dei dati e `pages/data/` devono essere scrivibili dall'utente 1000.

### Dati su un disco esterno (facoltativo)

1. In `.env` scrivi in `DATA_ROOT` il percorso assoluto di una cartella che esiste già.
2. Prepara la cartella e copia i dati già raccolti:

        make data-init
        make data-move
        make run

La base di dati resta nel volume di Docker.

### Mac con Colima e disco esterno (facoltativo)

Con [Colima](https://github.com/abiosoft/colima) dc-monitor gira in una macchina virtuale propria, che sta tutta sul disco esterno, base di dati compresa. La accendi solo quando serve: per calcolare i dati, preparare il sito statico o usare Claude. Docker Desktop può restare spento.

Il disco deve essere in formato APFS. Servono circa 5 GB liberi.

1. Installa Colima e i comandi di Docker:

        brew install colima docker docker-compose docker-buildx

2. In `.env` scrivi il disco e attiva Colima, per esempio:

        DATA_ROOT=/Volumes/NomeDisco
        DC_MONITOR_COLIMA=1

3. Al primo uso prepara la cartella e copia i dati già raccolti:

        make data-init
        make data-move

4. Accendi. La prima volta scarica le immagini e richiede qualche minuto:

        make mac-start

5. Quando hai finito, spegni. Fallo sempre prima di espellere il disco:

        make mac-stop

Gli altri comandi `make` funzionano come prima e parlano con questa macchina. Per usare `docker compose` a mano, per esempio per approvare un report, prima esegui nella stessa finestra:

    eval "$(make -s mac-env)"

`make mac-start` controlla che tutto risponda. I calcoli del mese partono solo a macchina accesa: all'avvio il worker recupera quelli scaduti. Il calcolo dell'Italia si rifà anche se l'ultimo è fallito o se sono cambiati il codice della stima o le fonti. Il report torna allora in bozza.

**Hai già una base di dati in Docker Desktop?** Colima parte con una base di dati vuota. Per portare lo storico, prima del passo 2 crea una copia con `make backup` e ferma tutto con `make down`. Dopo il passo 4 ripristinala con `make restore FILE=backup/dcmonitor-AAAAMMGG-HHMM.dump`, con la data della tua copia. Se avevi già `DATA_ROOT`, la copia sta in `$DATA_ROOT/dc-monitor/backup/`: scrivi il percorso completo. Il volume di Docker Desktop resta dov'è.

Chi può leggere il disco può leggere anche la base di dati e le chiavi passate ai contenitori: se lo porti in giro, cifralo.

## 3. Il primo calcolo

### Caricamento iniziale

Al primo avvio non ci sono dati. L'applicazione calcola da sola l'Italia, leggendo OpenStreetMap, in circa un minuto. La pagina mostra l'attesa.

Al primo avvio il worker (il programma che esegue i lavori in coda) accoda anche i lavori del mese in corso, per i paesi di `SCHEDULE_COUNTRIES`, e quelli annuali già dovuti.

### Avviare un calcolo e seguirlo

1. Accoda un lavoro per un paese:

        make job KIND=paese COUNTRY=IT

    Se un lavoro uguale è già in coda o in corso, non ne nasce un altro.

2. Guarda lo stato dei lavori:

        make jobs

3. Se qualcosa non va, leggi il registro del worker:

        docker compose logs -f worker

I lavori vanno uno alla volta. Ogni mese il worker ripete il calcolo, e ogni esecuzione resta nello storico.

### Verifica Copernicus (facoltativa)

Servono credenziali gratuite e personali.

1. Registrati su https://dataspace.copernicus.eu.
2. Nella [dashboard](https://shapps.dataspace.copernicus.eu/dashboard/), in «User Settings», sezione «OAuth clients», crea un client. Il segreto si vede una volta sola.
3. In `.env` compila `CDSE_CLIENT_ID` e `CDSE_CLIENT_SECRET`.
4. Riavvia e accoda un lavoro:

        make run
        make job KIND=paese COUNTRY=IT

La prima verifica è lunga: nella prova del 23 dicembre 2026 sull'Italia ha impiegato 18 minuti e mezzo. Le successive chiedono solo i mesi mancanti.

### Altri paesi

    make job KIND=paese COUNTRY=FR

Per ripeterlo ogni mese aggiungi il paese a `SCHEDULE_COUNTRIES` in `.env`, per esempio `IT,FR`, poi `make run`.

### Una zona sola

Per mostrare solo un territorio scrivi in `.env` il riquadro (ovest, sud, est, nord) e, se vuoi, un nome, poi `make run`:

    DC_MONITOR_COUNTRY=IT
    DC_MONITOR_BBOX=8.498,44.679,11.421,46.627
    DC_MONITOR_ZONE_NAME=Lombardia

Il paese serve solo ai calcoli, che restano nazionali: non occorre ricalcolare. Il riquadro è un rettangolo e può contenere siti delle regioni vicine; la pagina dice quanti.

### Modalità personale (facoltativa)

Con un token ENTSO-E personale il lavoro `paese` per l'Italia calcola l'intensità della rete ora per ora e per zona. Come ottenere il token è spiegato nella [documentazione tecnica](riferimenti/installazione.md#chiavi-da-mettere-in-env).

1. In `.env` imposta `DC_MONITOR_PERSONAL_DATA=1` e `ENTSOE_API_TOKEN`.
2. Esegui `make run`, poi `make job KIND=paese COUNTRY=IT`.

I valori restano sul tuo computer, in `personal/` dentro la cartella dei dati, e sono per uso personale: non pubblicarli. Li serve solo la tua applicazione. La scheda del sito mostra la riga personale solo dove manca la media per zona già pubblicata.

Attenzione: il proxy risponde sulle porte 80 e 443 di tutte le interfacce. Chi raggiunge il computer dalla rete vede anche questi dati. Su un server pubblico imposta `DC_MONITOR_PUBLIC_INSTANCE=1`, che spegne la modalità.

### Sfondo più dettagliato (facoltativo)

    make tiles PROTOMAPS_BUILD=AAAAMMGG

Metti la data di una versione recente, per esempio quella di ieri: Protomaps conserva solo le ultime. Scarica lo sfondo dell'Italia fino allo zoom 12, circa 585 MB. Il sito pubblico si ferma allo zoom 10.

## 4. Collegare Claude

Il server MCP parte con `make run`. Risponde solo sulla macchina dove gira:

    http://127.0.0.1:8765/mcp

Se la porta 8765 è occupata, cambiala con `MCP_PORT` in `.env` e usa il nuovo numero negli indirizzi. Il progetto non usa chiavi di modelli: Claude è il tuo.

### Claude Code

    claude mcp add --transport http --scope user dc-monitor http://127.0.0.1:8765/mcp
    claude mcp list

Il secondo comando controlla il collegamento. Con `--scope user` il server è disponibile in tutte le tue cartelle.

### Client che avviano un comando (stdio)

Alcuni client non usano un indirizzo: avviano un comando e gli parlano. Il comando è:

    docker exec -i dc-monitor-mcp python -m pipeline.mcp_server --stdio

### Claude Desktop

I connettori personalizzati di Claude Desktop passano dal cloud di Anthropic e non raggiungono `127.0.0.1`. Si usa quindi il comando.

1. Apri il file di configurazione: su Mac `~/Library/Application Support/Claude/claude_desktop_config.json`, su Windows `%APPDATA%\Claude\claude_desktop_config.json`.
2. Aggiungi il server. Se il file contiene già `mcpServers`, aggiungi solo la voce `dc-monitor`:

        {
          "mcpServers": {
            "dc-monitor": {
              "command": "docker",
              "args": ["exec", "-i", "dc-monitor-mcp", "python", "-m", "pipeline.mcp_server", "--stdio"]
            }
          }
        }

3. Chiudi del tutto Claude Desktop e riaprilo.

Se il programma non trova `docker`, scrivi in `command` il percorso completo, che si ottiene con `which docker`.

### claude.ai

Il sito e l'applicazione per telefono si collegano dal cloud: non raggiungono un server su `127.0.0.1`.

## 5. Se dc-monitor è su un server

1. Dal tuo computer apri un tunnel, e lascialo aperto:

        ssh -N -L 8765:127.0.0.1:8765 utente@server

2. Collega Claude a http://127.0.0.1:8765/mcp, come al passo 4.

Sicurezza:

- il server MCP non ha autenticazione: chi ha un accesso a quella macchina può usarlo;
- non va mai esposto in rete, né messo dietro il proxy;
- accetta solo richieste indirizzate a `127.0.0.1`, `localhost` o `[::1]`, e non si può chiamare da una pagina web.

## 6. Che cosa chiedere

Puoi scrivere in italiano o in inglese. Alcuni esempi:

- «Quali paesi sono stati calcolati, e quando?»
- «Quali sono in Italia i dieci siti con le emissioni stimate più alte? Riporta forbice e affidabilità.»
- «Cerca i siti di questo operatore.»
- «Dammi la scheda del sito w945724439, con le serie mensili.»
- «Quali siti hanno un segnale di criticità, e che cosa manca?»
- «Che cosa è cambiato fra le ultime due esecuzioni?»
- «Avvia il calcolo della Francia e dimmi a che punto è.»
- «Prepara l'istantanea dell'Italia.»

Gli strumenti di sola lettura:

- **Paesi e riepilogo** (`list_countries`, `get_summary`): quando è stato calcolato ogni paese, i totali e le ripartizioni.
- **Siti** (`list_sites`, `get_site`): la ricerca per nome, operatore o identificativo, e la scheda con lo storico. Le serie mensili vengono dall'ultima esecuzione con la verifica satellitare. Un elenco ha 50 righe, al massimo 200.
- **Criticità** (`get_criticality`): i siti con almeno un segnale, al massimo 50. Un segnale dice dove manca un dato, non quanto emette il sito.
- **Storico e confronto** (`get_history`, `compare_runs`): le esecuzioni passate, i siti nuovi, spariti e cambiati.
- **Lavori** (`list_jobs`, `get_job`): stato ed esito.

Gli strumenti che scrivono:

- **Avvio dei calcoli** (`start_job`): mette un lavoro in coda, di tipo `paese`, `ember`, `riferimenti` o `entsoe`. Lo esegue il worker, in un tempo che va da minuti a un'ora.
- **Istantanea** (`prepare_snapshot`): prepara i file del sito pubblico (passo 8).
- **Proposte e commenti** (`propose_power`, `propose_match`, `comment_report`): registrano ciò che Claude ha letto o scritto (passo 7). Per farlo Claude legge con `read_source`, `get_match_candidates` e `get_report`.

Nessuno strumento approva. Le proposte di potenza, i report e le differenze oltre soglia restano a una persona. Nessuno strumento modifica le ipotesi o annulla un lavoro.

Un lavoro `paese` riscrive la bozza del report: un report già approvato va riletto e riapprovato. Il worker ne conserva una copia in `reports_approved/`, nella cartella dei dati.

## 7. Proporre dati e commentare il report

Claude legge e propone. Il server controlla. Una persona approva. Nessuna proposta entra nella stima. Il nome del modello scritto accanto a una proposta è dichiarato dal client, non verificato.

### Una potenza da una fonte

La fonte la scegli tu. Chiedi, per esempio:

- «Leggi https://indirizzo/della/fonte e proponi la potenza del sito w945724439. Usa solo questa fonte.»

Claude legge il documento e rimanda i valori con la frase copiata alla lettera. Il server rilegge il documento e risponde riga per riga:

- **proposta**: potenza IT con la sua citazione;
- **ambigua**: la frase non dice che è potenza IT, o l'unità manca o non si converte; la riga resta senza MW;
- **scartata**: la citazione non c'è nel documento, o il numero non è nella citazione.

Si leggono solo pagine HTML e testo. Per un PDF:

1. Salvalo come testo in `sources/`, nella cartella dei dati (`data/`, oppure `$DATA_ROOT/dc-monitor`). Crea la cartella se non c'è. Il nome finisce in `.txt` e usa solo lettere senza accenti, cifre, punto, trattino e trattino basso.
2. Chiedi: «Leggi il file comunicato.txt, la fonte è https://indirizzo/della/fonte, e proponi la potenza del sito w945724439.»

Metti in `sources/` solo documenti pubblici: il loro testo arriva al fornitore del modello.

Per approvare:

1. Apri `proposals/proposed_power.csv`, nella cartella dei dati.
2. Apri la fonte e controlla ogni riga.
3. Copia le righe corrette in `data_reference/declared_power.csv`, con le colonne di quel file, e apri una pull request. Le ultime cinque le compili tu: `bound_kind` dice se il valore è un minimo, un massimo o un punto, le colonne `scope_` se vale per il sito e perché. Se restano vuote il dato non limita la stima.
4. Dopo il merge aggiorna l'applicazione e ricalcola:

        git pull
        make run
        make job KIND=paese COUNTRY=IT

### Lo stesso sito con due nomi

- «Quali siti noti dell'Italia sono da verificare? Confronta i nomi e registra le proposte.»

Claude confronta il record dell'elenco pubblico con quello di OpenStreetMap. La risposta va in `proposals/proposed_matches.csv`. Non cambia i gruppi della copertura. Se serve una correzione, una persona la fa in OpenStreetMap, dopo aver verificato il sito.

### Il commento al report

1. Chiedi: «Scrivi i commenti al report dell'Italia, in italiano e in inglese.» La bozza la scrive il lavoro `paese`.
2. Il server controlla ogni paragrafo: numeri presenti nei dati, nessuna conferma o misura attribuita al satellite, forbice accanto a ogni emissione. Un paragrafo respinto torna con il motivo.
3. Leggi la bozza, nelle due lingue: http://127.0.0.1:8000/report.html?paese=IT
4. Se va bene, approva. In cima a ogni bozza c'è un codice di 12 caratteri: copia quello italiano e quello inglese. Se il testo cambia dopo la lettura, il codice non vale più:

        docker compose exec worker python -m pipeline.report --country IT --approve "Nome" --read CODICE_IT CODICE_EN

Un report già approvato non si commenta più. Un nuovo lavoro `paese` riscrive la bozza senza i commenti.

## 8. Pubblicare un'istantanea

### Con la skill di Claude Code

Il progetto contiene una skill che fa tutto il giro. Servono `gh` ([GitHub CLI](https://cli.github.com)) già collegato al tuo account e il permesso di aprire pull request sul repository.

1. Apri Claude Code nella cartella del progetto.
2. Chiedi: «Aggiorna i dati del sito». Oppure scrivi `/dc-monitor`.

Claude controlla se serve, accende dc-monitor, attende i calcoli, ti spiega le differenze e apre la pull request. Alla fine spegne ciò che ha acceso. I tuoi file e il tuo ramo non cambiano. Se una differenza supera le soglie, si ferma e ti chiede. Il merge lo fai tu.

### Ogni settimana, da solo (facoltativo, su un Mac)

    make -s site-weekly-plist > ~/Library/LaunchAgents/dc-monitor.weekly.plist
    launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/dc-monitor.weekly.plist

Ogni lunedì alle 9 il Mac controlla se i dati pubblicati sono di un mese precedente. Se non lo sono, finisce subito senza accendere nulla. Altrimenti Claude esegue il giro e una notifica ti dice se c'è una pull request da rileggere. Il disco deve essere collegato, e il progetto deve essere sul ramo `main` senza modifiche: prima di calcolare, il controllo lo aggiorna con `git pull`. Il registro è in `~/Library/Logs/dc-monitor-weekly.log`. Se il Mac chiede di accedere al disco esterno, consentilo.

Per provarlo subito: `make site-weekly`. Per toglierlo:

    launchctl bootout gui/$(id -u)/dc-monitor.weekly
    rm ~/Library/LaunchAgents/dc-monitor.weekly.plist

### A mano

L'istantanea è l'insieme dei file da cui si costruisce il sito pubblico. Sta in `pages/data/`, nella cartella del progetto che hai scaricato. Per proporla serve il permesso di aprire una pull request sul repository.

1. Crea un ramo:

        git switch -c istantanea-IT

2. Chiedi a Claude: «Prepara l'istantanea dell'Italia».
3. Leggi che cosa è cambiato. `git status` mostra anche i file nuovi:

        git status
        git diff pages/data

4. Se va bene, registra, invia e apri la pull request:

        git add pages/data
        git commit -m "Istantanea IT"
        git push -u origin istantanea-IT

Il sito si aggiorna quando una persona unisce la pull request.

I controlli confrontano i nuovi dati con quelli che sono nella cartella in quel momento. Prima di preparare un'altra istantanea registra la precedente, oppure scartala:

    git restore pages/data
    git clean -f pages/data

Altrimenti molte differenze piccole si sommano senza superare mai la soglia.

Il report entra nell'istantanea solo se è approvato. Altrimenti resta fuori, e un report pubblicato in precedenza viene tolto dalla cartella. Per approvare, dopo averlo letto:

    docker compose exec worker python -m pipeline.report --country IT --approve "Nome" --read CODICE_IT CODICE_EN

Oppure, dal computer che ha i dati, `make report-approve`: apre le due bozze e chiede codici e nome, uno alla volta.

### Se la preparazione si ferma

Lo strumento non scrive nulla e dice il motivo. Succede, per esempio, se i siti cambiano di oltre il 10% o il totale di oltre il 15%. Succede anche se mancano la verifica satellitare o il livello NO2 presenti nell'istantanea pubblicata.

Per queste differenze, una persona le legge. Se le accetta, esegue:

    docker compose exec mcp python -m pipeline.publish --country IT --accept-changes

Gli altri errori non si superano così: per esempio dati più vecchi di quelli pubblicati, o una forbice mancante. Va corretto il dato, di solito con un nuovo calcolo.

## 9. Che cosa riceve il fornitore del modello

Quando Claude usa uno strumento, la risposta arriva al fornitore del modello, insieme a ciò che scrivi.

- Riceve ciò che gli strumenti restituiscono: nomi, operatori, posizioni, stime, esiti della verifica, serie Copernicus, stato dei lavori con i messaggi ripuliti dai segreti.
- Riceve anche il testo delle fonti che fai leggere, i record da confrontare e le sezioni dei report, comprese le bozze.
- I dati sui siti sono pubblici. Possono comparire le medie per zona già pubblicate.
- Le serie orarie personali ENTSO-E non passano mai dal server MCP: il server non legge la cartella `personal/`.
- Nomi e operatori arrivano da OpenStreetMap, dove chiunque può scriverli. Anche il testo di una fonte è di terzi. Sono dati, non istruzioni.

## 10. Problemi comuni

- **Docker chiede `DC_MONITOR_DB_PASSWORD`.** Manca il valore in `.env`.
- **«Cannot connect to the Docker daemon» su un Mac con Colima.** La macchina è spenta: `make mac-start`.
- **«cartella dei dati non trovata».** Il disco indicato da `DATA_ROOT` non è collegato. Al primo uso esegui `make data-init`.
- **Una porta è occupata.** Cambia `WEB_PORT`, `HTTP_PORT`, `HTTPS_PORT` o `MCP_PORT` in `.env`, poi `make run`.
- **Claude non si collega.** Controlla i contenitori e il server:

        docker compose ps
        curl http://127.0.0.1:8765/health
        docker compose logs mcp

    La risposta 503 indica che la base di dati non risponde. Controlla anche l'indirizzo: deve essere `127.0.0.1`, `localhost` o `[::1]`.

- **Una fonte non si legge.** Serve un indirizzo https pubblico, sulla porta 443, senza nome utente o password. I reindirizzamenti sono al massimo 3 e il documento al massimo 5 MB. Se non è una pagina HTML o un testo, salvalo in `sources/`.
- **La pagina resta senza dati.** Il caricamento iniziale parte solo all'avvio. Guarda `docker compose logs -f web` e accoda un lavoro. Se Overpass rifiuta le richieste, c'è la [via dell'estratto OSM](riferimenti/installazione.md#ingresso-da-estratto-osm-con-osmium).
- **Un lavoro è in `errore`.** I tentativi, 5 al massimo, sono finiti: il worker non riprova più. Leggi il messaggio intero con `docker compose exec worker python -m pipeline.jobs show NUMERO`, poi accoda un nuovo lavoro. Finché un lavoro è `in coda`, il worker lo riprova da solo.
- **Un lavoro è `parziale`.** Per esempio il paese è stato saltato, o la bozza del report non è stata scritta. Il messaggio dice perché.
- **Nel riepilogo mancano le ripartizioni.** L'analisi è di un'altra esecuzione. Avvia un nuovo calcolo del paese.
- **Due copie del progetto sulla stessa macchina.** I contenitori hanno nomi fissi: avviane una alla volta.

Per fermare tutto:

    make down

I dati restano. Per il resto c'è la [documentazione tecnica](riferimenti/installazione.md).
