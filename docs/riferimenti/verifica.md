# Verifica, criticità e prove

Che cosa controlla il satellite, con quali soglie, e che cosa è stato provato su dati veri. Nessun controllo conferma le emissioni stimate di un sito.

## Lo stato di verifica satellitare

Si attiva con `--verify` e produce uno fra quattro esiti per sito.

**Coerente.** L'impronta risulta costruita e, dove il segnale è misurabile, l'NO2 non è aumentato dopo l'apertura.

**Sottostimato.** L'NO2 attorno al sito è aumentato dopo l'apertura. È l'indizio di una combustione in loco, turbine o generatori, che la stima da rete non contiene.

**Smentito.** L'impronta è ancora terreno vegetato. La stima del sito viene azzerata e la sua potenza non entra nella ripartizione.

**Non verificabile.** Il sito è mappato come punto, ha un'impronta sotto i 1000 m², è un campus con vegetazione, oppure mancano osservazioni utili.

I due controlli funzionano così.

Il controllo **edificio** legge la serie mensile di NDVI Sentinel-2 dentro l'impronta. Un mese conta solo se almeno metà dei pixel del poligono è senza nubi, ombre o neve (`s2_min_valid_fraction` = 0,5): a Noviglio il gennaio 2026 aveva 10 pixel validi su 1797 e non deve spostare la data dei lavori. NDVI medio dell'ultimo anno sopra 0,40 significa vegetazione, quindi sito smentito. Fa eccezione un **campus** (issue #199): il suo contorno è un terreno che il modello suppone edificato solo al 30%, quindi il verde è atteso e il sito resta non verificabile. Il prezzo è che un campus ancora tutto campo non viene più segnalato. Sotto 0,25 significa superficie costruita o suolo nudo, quindi compatibile. L'ultimo mese vegetato della serie data la rimozione della vegetazione, usata come data di apertura.

Il controllo **NO2** confronta il rapporto fra il valore sul sito e lo sfondo regionale nei 24 mesi prima dell'apertura con lo stesso rapporto dopo, saltando i primi 6 mesi. Un aumento di almeno il 20% è un'anomalia. Il confronto sullo stesso luogo elimina l'effetto della città vicina, che renderebbe ingannevole il valore assoluto. Viene eseguito solo sui siti sopra i 20 MW stimati e solo se la data di apertura cade nel periodo osservato. Dopo l'avviamento si guardano 24 mesi (`no2_after_months`), e si chiede a Sentinel-5P solo quella finestra, perché ogni anno di dati giornalieri richiede circa 75 secondi di elaborazione. La media mensile si calcola dai valori giornalieri e vale solo con almeno 5 giorni osservati (`no2_min_days`). Come data di apertura si usa l'entrata in esercizio documentata, quando c'è; altrimenti la rimozione della vegetazione.

Tre limiti vanno detti chiaramente. L'NDVI non distingue un edificio finito da un cantiere o da un piazzale: il controllo può smentire, non certificare che il data center sia in funzione. Senza una data di esercizio documentata, la data di apertura è in realtà la data di inizio cantiere. Le soglie NDVI sono tarate su casi reali; quelle NO2 no, perché manca un caso di combustione in loco con cui provarle (vedi sotto).

### Le immagini prima e dopo

Quando il controllo trova il mese in cui la vegetazione è stata rimossa, `pipeline/views.py` legge due immagini Sentinel-2 dello stesso riquadro di 1 km (issue #185): una dell'ultima stagione maggio–settembre finita prima di quel mese, una dell'ultima stagione completa. Ognuna è un solo giorno sereno, con la sua data. Aiutano a capire il sito: non cambiano né lo stato di verifica né la stima, e non dicono che cosa c'è nell'edificio.

La prova del 27 dicembre 2026 ha riguardato i 13 siti con lavori visti dal satellite. Per tutti c'era un giorno sereno prima e uno dopo. Il cambiamento si vede in 11 siti; non si distingue nei due con un'impronta sotto i 1500 m², che per questo restano fuori. Un'immagine già letta si conserva, e quella recente si rinnova una volta l'anno. Se il servizio non risponde resta quella di prima.

### Dove Sentinel-2 non arriva

Un punto senza contorno e un'impronta sotto i 1000 m² non si possono controllare con Sentinel-2. Per questi siti `pipeline/built.py` legge due mappe Copernicus già pronte, entro 50 m (issue #183). Il risultato sta nel campo `built`, a parte: non cambia né lo stato di verifica né la stima.

- **Copertura del suolo 2020**, in tutto il mondo: dice se c'era qualcosa di costruito. Contano anche strade e parcheggi. Secondo il rapporto di validazione, in Europa solo il 55,3% dei pixel segnati come costruiti lo è davvero.
- **Altezza degli edifici 2021**, solo in alcune città: dice se la mappa segna un edificio. Il fornitore scrive che non è ancora validata. Se entro 1 km non c'è nessun edificio, la zona vale come non coperta.

Gli esiti sono `presente`, `assente`, `non_coperto` e `non_letto`. «Presente» non vuol dire che l'edificio sia il data center. «Assente» invita a controllare la posizione su OpenStreetMap, oppure indica un edificio più recente della mappa. Le due mappe sono edizioni fisse: una lettura riuscita resta valida finché il sito non si sposta. Se il servizio non risponde l'esito è `non_letto`, mai «assente», e il calcolo prosegue.

Prova del 27 dicembre 2026 su 12 luoghi noti: 4 campi risultano coltivati, 8 fra parcheggi e magazzini risultano costruiti. La mappa delle altezze non segna edifici su 3 dei 4 parcheggi.

Per l'aria non c'è una fonte equivalente. Sotto i 20 MW stimati nessun dato aperto di Copernicus separa un data center dalla zona attorno: restano la centralina al suolo più vicina, i dati dichiarati e i registri dei generatori.

### Taratura delle soglie (issue #4)

Le soglie sono state confrontate il 23 dicembre 2026 con due insiemi di casi reali, usando le serie lette da Copernicus e registrate in `tests/fixtures/`. `python -m scripts.calibrate_rules` ripete il confronto senza rete.

- **Siti dalla storia nota.** `data_reference/calibration_sites.csv` raccoglie 59 dati su 24 siti italiani: inizio lavori, entrata in esercizio, potenza, uso del suolo precedente e, dalla issue #126, gestore. Ogni dato ha la fonte e la frase copiata alla lettera. Le citazioni più importanti sono state ricontrollate sulla pagina, fra cui il comunicato dell'ECMWF sull'inizio dei lavori a Bologna nel dicembre 2018 e l'inaugurazione di Noviglio il 22 settembre 2026.
- **Controlli negativi.** Dodici poligoni OSM che non sono data center, a sud di Milano, scelti con una regola fissa (i primi quattro per identificativo in ogni classe): quattro campi, quattro parcheggi, quattro capannoni.

Esito del controllo **edificio**, su 14 siti noti con un'impronta osservabile: 13 classificati come atteso.

- Dove la data si ricava, la rimozione della vegetazione precede sempre l'entrata in esercizio, di 11–39 mesi. Noviglio: lavori da novembre 2023, esercizio da settembre 2026.
- I siti costruiti prima della serie (Eni Ferrera, Stack Siziano) risultano già costruiti. Quelli su aree già impermeabilizzate o in edifici esistenti (ECMWF Bologna, Data4 Cornaredo) risultano costruiti ma non datati, come ci si aspetta.
- L'unico caso che non torna è Avalon 3 a Milano. I lavori sono iniziati a ottobre 2021, ma il lotto aveva NDVI 0,07 già nel 2018: il controllo non può datare un cantiere su un'area già senza vegetazione.
- Fra i controlli negativi nessun campo risulta costruito. Tre risultano vegetati, uno con NDVI 0,39 resta «non verificabile». Sette parcheggi e capannoni su otto risultano costruiti, il parcheggio che resta è «non verificabile». È il limite noto: il controllo vede la superficie, non che cosa c'è dentro, e l'identità del sito la dà OpenStreetMap.
- Le soglie restano 0,40 e 0,25. Sui siti noti danno gli stessi esiti in tutto l'intervallo 0,35–0,40 per 0,25–0,30. I 34 siti italiani osservati hanno NDVI recente fino a 0,22. Abbassare la soglia del vegetato a 0,35 classificherebbe anche il quarto campo, ma quattro campi sono pochi e un falso «smentito» azzera la stima di un sito vero.

Esito del controllo **NO2**, su 9 siti con entrata in esercizio documentata: il rapporto sito/sfondo dopo l'avvio cambia fra −8% e +3%, e nessun sito supera la soglia del 20%. È quello che ci si aspetta da data center alimentati dalla rete. Fra −8% e +3% sta il rumore del segnale, e la soglia è oltre il doppio. Nessun sito di riferimento ha però generazione in loco documentata dopo il 2018: che il controllo riesca a vedere una combustione vera resta non provato, e la soglia resta un'ipotesi.

Una correzione è venuta dalla taratura. Il confronto NO2 usava come data di apertura la rimozione della vegetazione, cioè l'inizio dei lavori. Ora usa la data di entrata in esercizio documentata in `calibration_sites.csv`, quando c'è. A Noviglio il confronto precedente metteva a paragone il prima e il durante del cantiere. Ora il sito risulta «non verificabile» finché, dopo l'avvio, non ci saranno abbastanza mesi da confrontare.

Un dato secondario resta da verificare: il poligono OSM w1115952168 a Bologna perde la vegetazione nel dicembre 2018, lo stesso mese dell'inizio dei lavori dell'ECMWF, ma nessuna fonte dice che faccia parte di quel sito.

## Criticità sulla mappa (issue #82)

I segnali di criticità, nella scheda e nei filtri dell'elenco, mostrano dove la stima o l'ambiente chiedono attenzione. I segnali si calcolano in `pipeline/criticality.py` con funzioni pure, dopo la verifica, e non cambiano la stima. Nessuno misura le emissioni di un sito: ognuno indica un dato che manca, e la pagina [Le criticità](../algoritmi/criticita.md) spiega per ciascuno chi lo ha e che cosa si può fare.

- **Sottostimato**: lo stato di verifica omonimo, cioè NO2 in aumento dopo l'apertura.
- **Smentito**: lo stato di verifica omonimo, cioè impronta ancora vegetata.
- **Combustione senza verifica**: generatori a combustione mappati in OSM, oppure potenza stimata sopra la soglia NO2 (20 MW), e nessun confronto NO2 riuscito.
- **Aria già carica**: media degli ultimi dodici mesi di NO2 troposferico Sentinel-5P nella cella di 0,1° (circa 11 × 8 km) che contiene il sito, sopra 100 µmol/m². È contesto ambientale: dice quanto è carica l'aria della zona, non quanto NO2 produce il data center.
- **Punto cieco**: sito che Sentinel-2 non può controllare. Un punto lo è sempre, perché la sua dimensione non si conosce e riceve la potenza ipotizzata uguale per tutti, salvo dove una fonte dichiara quella installata; un'impronta sotto i 1000 m², quando la potenza stimata arriva a 5 MW. Un sito grande senza esito, per nubi, superficie mista o servizio non disponibile, non è un punto cieco: la scheda ne riporta il motivo.

«Aria già carica» colora i cerchi della mappa quando si sceglie «Aria della zona»; la scheda elenca tutti i segnali nell'ordine qui sopra, ognuno con il link al paragrafo di quella pagina. L'NO2 dell'aria si legge solo con le credenziali CDSE, con una richiesta per cella (i siti della stessa cella la condividono, più celle in parallelo) e il registro delle osservazioni come per la verifica; le esecuzioni successive chiedono solo i mesi nuovi. Con il solo pacchetto dei risultati il segnale «aria già carica» manca.

La soglia di 100 µmol/m² è un'ipotesi da tarare. Nella prima esecuzione sull'Italia (23 dicembre 2026, 67 siti) le medie vanno da 18 a 116 µmol/m², con mediana 77: con 70 si accendeva metà dei siti, con 100 resta il terzo più carico, il nucleo dell'area milanese. In quella esecuzione: 4 siti con combustione senza verifica (fra 22 e 48 MW, Noviglio compreso), nessun sottostimato né smentito. La lettura dell'aria è costata una ventina di richieste e meno di un'unità di elaborazione, su 10.000 al mese gratuite, perché parte delle celle era già nel registro.

## Aggiornamento mensile della verifica e pacchetto dei risultati

L'applicazione si installa ovunque, ma le credenziali Copernicus sono personali e non si distribuiscono. La quota gratuita è di 10.000 unità di elaborazione al mese per account. Per questo la verifica funziona in due modi (issue #56).

- **Con le credenziali** (`CDSE_CLIENT_ID` e `CDSE_CLIENT_SECRET`) la pipeline chiede al servizio solo i mesi che mancano nel registro. A ogni esecuzione scrive anche `data/verification_XX.json`, il pacchetto dei risultati, che l'API serve all'indirizzo `/api/countries/XX/verification`.
- **Senza credenziali**, con `DC_MONITOR_VERIFICATION_URL` (per esempio `https://sito-che-verifica/api/countries/{country}/verification`), la pipeline scarica il pacchetto, lo controlla, lo carica nel registro e non chiede nulla al servizio. Si può indicare un file anche a mano, con `--verification-bundle`.
- **Senza nessuno dei due**, la verifica si salta e il registro dell'esecuzione pianificata lo dice.

Il pacchetto porta osservazioni, non verdetti: le serie mensili di NDVI e di NO2 con la data di lettura di ogni mese. La classificazione (coerente, smentito, ...) si rifà sempre in locale con le regole di `verify.Rules`. Così un pacchetto non può imporre un esito diverso da quello che il codice installato ricava dai dati.

Il registro tiene, per ogni sito e sensore, i mesi già chiesti con la data della lettura, anche quelli rimasti senza osservazioni valide. Una nuova esecuzione chiede i mesi mai chiesti e, fra gli ultimi tre, compreso quello in corso (`VERIFY_UPDATE["refresh_months"]` in `pipeline/config.py`), quelli letti in un mese precedente. Il mese appena chiuso può infatti ricevere ancora osservazioni, perché Sentinel-5P OFFL arriva con qualche giorno di ritardo: l'esecuzione del mese dopo lo rilegge. Due esecuzioni nello stesso mese non fanno richieste. L'esecuzione pianificata osserva dal luglio 2018 al primo giorno del mese in corso, escluso. Il registro sta nell'archivio PostGIS, nella tabella `observation_month`, oppure su disco in `data/cache/cdse/`.

Il confronto fra stima e satellite si legge su mesi e anni, non su giorni. Sentinel-2 dà un dato utile al mese per via delle nubi. L'NO2 di Sentinel-5P è giornaliero, ma con pixel di circa 5 km. La stima è annua per costruzione. Nessun dato Copernicus misura le emissioni di un sito. La pagina mostra l'ultimo mese con osservazioni e, quando le osservazioni vengono da un pacchetto, la sua data e la sua impronta.

Ogni pacchetto viene controllato prima di entrare nel registro.

- Si scarica solo da un indirizzo `https://` e fino a 50 MB (`VERIFY_UPDATE["bundle_max_bytes"]`).
- Formato e versione devono essere riconosciuti, e l'impronta SHA-256 deve coincidere con il contenuto.
- Ogni identificativo, mese e valore deve rientrare nei limiti: NDVI fra −1 e 1, NO2 fra −0,01 e 0,01 mol/m², giorni fra 0 e 31. Un valore fuori dai limiti fa rifiutare tutto il pacchetto.

L'impronta rileva un file danneggiato o troncato, non una falsificazione, perché chi altera il file può ricalcolarla. Per l'autenticità servirà una firma, non ancora prevista: finché manca, conviene indicare in `DC_MONITOR_VERIFICATION_URL` solo un sito di cui ci si fida.

Comandi:

    python -m pipeline.verification_bundle export --country IT      # scrive data/verification_IT.json dal registro
    python -m pipeline.verification_bundle import https://.../IT     # controlla e carica un pacchetto
    python -m pipeline.verification_bundle compare a.json b.json      # due letture dello stesso periodo

Prova sui dati reali del 23 dicembre 2026, Italia dal luglio 2018 al novembre 2026. Il primo giro con il registro vuoto ha fatto 68 richieste, consumato 134 unità di elaborazione e impiegato 18 minuti e mezzo. Il secondo, subito dopo, non ha fatto richieste e ha impiegato 47 secondi, quasi tutti per leggere OpenStreetMap, con gli stessi esiti. Il pacchetto dell'Italia pesa 434 kB e contiene 37 serie. Un'esecuzione senza credenziali che lo ha caricato ha dato lo stesso esito in tutti i 72 siti, senza chiamare il servizio.

Il confronto elenca i mesi in comune e quelli che differiscono di più del 5%. Due letture indipendenti dello stesso mese dovrebbero coincidere: una differenza indica che il servizio ha rielaborato i dati o che il pacchetto non va usato.

Decisione del 23 dicembre 2026: il progetto è d'uso personale, quindi nessuna istanza pubblica il pacchetto e la firma non è prevista. Ogni installazione con le proprie credenziali Copernicus lo scrive e lo usa in locale. Il meccanismo resta pronto: un'istanza pubblica potrebbe servirlo dalla propria API. A quel punto andrebbe aggiunta una firma, perché chi scarica possa verificare chi l'ha prodotto. I termini Copernicus, letti il 23 dicembre 2026, consentono di ridistribuire i dati derivati con l'attribuzione «Contains modified Copernicus Sentinel data [Year]», che il pacchetto riporta (vedi [Livello NO2 sulla mappa](interfaccia.md#livello-no2-sulla-mappa)).

## Stato delle verifiche

Verificato con test automatici su geometrie e serie di valore noto: calcolo delle aree, ricomposizione dei multipoligoni, rimozione dei doppi conteggi, aritmetica delle emissioni, calibrazione, regole dello stato di verifica, azzeramento dei siti smentiti, API e intestazioni di sicurezza. La pagina è stata controllata in un browser su dati sintetici, su desktop e su mobile, compreso il fatto che i nomi presi da OSM non possano iniettare HTML.

**Verificato contro Overpass il 13 dicembre 2026.** La query per l'Italia scritta con espressioni regolari sui valori dei tag andava in timeout su `overpass-api.de` dopo 136 secondi, mentre le altre due istanze restituivano pagine non JSON. Riscritta con confronti esatti (`telecom`, `building` e `industrial` uguali a `data_center` o `data_centre`) ha risposto in 42 secondi. La risposta è registrata in `tests/fixtures/overpass_IT_2026-12-13.json` e un test la usa.

Il risultato su quei dati, del 13 dicembre (i numeri di oggi sono sulla mappa):

- 77 elementi OSM: 48 way, 26 nodi, 3 relazioni.
- 71 siti tenuti: 43 edifici, 5 campus, 23 punti. Scartati 3 punti che cadevano dentro un poligono già contato; nessun campus con edifici mappati e nessun edificio annidato. Le 3 relazioni andavano perse, perché la query di allora non ne chiedeva i membri: corretto il 27 dicembre 2026 (issue #192).
- 20 siti senza nome e 31 senza operatore in OSM.
- La geometria da sola dà 181,9 MW IT. Il fattore di calibrazione `k` vale 3,35: per arrivare ai 609 MW nazionali le potenze vanno più che triplicate. La causa più probabile è la copertura incompleta di OSM, più che le densità ipotizzate, ma i dati attuali non permettono di separare le due cose (vedi #5 e #21).
- Il totale nazionale non cambia: 1,37 Mt CO2 l'anno, forbice 0,73–2,19.

Limiti noti emersi dal controllo dei dieci siti più grandi, annotati e non corretti nel codice perché non sono errori di lettura:

- Il sito più grande è un campus di 14,5 ettari a Noviglio, mappato solo come terreno: vale 116 MW stimati con la copertura edificata del 30%. Il valore dipende interamente da quell'ipotesi: l'unico dato pubblico trovato, 48 MW+ di carico IT, è un obiettivo di progetto del 2022 e non sostituisce la stima (vedi [Potenze dichiarate](calcolo.md#potenze-dichiarate)).
- Tre dei dieci edifici più grandi non hanno nome né operatore: sono taggati `building=data_center` ma non è possibile verificarli dalla sola OSM.
- Dopo la calibrazione un edificio di 1582 m² su 5 piani riceve 21 MW: il numero di piani conta quanto l'impronta.

**Verificato contro Copernicus il 22 dicembre 2026 (issue #3).** Prima esecuzione vera di `--verify` sull'Italia, dal luglio 2018 al dicembre 2026, con le risposte registrate in `tests/fixtures/cdse_*.json` e usate dai test. `python -m scripts.probe_cdse` ripete la prova su un sito. Il servizio si è comportato in modo diverso da quanto la documentazione lasciava intendere, e il codice è stato corretto:

- Con un intervallo mensile Sentinel-5P usa una sola acquisizione per mese: metà dei mesi risultava vuota per le nubi. Ora si chiedono intervalli giornalieri e la media mensile si calcola nella pipeline. Nel 2024 a Noviglio tutti i 12 mesi hanno un valore, con 12–28 giorni validi ciascuno.
- Con il filtro `timeliness: OFFL` il catalogo Sentinel-5P parte da luglio 2022: gli anni precedenti sono sotto `RPRO`, la rielaborazione. Il filtro è stato tolto.
- Una richiesta Sentinel-5P su 4,5 anni ha avuto risposta 504: le richieste si spezzano in tratti di un anno solare. Il servizio risponde 429 se si supera il limite: la richiesta viene ripetuta.
- I mesi senza dati hanno `"mean": "NaN"` scritto come stringa. Il token dura 30 minuti e la verifica di più: ora si rinnova da solo.
- Sentinel-2 conta come «senza dati» anche i pixel fuori dal poligono; i pixel del poligono sono in `geometryPixelCount`.

Valori osservati: NO2 troposferico fra 4·10⁻⁵ e 1,9·10⁻⁴ mol/m² attorno a Noviglio, più alto d'inverno, l'ordine di grandezza atteso.

Costi misurati, nell'intestazione `x-processingunits-spent`: circa 2,4 unità di elaborazione per un anno di dati giornalieri Sentinel-5P su un riquadro, e circa 1,6 per cinque anni di Sentinel-2 su un poligono di 14 ettari. La prima verifica completa dell'Italia è costata 78 unità e 38 richieste. La seconda, con le serie Sentinel-2 già in cache e Sentinel-5P esteso agli anni dal 2018, è costata 65 unità, 34 richieste e 19 minuti. Il ricalcolo completo dell'Italia con verifica, il 24 dicembre 2026, è durato circa un'ora. La quota gratuita del Copernicus Data Space è di 10.000 unità e 10.000 richieste al mese, con 300 al minuto (https://documentation.dataspace.copernicus.eu/Quotas.html, letta il 22 dicembre 2026). Il riepilogo riporta il consumo di ogni esecuzione in `verification.cdse_usage`. Le serie lette restano nell'archivio PostGIS oppure, senza archivio, in `data/cache/cdse/`, e una nuova esecuzione chiede solo i mesi mancanti (issue #56).

Esito su 72 siti: 34 coerenti, 38 non verificabili, nessuno smentito né sottostimato.

- Sentinel-2: 24 siti sono punti senza impronta e 14 hanno un'impronta sotto 1000 m². Dei 34 restanti, 21 erano già costruiti nel luglio 2018 e 13 mostrano la rimozione della vegetazione fra dicembre 2018 e maggio 2025.
- Noviglio: campo agricolo fino a ottobre 2023, NDVI fra 0,1 e 0,2 da novembre 2023. È coerente con l'avvio dei lavori annunciato per il 2023, ma non distingue un cantiere da un edificio finito.
- Sentinel-5P: il controllo è stato possibile su 3 siti, sopra 20 MW e con l'apertura nel periodo. Variazione del rapporto sito/sfondo: +1% a Noviglio, −1% e +1% per due edifici Stack Infrastructure. Nessuna anomalia, come ci si aspetta da siti alimentati dalla rete: alla scala di un pixel TROPOMI il data center non si distingue dallo sfondo. Gli altri 4 siti sopra 20 MW erano già costruiti all'inizio della serie.

Un primo tentativo di lettura reale del 12 dicembre 2026, fatto da un browser, era fallito su tutte e tre le istanze pubbliche: `overpass-api.de` ha risposto con un messaggio di blocco permanente delle richieste, le altre due con un errore interno del server. Tutte e tre rispondevano HTTP 200, e per questo la pipeline ora controlla il contenuto della risposta invece del solo codice di stato. Se il blocco dovesse ripetersi dal tuo terminale, la strada affidabile è l'estratto Geofabrik dell'Italia filtrato con osmium e letto con `--osm-geojson` (vedi [Ingresso da estratto OSM con osmium](installazione.md#ingresso-da-estratto-osm-con-osmium)).
