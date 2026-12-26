# dc-monitor: istruzioni per Claude Code

Sito che mappa i data center su OpenStreetMap, ne stima le emissioni e usa Copernicus come verifica. Le pagine in `docs/riferimenti/` spiegano il modello, le fonti e i limiti (`calcolo.md`, `verifica.md`): leggile prima di lavorare a una issue.

## Il principio che non si tocca

Le emissioni sono **stimate**, mai misurate. Il satellite può smentire una stima o segnalarla come incompleta, non confermarne il valore. Nessun testo dell'interfaccia, del README, di `docs/` o dell'API deve dire o lasciar intendere che Copernicus "conferma" o "misura" le emissioni di un sito. Ogni numero mostrato porta la sua forbice e la sua etichetta di affidabilità.

Il modello propone, una persona approva. Un modello linguistico, quello del client MCP (issue #91), può leggere fonti e proporre valori o testi, ma nessun valore che produce entra nella stima senza una fonte citata alla lettera e l'approvazione di una persona. Il motore in `pipeline/estimate.py` resta deterministico, e al fornitore si inviano solo dati pubblici.

## Come è fatto

- `pipeline/config.py`: tutte le ipotesi della stima (densità, carico, PUE). Sono scelte dichiarate.
- `pipeline/osm.py`: lettura Overpass, geometria, rimozione dei doppi conteggi.
- `pipeline/carbon.py`: intensità carbonica per paese (Ember via Our World in Data) e, per l'Italia, corretta per regione con i fattori ISPRA (`data_reference/regional_ci_IT.csv`, issue #14).
- `pipeline/declared.py` e `data_reference/declared_power.csv`: potenze dichiarate dagli operatori e regole di idoneità; un dato limita la stima solo se è un massimo documentato e verificato da una persona, mai se è un obiettivo o un minimo (issue #103).
- `pipeline/cited.py`: gestore, data di apertura e potenze citate (issue #126) da `calibration_sites.csv` e `declared_power.csv`, accanto ai dati di OSM e mai al loro posto; `python -m pipeline.cited --country IT` li aggiunge ai dati già calcolati e si ferma se una potenza o un consumo dichiarato cambierebbe la stima.
- `pipeline/service.py` e `data_reference/service_status.csv` (issue #140): un sito aperto dopo la data dello scenario, o ancora in costruzione, vale zero solo con fonte citata e approvazione di una persona (`checked_at`); la sua potenza resta non attribuita e gli altri siti non cambiano. Lo zero non è una stima: ogni pagina e file lo dice.
- `pipeline/searches.py` e `pipeline/air_stations.py`, con `declared_energy.csv` e `source_searches.csv` in `data_reference/` (issue #126): consumo dichiarato, ricerche già fatte e centralina NO2 di ARPA Lombardia più vicina; solo un consumo idoneo, verificato da una persona, prende il posto dell'energia calcolata del sito. «Non trovato» dice dove si è cercato, mai che il dato non esista.
- `pipeline/propose_power.py`: lettura protetta di una fonte e controlli sulle proposte di potenza (issue #91), scritte in `proposals/` nella cartella dei dati e mai lette dalla stima.
- `pipeline/coverage.py` e `data_reference/known_sites.csv`: copertura di OSM rispetto ai data center noti da fonti con licenza compatibile; i candidati non entrano nella stima.
- `pipeline/report.py` e `web/report.html`: report per paese con numeri dal calcolo, commento assistito controllato, bozza fino all'approvazione di una persona.
- `pipeline/run_all.py` e `pipeline/national.py`: esecuzione su più paesi con ripresa, riepilogo mondiale, totali nazionali con fonte in `data_reference/national_it_mw.csv`.
- `pipeline/store.py` e `db/migrations/`: archivio PostGIS con storico (asyncpg, senza ORM); la connessione arriva solo da `DC_MONITOR_DATABASE_URL`.
- `pipeline/jobs.py` e `pipeline/worker.py`: coda dei lavori in PostGIS ed esecuzione, un solo worker (issue #89): ogni mese un lavoro per paese con bozza del report, ogni anno Ember, controllo dei file di riferimento e, in modalità personale, medie ENTSO-E come proposta; non approva report e non scrive in `data_reference/`.
- `pipeline/scheduler.py`: esecuzione mensile senza base di dati, e il singolo giro che il worker riusa.
- `pipeline/mcp_server.py`: server MCP locale (issue #90) su 127.0.0.1: legge dalla base di dati, accoda lavori, prepara l'istantanea e registra le proposte del client; non approva nulla e non legge mai `personal/`, perché ciò che restituisce arriva al fornitore del modello.
- `pipeline/estimate.py`: motore deterministico potenza, energia, emissioni e calibrazione, con i massimi documentati e la potenza non attribuita (`allocate`).
- `pipeline/s5p.py`, `pipeline/sentinel2.py`: richieste alla Statistical API del Copernicus Data Space, con token che si rinnova, ripetizione su 429 e 5xx e conteggio delle unità di elaborazione.
- `pipeline/calibration.py`, `scripts/calibrate_rules.py` e `data_reference/calibration_sites.csv`: taratura delle soglie su siti dalla storia nota e controlli negativi (issue #4); le date di esercizio documentate entrano nel confronto NO2.
- `pipeline/verify.py`: regole dello stato di verifica (funzioni pure), registro delle osservazioni per mese, raccolta incrementale e serie per i grafici della scheda (`site_chart`, issue #57).
- `pipeline/zonal.py` e `data_reference/zones_IT.csv`: modalità personale (issue #73), intensità oraria per zona da ENTSO-E con il token dell'utente; le serie orarie stanno in `data/personal/` e non entrano mai nei file pubblici; solo le medie annue e mensili per zona sono pubblicate, da `data_reference/zonal_IT_<anno>.json` (issue #81), e non entrano nello ZIP ODbL.
- `pipeline/no2_layer.py`: immagini mensili NO2 Sentinel-5P per il livello della mappa (issue #7), scritte dalla pipeline con `--no2-layer` e servite dall'API; il browser non parla con Copernicus.
- `pipeline/verification_bundle.py`: pacchetto dei risultati della verifica per le installazioni senza credenziali Copernicus (issue #56): porta osservazioni, mai verdetti; si valida sempre prima di caricarlo.
- `pipeline/criticality.py`: criticità dei siti sulla mappa (issue #82): segnali da funzioni pure, NO2 dell'aria attorno ai siti dal registro o da Sentinel-5P; dicono dove manca un dato, mai quanto emette un sito. La pagina `docs/algoritmi/criticita.md` spiega come colmare ciascuna.
- `pipeline/analysis.py`: aggregati, sensibilità, scenari su un sito (`SCENARIOS`, ipotesi separate dalla stima), controlli sui valori e confronto fra esecuzioni (funzioni pure); i confini delle regioni stanno in `pipeline/boundaries/`.
- `pipeline/ai.py`: controlli su ciò che propone il modello del client MCP (issue #91): schema, citazioni alla lettera, provenienza. Il progetto non chiama alcun modello.
- `pipeline/zone.py`: zona dell'installazione (issue #115), un riquadro letto da `DC_MONITOR_BBOX`: il calcolo resta nazionale, l'API filtra ciò che mostra; la forbice di una parte dei siti sta in `analysis.subset_powers` e, uguale, in `web/sums.js`.
- `pipeline/places.py`: regione, provincia e comune di ogni sito dai confini amministrativi di OpenStreetMap, in qualunque paese (issue #113); livelli in `PLACES`; non tocca la stima.
- `pipeline/paths.py`: cartella dei dati (issue #88): `DC_MONITOR_DATA`, poi `$DATA_ROOT/dc-monitor`, poi `data/`; se il disco manca si ferma, non crea nulla.
- `pipeline/workbook.py` e `workbook_texts.json` (issue #129): file Excel di una regione, composto dai dati già pubblicati senza altri calcoli; vuoto vuol dire «non noto», mai zero, niente medie ENTSO-E. Le regole sui dati mancanti ripetono `web/facts.js` e un test le confronta: si cambiano insieme.
- `pipeline/run.py`: esecuzione per paese, scrive `data/sites_XX.geojson`, `data/summary_XX.json` e `data/analysis_XX.json`.
- `pipeline/opendata.py` (issue #113): registro open data per regione in `pages/data/opendata/`, composto da `publish.py` dagli stessi dati; nel file da completare si scrive solo ciò che identifica il sito, mai i nostri dati citati; una cartella per ogni regione con almeno un sito, nei paesi di `COUNTRIES`.
- `pipeline/publish.py`: istantanea pubblica in `pages/data/` (issue #85), unico passaggio verso GitHub Pages: elenco chiuso di file ammessi, controlli, storico delle pubblicazioni e manifesto; mai copiare file a mano in quella cartella.
- `api/main.py`: API FastAPI di sola lettura e file statici, con salute, cache e limite di richieste.
- `compose.yaml`, `Dockerfile`, `proxy/`, `.env.example`: messa in esercizio (issue #13); nessun segreto nei file tracciati.
- `.claude/skills/dc-monitor/`, `scripts/site_update.py` e `scripts/weekly.sh` (issue #92): aggiornamento dei dati del sito con i comandi `make site-*` e una pull request di soli dati; le decisioni stanno nello script, la skill le racconta. Il controllo settimanale dà a Claude un elenco chiuso di comandi: non aggiungervi `ACCEPT=1`, approvazioni o merge.
- `scripts/mac.sh` e i comandi `make mac-*`: macchina Colima propria su un disco esterno (issue #101), attiva con `DC_MONITOR_COLIMA=1`; non tocca Docker Desktop né gli altri profili Colima.
- `web/lacune.html`, `web/gaps.js` e `web/countries/`: pagina delle lacune (issue #113 e #127): dati già disponibili, dati che mancano con lo stato della ricerca (`datumState` in `web/facts.js`), una richiesta per destinatario; norme, destinatari e testi stanno nel pacchetto del paese; un registro è pubblico solo con la pagina ufficiale, altrimenti «non verificato», mai «assente».
- `web/manifesto.html` e `web/manifesto-en.html` (issue #128): il manifesto, testo unico e breve; solo «A che punto siamo» si conta dai dati (`declaredCounts` in `web/gaps.js`). `dati-aperti.html`, `open-data.html` e `MANIFESTO.md` sono rimandi; la guida a OpenStreetMap è in `docs/contribuire.md`, come colmare i segnali in `docs/algoritmi/criticita.md`.
- `README.md` e `docs/riferimenti/` (issue #110): il README è breve, con schermate in `docs/immagini/` e il collegamento al sito; i dettagli tecnici stanno solo nelle pagine di riferimento.
- `docs/guida.md` e `docs/en/guida.md`: installazione, primo calcolo e collegamento di Claude (issue #90).
- `scripts/build_pages.py`, `docs/`, `zensical.toml`, `pages/data/` e `.github/workflows/pages.yml`: sito GitHub Pages (issue #69), con la mappa in sola lettura come pagina iniziale, dalle risposte dell'API salvate come file, e la wiki; il flusso usa solo l'istantanea in `pages/data/`, senza Copernicus né segreti (issue #86); il pacchetto dei risultati non si pubblica.
- `docs/` e `scripts/wiki.py`: wiki del progetto (issue #110), per chi non lo conosce; ogni pagina ha la gemella in `docs/en/` e una voce nel menu di `zensical.toml`. I numeri dell'istantanea e le ipotesi si scrivono come segnaposto (`{{s:…}}`, `{{c:…}}`, `{{es:…}}` per gli esempi fissi di `docs/esempio.json`), mai a mano; un percorso sbagliato lo ferma `tests/test_wiki.py`.
- `web/`: mappa MapLibre GL JS senza build, con sfondo PMTiles servito in proprio; librerie in `web/vendor/`, testi in `web/i18n/`. La scheda separa per provenienza ciò che è stimato, misurato dal satellite (terreno e aria, mai la CO₂), dichiarato da una fonte e mancante: le frasi le sceglie `web/facts.js`, funzioni pure (issue #113); il territorio scelto (regione, provincia, comune) e il suo totale stanno in `web/territory.js`, funzioni pure (issue #115); il livello NO2 è sempre acceso, con la riga che dice che non sono le emissioni dei data center.

## Comandi

    python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
    python -m pytest -q
    python -m pipeline.run --country IT --national-mw 609
    python -m pipeline.run_all --countries IT,FR,DE --osm-dir estratti/
    uvicorn api.main:app --reload
    python -m pipeline.jobs list    # coda del worker, richiede DC_MONITOR_DATABASE_URL

I test dell'archivio partono con `DC_MONITOR_TEST_DATABASE_URL` verso un PostGIS in contenitore. La verifica satellitare richiede `CDSE_CLIENT_ID` e `CDSE_CLIENT_SECRET` nell'ambiente, oppure un pacchetto dei risultati (`DC_MONITOR_VERIFICATION_URL` o `--verification-bundle`). I passi assistiti da un modello arrivano dal client collegato al server MCP: il progetto non ha chiavi di modelli. Non scrivere mai credenziali in file tracciati.

## Regole di lavoro

- Una issue per ramo e per pull request. Il titolo del commit dice cosa cambia, il corpo cita la issue.
- I test non usano la rete: i servizi esterni si sostituiscono con funzioni finte o risposte registrate in `tests/fixtures/`.
- La logica che decide (stime, soglie, classificazioni) sta in funzioni pure con test su valori noti. Le chiamate di rete stanno in funzioni separate.
- Ogni nuova ipotesi numerica va in `config.py` o in `verify.Rules`, con un commento che dice che cosa rappresenta, e va elencata in `docs/riferimenti/calcolo.md`.
- Ogni dato esterno nuovo porta fonte, licenza e data di lettura nel riepilogo e in `docs/riferimenti/calcolo.md`.
- I testi che arrivano da OpenStreetMap entrano nella pagina solo con `textContent`, mai come HTML.
- La pagina non usa script o stili da domini esterni. Se serve una nuova origine, aggiorna la Content-Security-Policy in `api/main.py` e spiega perché nella pull request.
- Interfaccia e documentazione sono in italiano e in inglese (issue #38). I testi della pagina stanno in `web/i18n/it.json` e `web/i18n/en.json`, con le stesse chiavi: un testo nuovo va aggiunto in entrambi. I testi prodotti dalla pipeline e mostrati nella pagina hanno il campo `_en` accanto a quello italiano. README, manifesto e licenza dei dati hanno la versione `.en.md`, le pagine di `docs/` la gemella in `docs/en/` (la pagina di metodologia: `methodology.html`) e una modifica a un documento va riportata nell'altra lingua nella stessa pull request. I commenti del codice restano in italiano. Nel README e nei testi niente tabelle: prosa ed elenchi.
- Se un servizio reale risponde in modo diverso da quanto il codice si aspetta, correggi il codice e aggiungi un test con la risposta osservata.

## Organizzazione del lavoro

Queste regole valgono solo per la sessione principale, che fa da tech lead (previsto Opus 5.6). Un agente che esegue un incarico segue l'incarico e non ne lancia altri.

Il lead legge la issue, decide interfacce e ipotesi numeriche, scrive gli incarichi, integra e apre la pull request. Il merge spetta a una persona. Gli agenti stanno in `.claude/agents/`:

- `sviluppatore` (Sonnet): un pezzo circoscritto di codice con i suoi test.
- `documentazione` (Sonnet): README, `docs/` e testi dell'interfaccia nelle due lingue.
- `controllore` (Haiku): controlli meccanici in sola lettura.
- `revisore` (Opus): rilettura del diff completo a contesto pulito, prima della pull request.

Come si delega:

- Le modifiche piccole le fa il lead: si delega quando il lavoro è indipendente e abbastanza grande da ripagare l'incarico.
- Prima si fissa il contratto, poi partono gli agenti. L'incarico dice obiettivo, file assegnati, firme e formati, criterio di accettazione e commit di partenza.
- Un file ha un solo agente alla volta, in particolare `web/app.js`, i due README, `web/i18n/` e `compose.yaml`.
- Al massimo tre agenti insieme; chi scrive in parallelo lavora in un worktree separato.
- Il lead legge il diff ed esegue i test di persona prima della pull request: il resoconto di un agente non è una prova.
- Dopo due tentativi falliti di un agente, il lavoro torna al lead.

## Stato al 24 dicembre 2026

Verificato su dati reali: la lettura di OpenStreetMap da Overpass (13 e 16 dicembre 2026, 71 e poi 72 siti per l'Italia, risposte registrate in `tests/fixtures/`), il dataset di Ember, Wikidata, il primo avvio completo con Docker Compose, il ripristino della base di dati da una copia e la verifica Copernicus (22 dicembre 2026, issue #3: Sentinel-2 e Sentinel-5P sull'Italia, risposte in `tests/fixtures/cdse_*.json`, costi e comportamenti osservati in `docs/riferimenti/verifica.md`; `scripts/probe_cdse.py` ripete la prova). I passi assistiti (issue #91) sono stati provati il 24 dicembre 2026 con Claude Code collegato al server MCP: una proposta di potenza da una fonte reale e i commenti al report nelle due lingue. Lo stesso giorno il giro completo dei dati è stato eseguito dal vero: ricalcolo dell'Italia con verifica Copernicus, circa un'ora, e pull request di soli dati aperta con `make site-pr` (#108). Non ancora provato dal vero: il controllo settimanale pianificato. Le soglie NDVI di `verify.Rules` sono tarate su 14 siti noti e 12 controlli negativi (issue #4, `scripts/calibrate_rules.py`); quelle NO2 restano ipotesi: rumore misurato ±8%, nessun caso di combustione in loco per provarle. Lo stato di ogni issue, le decisioni aperte e l'ordine di lavoro sono nella issue #15 (Roadmap), fissata in cima all'elenco.
