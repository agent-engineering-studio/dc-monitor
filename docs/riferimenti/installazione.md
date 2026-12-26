# Installazione ed esercizio

Come si esegue il progetto sul proprio computer o su un server. Per un percorso guidato c'è la [guida](../guida.md).

## Come si esegue

Il modo più semplice è con i contenitori. Serve Docker; la procedura completa per un server è in [Messa in esercizio](#messa-in-esercizio).

    cp .env.example .env    # scegliere almeno DC_MONITOR_DB_PASSWORD
    make run        # applicazione, PostGIS, proxy HTTPS, worker e server MCP; il sito risponde su https://localhost e su http://127.0.0.1:8000
    make test       # test in un contenitore senza rete, senza .env né base di dati
    make pipeline COUNTRY=IT NATIONAL_MW=609     # rigenera i dati di un paese
    make down       # ferma tutto; i dati restano nei volumi

Al primo avvio non ci sono dati: l'API esegue da sola la pipeline per l'Italia, leggendo OpenStreetMap da Overpass, e la pagina mostra l'attesa finché i dati non sono pronti. Ci vuole circa un minuto. Il paese caricato all'avvio si sceglie con la variabile `DC_MONITOR_COUNTRY`; con `DC_MONITOR_AUTOLOAD` impostata e vuota non si carica nulla; il totale nazionale usato per la calibrazione sta in `data_reference/national_it_mw.csv`. Il caricamento parte solo all'avvio e solo se i dati mancano: nessuna richiesta alla pagina può farlo ripartire.

Senza contenitori:

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt     # requirements.txt per la sola esecuzione

    # stima per l'Italia; senza --national-mw non è calibrata sul totale nazionale
    python -m pipeline.run --country IT --national-mw 609

    # mappa su http://127.0.0.1:8000
    uvicorn api.main:app

    # con la verifica satellitare (Sentinel-2 su tutti i poligoni, Sentinel-5P sui 25 siti più grandi);
    # senza credenziali né pacchetto dei risultati --verify si ferma con un errore
    export CDSE_CLIENT_ID=...  CDSE_CLIENT_SECRET=...
    python -m pipeline.run --country IT --national-mw 609 --verify --verify-from 2018-07-01 --verify-to 2026-12-01

    # test
    python -m pytest -q

L'esecuzione scrive `data/sites_IT.geojson`, `data/summary_IT.json` e `data/analysis_IT.json`. L'API espone `/api/countries`, `/api/countries/{paese}/sites`, `/api/countries/{paese}/summary` e `/api/countries/{paese}/analysis`.

### Chiavi da mettere in `.env`

Tutte le chiavi vanno nel file `.env`, creato da `.env.example` con `cp .env.example .env`. Quel file non va mai nel repository: `.gitignore` lo esclude, e un controllo di GitHub cerca segreti a ogni push. Nessuna chiave è obbligatoria per vedere la mappa: ognuna accende una funzione in più.

**Copernicus, per la verifica satellitare e il livello NO2:** `CDSE_CLIENT_ID` e `CDSE_CLIENT_SECRET`.

1. Registrati gratuitamente su https://dataspace.copernicus.eu (pulsante «Login», poi «Register»), oppure direttamente su https://identity.dataspace.copernicus.eu/auth/realms/CDSE/account/.
2. Apri la dashboard https://shapps.dataspace.copernicus.eu/dashboard/, scheda «User Settings», sezione «OAuth clients», pulsante «Create». Dai un nome al client e scegli la scadenza.
3. Copia subito il «Client ID» in `CDSE_CLIENT_ID` e il «Client secret» in `CDSE_CLIENT_SECRET`: il segreto si vede una volta sola.
4. Guida ufficiale: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html. La quota gratuita è di 10.000 unità di elaborazione al mese.

**ENTSO-E, per la modalità personale (intensità per zona e per ora):** `ENTSOE_API_TOKEN` e `DC_MONITOR_PERSONAL_DATA=1`.

1. Registrati su https://transparency.entsoe.eu («Login», poi «Register») e conferma l'indirizzo dal messaggio che ricevi.
2. Chiedi l'accesso all'API: scrivi a transparency@entsoe.eu con oggetto «RESTful API access» e, nel testo, l'indirizzo email con cui ti sei registrato. **Senza questo passo il token non si può generare**: il pulsante non compare.
3. Attendi la conferma; secondo il centro assistenza arriva entro tre giorni lavorativi.
4. Entra di nuovo su https://transparency.entsoe.eu, apri «My Account Settings» dal menu dell'account e premi «Generate a new token» nella sezione del token per la Web API. Copia il token in `ENTSOE_API_TOKEN` e metti `DC_MONITOR_PERSONAL_DATA=1`.
5. Guida ufficiale: https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188-How-to-get-security-token. I valori calcolati con questi dati sono per uso personale: non vanno pubblicati (vedi [Modalità personale](calcolo.md#modalita-personale-intensita-per-zona-e-per-ora-issue-73)).

**Modelli linguistici:** nessuna chiave. Il progetto non chiama modelli: si usa il proprio assistente tramite il server MCP. Chi ha `ANTHROPIC_API_KEY` in `.env` può toglierla.

**Base di dati e server:**

- `DC_MONITOR_DB_PASSWORD`: una password lunga e casuale per PostGIS, per esempio il risultato di `openssl rand -hex 32`: solo cifre e lettere, perché un carattere come `/` rompe l'indirizzo di connessione. Non serve registrarsi da nessuna parte.
- `DC_MONITOR_DOMAIN`: il nome pubblico del server; `localhost` sul proprio computer.
- `WEB_PORT`, `WEB_BIND`, `HTTP_PORT`, `HTTPS_PORT`: le porte. I valori di `.env.example` vanno bene sul proprio computer.
- `MCP_PORT`: la porta del server MCP locale, 8765 se non impostata, sempre su 127.0.0.1.

**Facoltative:**

- `DC_MONITOR_VERIFICATION_URL`: indirizzo di un pacchetto dei risultati della verifica, per chi non ha credenziali Copernicus (vedi [Aggiornamento mensile della verifica](verifica.md#aggiornamento-mensile-della-verifica-e-pacchetto-dei-risultati)).
- `DC_MONITOR_PUBLIC_INSTANCE=1`: va impostata solo su un'istanza pubblica; impedisce all'API di servire i dati della modalità personale.
- `DC_MONITOR_PERSONAL_DATA=1` ed `ENTSOE_API_TOKEN` arrivano anche ai contenitori. Il proxy risponde sulle porte 80 e 443 di tutte le interfacce: chi raggiunge il computer dalla rete vede anche i dati personali finché il file in `personal/` esiste, pure a modalità spenta. Per chiuderli si imposta `DC_MONITOR_PUBLIC_INSTANCE=1` o si cancella il file.
- `DATA_ROOT`: radice dei dati grandi, per esempio su un disco esterno (vedi [Messa in esercizio](#messa-in-esercizio)).
- `DC_MONITOR_COUNTRY`, `DC_MONITOR_BBOX`, `DC_MONITOR_ZONE_NAME`: zona mostrata dall'installazione (vedi [Una zona al posto di tutta la nazione](#una-zona-al-posto-di-tutta-la-nazione)).
- `DC_MONITOR_AUTOLOAD`, `SCHEDULE_COUNTRIES`, `DC_MONITOR_BASEMAP`, `DC_MONITOR_API_DOCS`, `DC_MONITOR_RATE_LIMIT`: comportamento dell'applicazione, spiegato nei commenti di `.env.example`.

Dopo aver modificato `.env`, `make run` riavvia i contenitori con i nuovi valori. Senza contenitori, le variabili si caricano nella shell con `set -a; . ./.env; set +a`.

### Una zona al posto di tutta la nazione

Un'installazione può mostrare solo una parte del territorio (issue #115). La zona si fissa in `.env`; chi visita la mappa non la cambia.

    DC_MONITOR_COUNTRY=IT
    DC_MONITOR_BBOX=8.498,44.679,11.421,46.627
    DC_MONITOR_ZONE_NAME=Lombardia

- `DC_MONITOR_COUNTRY` serve solo ai calcoli: sceglie il totale nazionale di potenza e la rete elettrica. Con un altro paese va aggiunto anche a `SCHEDULE_COUNTRIES`.
- `DC_MONITOR_BBOX` decide che cosa si vede: ovest, sud, est, nord in gradi, separati da virgola. Vuoto, si vede tutta la nazione.
- `DC_MONITOR_ZONE_NAME` è il nome nel titolo, facoltativo.

Il calcolo resta nazionale, perché la stima ripartisce fra tutti i siti la potenza IT del paese. L'API filtra i risultati già calcolati: cambiare zona chiede solo un riavvio. Mappa, elenco, totale, analisi e scarico contengono i siti nel riquadro. Report, storico del totale, sensibilità alle ipotesi, pacchetto della verifica e vista mondiale riguardano numeri nazionali e in una zona non ci sono. Il server MCP, che lavora solo in locale, continua a vedere tutta la nazione.

Un rettangolo non segue i confini. Sui dati del 24 dicembre 2026 quello della Lombardia contiene 39 siti, di cui 32 lombardi; quello del Piemonte 30, di cui 7 piemontesi. Per questo la pagina dice quanti siti sono di ogni regione e quanto pesano sulla stima nazionale. Se il riquadro taglia una Regione o un Comune, la pagina «Lacune», le lettere che elencano i siti e il file Excel lo dicono: vedi [Pagina «Lacune»](interfaccia.md#pagina-lacune).

Coordinate incomplete, invertite o lontane dal paese fermano l'avvio con un messaggio che dice che cosa correggere. Un riquadro senza siti dice «nessun sito mappato in OpenStreetMap»: non significa che non ci siano data center.

### Ingresso da estratto OSM con osmium

Quando Overpass rifiuta le richieste, o per lavorare su molti paesi, si parte dall'estratto per paese di Geofabrik e lo si riduce con osmium-tool ai soli data center. L'estratto dell'Italia pesa alcuni GB: non va messo nel repository e i test non lo scaricano. I passi:

1. Scaricare l'estratto, per esempio `https://download.geofabrik.de/europe/italy-latest.osm.pbf`.
2. Leggere la data dell'estratto con `osmium fileinfo -g header.option.osmosis_replication_timestamp italy-latest.osm.pbf`. Se l'intestazione non la riporta, `osmium fileinfo italy-latest.osm.pbf` mostra le opzioni presenti.
3. Tenere solo gli oggetti con i tag dei data center. Il filtro porta con sé i nodi e le way che servono a ricostruire le geometrie:

        osmium tags-filter italy-latest.osm.pbf \
            nwr/telecom=data_center,data_centre \
            nwr/building=data_center,data_centre \
            nwr/industrial=data_center,data_centre \
            -o dc_IT.osm.pbf

4. Esportare in GeoJSON punti e aree, con tipo e id OSM originali:

        osmium export dc_IT.osm.pbf --geometry-types=point,polygon -a type,id -o dc_IT.geojson

5. Eseguire la pipeline sul file:

        python -m pipeline.run --country IT --national-mw 609 --osm-geojson dc_IT.geojson --osm-date 2026-12-15

Le opzioni del punto 4 contano. Collaudo del 16 dicembre 2026 con osmium 1.19.1 su un estratto sintetico con gli stessi casi dei test:

- senza `--geometry-types=point,polygon` osmium scrive ogni way chiusa due volte, come linea e come area; la pipeline ignora le linee, ma il file raddoppia;
- tutte le aree escono come `MultiPolygon`, sia da una way sia da una relazione, e i fori dei multipoligoni sono conservati;
- con `-a type,id` ogni elemento porta `@type` e `@id` originali, che servono al link verso openstreetmap.org;
- con `--add-unique-id=type_id` invece le aree hanno id `a<n>`, dove n è il doppio dell'id della way, più uno per le relazioni: la pipeline lo riconverte;
- senza nessuna delle due opzioni gli elementi non hanno id OSM, e il sito appare senza link.

Il lettore applica le stesse regole del lettore Overpass, con lo stesso codice: area con i fori sottratti, tipo del sito (edificio, campus, punto), centroide, piani, nome, operatore e rimozione dei doppi conteggi. Il filtro del punto 3 non contiene generatori e impianti: per tenerli andrebbe aggiunto `nwr/power=generator,plant`, che su un paese intero porta centinaia di migliaia di pannelli solari, perché osmium non sa limitare il filtro ai dintorni dei data center come fa la query Overpass. Senza quel filtro il riepilogo riporta zero generatori letti. Se il file li contiene, la pipeline li usa come con Overpass.

Non ancora provato su un estratto reale di Geofabrik: i comandi sono verificati sul file sintetico registrato in `tests/fixtures/` e sull'aiuto in linea di `osmium export`.

## Messa in esercizio

Il pacchetto per un server è in `compose.yaml` (issue #13): applicazione, PostGIS, proxy Caddy con certificato automatico e compressione, worker che esegue i lavori pianificati, server MCP locale. Tutta la configurazione arriva da variabili d'ambiente; `.env.example` elenca i nomi senza valori reali, e `.env` non va mai nel repository né nelle immagini.

- L'immagine dell'applicazione parte da `python:3.13-slim`, contiene solo le dipendenze di esecuzione (`requirements.txt`; quelle dei test stanno in `requirements-dev.txt` e nel bersaglio `test`), gira come utente `app` e ha un controllo di salute su `/api/health`.
- Nessun contenitore gira come amministratore: l'applicazione, il worker e il server MCP come `app`, PostGIS come `postgres`, Caddy come utente senza privilegi su 8080 e 8443, pubblicati su 80 e 443 dell'host.
- Ogni contenitore ha un nome fisso e univoco: `dc-monitor-web`, `dc-monitor-db`, `dc-monitor-proxy`, `dc-monitor-worker`, `dc-monitor-mcp`, e `dc-monitor-test` e `dc-monitor-pipeline` per gli strumenti. Sono i nomi da usare con `docker logs` o `docker exec`. Due copie del progetto sulla stessa macchina vanno quindi avviate una alla volta. Le esecuzioni con `docker compose run` (per esempio `make pipeline`) prendono un nome proprio a ogni esecuzione.
- La mappa e l'API rispondono anche direttamente, senza proxy né HTTPS, su `http://127.0.0.1:8000`. La porta si cambia con `WEB_PORT`. Resta legata a 127.0.0.1 (`WEB_BIND`): l'API si fida dell'intestazione `X-Forwarded-For` per il limite di richieste, e una porta aperta verso la rete permetterebbe di aggirarlo. Dall'esterno si passa dal proxy.
- La base di dati non ha porte pubblicate: la raggiungono solo i servizi della rete interna di Compose. L'immagine ufficiale `postgis/postgis` esiste solo per amd64; sui processori ARM gira in emulazione, tranne sui Mac con Colima (vedi sotto).
- `/api/health` riporta la data dell'ultima esecuzione e il numero di paesi; risponde 503 se la base di dati non è raggiungibile.
- Intestazioni di cache: librerie in `vendor/` per una settimana, tile per un giorno, dati dell'API per cinque minuti, pagine e script sempre riconvalidati. Il proxy comprime le risposte con zstd o gzip, tranne i tile, e aggiunge HSTS.
- La documentazione interattiva dell'API (`/api/docs`) è spenta; si accende solo con `DC_MONITOR_API_DOCS=1`, da non usare in produzione.
- Limite di richieste: 300 al minuto per indirizzo sulle API (`DC_MONITOR_RATE_LIMIT`, 0 per nessun limite), con risposta 429 e `Retry-After`. Il limite vive nella memoria del processo dell'API: basta per un solo processo, con più repliche servirebbe un limite nel proxy.

Primo avvio:

    git clone https://github.com/agent-engineering-studio/dc-monitor.git && cd dc-monitor
    cp .env.example .env     # DC_MONITOR_DB_PASSWORD lunga e casuale, DC_MONITOR_DOMAIN con il nome pubblico
    docker compose up -d     # oppure make run
    make smoke               # pagina e /api/health tramite il proxy, porta diretta e server MCP

Con un nome pubblico che punta al server, Caddy ottiene il certificato da Let's Encrypt al primo accesso; con `localhost` usa un certificato locale.

Aggiornamento:

    git pull
    docker compose up -d --build --remove-orphans     # oppure make run

Venendo da una versione con il servizio `scheduler`, `--remove-orphans` (compreso in `make run`) è necessario: senza, il vecchio contenitore resta acceso. Al primo avvio del worker partono subito i lavori del mese in corso e quelli annuali già dovuti.

Le migrazioni dello schema si applicano da sole all'avvio dell'API.

Copia di sicurezza e ripristino della base di dati:

    make backup                                        # backup/dcmonitor-AAAAMMGG-HHMM.dump (pg_dump, formato custom)
    make restore FILE=backup/dcmonitor-AAAAMMGG-HHMM.dump

Il ripristino ferma applicazione, worker e server MCP, sostituisce il contenuto con `pg_restore --clean` e li riavvia. La cartella `backup/` è esclusa dal repository: le copie vanno portate fuori dal server. I file in `data/` (analisi, candidati, report) si salvano copiando la cartella.

**Dati su un disco esterno (issue #88).** `DATA_ROOT` indica una radice condivisa fra progetti; i dati di questo stanno in `$DATA_ROOT/dc-monitor`: estratti OSM (`osm/`), cache e registro Copernicus (`cache/`), sfondo (`tiles/`), immagini NO2 (`no2/`), risultati e copie della base di dati (`backup/`). Senza `DATA_ROOT` tutto resta in `data/`, e le copie in `backup/`. PostGIS resta nel volume Docker `dbdata`, che con Colima sta anch'esso sul disco esterno. Al primo uso, con il disco collegato, si scrive in `.env` il percorso assoluto (`~` non viene espansa) e poi:

    make data-init     # crea dc-monitor sotto DATA_ROOT, che deve già esistere
    make data-move     # copia ./data, compreso il registro Copernicus; non sovrascrive e non cancella nulla
    make run

- Se il disco non è collegato, `make` lo dice e si ferma, e Docker rifiuta di avviare i contenitori dell'applicazione invece di creare una cartella vuota. La base di dati non dipende dal disco, tranne che con Colima.
- Con PostGIS i contenitori leggono il registro Copernicus dalla base di dati, non da `cache/cdse`. Un registro raccolto su file si carica dal pacchetto dei risultati, altrimenti i mesi si richiedono di nuovo: `docker compose run --rm --entrypoint python pipeline -m pipeline.verification_bundle import data/verification_IT.json --country IT`.
- Con `DATA_ROOT` il ripristino legge da lì: `make restore FILE="$DATA_ROOT/dc-monitor/backup/dcmonitor-AAAAMMGG-HHMM.dump"`, con la variabile esportata nella shell.
- I comandi Python lanciati a mano non leggono `.env`: `DATA_ROOT` va esportata. `DC_MONITOR_DATA`, se impostata, indica direttamente la cartella e prevale.
- Su Linux la cartella deve essere scrivibile dall'utente 1000; con Docker Desktop il percorso deve essere fra quelli condivisi.

**Aggiornare i dati del sito con Claude (issue #92).** La skill `.claude/skills/dc-monitor/` guida Claude Code: controlla se c'è un aggiornamento da fare, accende l'ambiente, attende i calcoli, legge le differenze, apre una pull request di soli dati e spegne. I passi stanno in comandi che si usano anche a mano, senza modello:

    make site-due        # i dati pubblicati sono di un mese precedente? Non serve Docker
    make site-status     # lavori in corso e data dei dati; WAIT=540 per attendere
    make site-prepare    # prepara l'istantanea e mostra le differenze da origin/main
    make site-pr         # apre la pull request; DRY=1 per provare senza inviare
    make site-weekly     # il controllo settimanale, che usa Claude solo se c'è da aggiornare

- Il confronto è sempre con `origin/main`. La preparazione sta in `site_update/`, nella cartella dei dati, e il commit nasce in una copia temporanea: il ramo e i file di chi lavora non cambiano.
- Una pull request si apre solo da una preparazione riuscita e non modificata, se `origin/main` è ancora lo stesso, e tocca solo `pages/data/`. Il merge spetta a una persona.
- `ACCEPT=1` accetta le differenze oltre soglia, dopo che una persona le ha lette.
- Il controllo settimanale dà a Claude un elenco chiuso di comandi, senza `ACCEPT=1`, senza merge e senza approvazioni. Lavora solo da `main` senza modifiche, che prima allinea con `git pull --ff-only`.

**Mac con Colima (issue #101).** Con `DC_MONITOR_COLIMA=1` e `DATA_ROOT` in `.env`, tutti i comandi `make` usano una macchina virtuale Colima propria, accesa solo quando serve. I passi sono nella [guida](https://agentengineering.it/dc-monitor/guida/).

    make mac-start     # accende la macchina, avvia l'applicazione, la controlla e rifà il calcolo se serve
    make mac-stop      # ferma tutto; da fare prima di espellere il disco
    make mac-status    # macchina, contenitori e spazio
    eval "$(make -s mac-env)"     # per usare docker a mano nella stessa finestra

- La macchina e la base di dati stanno in `$DATA_ROOT/dc-monitor-colima`, fuori dalla cartella dei dati, che i contenitori vedono. Il disco deve essere APFS e il percorso della macchina non può superare 52 caratteri.
- La macchina vede solo la cartella dei dati e `pages/data` del repository. Docker Desktop, il contesto Docker attivo e gli altri profili Colima non cambiano.
- Il calcolo all'avvio si decide con `make refresh`: confronta il codice della stima e le fonti con l'impronta dell'ultimo calcolo accodato, in `.calc_code.json` nella cartella dei dati. Un altro paese si sceglie con `COUNTRY=FR`.
- Misure scelte: 4 processori, 6 GB di memoria e un disco virtuale fino a 60 GB, che occupa solo ciò che usa. Si cambiano esportando `DC_MONITOR_MAC_CPU`, `DC_MONITOR_MAC_MEMORY_GB` e `DC_MONITOR_MAC_DISK_GB` prima di `make mac-start`. Il disco virtuale si può solo ingrandire.
- Qui PostGIS è l'immagine `imresamu/postgis:17-3.5`, nativa per arm64. Non è quella ufficiale, che resta in uso altrove. Una base di dati si porta dall'una all'altra con `make backup` e `make restore`.

Registri: `make logs` per tutti i servizi, `docker compose logs -f web` per l'API, `docker compose logs -f worker` per il worker. Stato ed esito dei lavori si leggono con `make jobs`; l'esito di ogni esecuzione mensile è anche nella tabella `run_log` e in `data/run_log.jsonl`.

Provato il 16 dicembre 2026 su una copia pulita del repository, con il solo `.env`:

- `docker compose up` ha avviato i quattro servizi; al primo avvio l'API ha letto OpenStreetMap da Overpass e il dataset di Ember dal vivo e ha scritto l'Italia nella base di dati: 72 siti, 1,37 Mt CO₂, forbice 0,73–2,19;
- pagina e API rispondevano tramite il proxy in HTTPS, con compressione zstd, HSTS e la Content-Security-Policy dell'applicazione; `/api/docs` rispondeva 404;
- tutti i processi giravano con utenti senza privilegi (1000 e 999) e la base di dati non aveva porte pubblicate;
- l'aggiornamento con `git pull` e `docker compose up -d --build` ha funzionato;
- dopo aver cancellato tutte le esecuzioni, `make restore` ha riportato 1 esecuzione e 72 siti, di nuovo serviti dall'API;
- nelle immagini non c'è `.env` e la cronologia non contiene la password.

## Più paesi e vista mondiale

La pipeline gira su più paesi in serie (issue #9):

    python -m pipeline.run_all --countries IT,FR,DE,ES,NL
    python -m pipeline.run_all --countries IT,FR,DE --osm-dir estratti/     # legge estratti/dc_XX.geojson e dc_XX.date
    python -m pipeline.run_all --countries IT,FR --restart                   # ricomincia da capo

- Su scala mondiale Overpass pubblico non è utilizzabile: la strada è un estratto per paese filtrato con osmium (vedi [Ingresso da estratto OSM con osmium](#ingresso-da-estratto-osm-con-osmium)). Con Overpass dal vivo fra un paese e l'altro c'è una pausa di 60 secondi.
- Lo stato sta in `data/run_all_state.json`: una nuova esecuzione salta i paesi già fatti e riprova quelli falliti. Un paese che fallisce è riportato nel riepilogo e non ferma gli altri.
- I paesi con più zone di rete (Stati Uniti, Canada, Australia, Brasile, Cina, India, Russia) si saltano con un messaggio, perché una media nazionale sarebbe un valore inventato, finché la issue #14 non porta l'intensità per zona. Si salta anche un paese senza intensità carbonica nel dataset di Ember. Elenco e pausa stanno in `RUN_ALL` in `pipeline/config.py`.
- I totali nazionali per la calibrazione stanno in `data_reference/national_it_mw.csv`, con il tipo di valore (installata, contrattualizzata, stimata dal consumo), l'anno e la fonte. Un valore senza fonte https non calibra. Oggi c'è solo l'Italia (609 MW, Politecnico di Milano); gli altri paesi usano la stima dalla sola geometria OSM, che può sbagliare per difetto o per eccesso.

Alla fine la pipeline scrive `data/summary_WORLD.json` e `data/sites_WORLD.geojson`, serviti da `/api/world/summary` e `/api/world/sites`. Il riepilogo mondiale riporta:

- il totale dei paesi elaborati, con la forbice come somma delle forbici dei paesi;
- quanti paesi sono calibrati e quanti no;
- la quota del consumo mondiale di riferimento coperta, con la sua forbice;
- la classifica dei paesi;
- i paesi falliti e saltati con il motivo, e l'avviso che i paesi non elencati non sono stati elaborati.

Il riferimento mondiale è la stima dell'IEA, Energy and AI (aprile 2025, CC BY 4.0), letta il 16 dicembre 2026: «Data centres accounted for around 1.5% of the world's electricity consumption in 2024, or 415 terawatt-hours (TWh)». La issue cita 485 TWh per il 2025, ma quel valore non compare nelle pagine lette: si usa il dato del 2024 e il riepilogo dichiara la differenza di anno.

Se esiste il riepilogo mondiale, la mappa parte dalla vista «Mondo (paesi elaborati)». A bassa scala MapLibre raggruppa i cerchi vicini; un clic su un gruppo avvicina la mappa, un clic su un sito apre il suo paese e la sua scheda. Il riquadro mostra il totale, «Altri numeri, fonti e dati» la quota del riferimento, e il pulsante «Paesi» la classifica: una riga apre il paese. Controllato il 16 dicembre 2026 in Chromium con 20.001 siti sintetici su sei paesi: vista mondiale pronta in 2,8 secondi, 60 fotogrammi al secondo durante trascinamento e zoom. I siti di tutti i paesi arrivano in un solo file con campi ridotti, circa 7 MB per 20.000 siti; con molti più siti servirà il caricamento per riquadro visibile.
