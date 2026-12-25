# dc-monitor

**Italiano** · [English](README.en.md)

Prototipo di un sito che mappa i data center su OpenStreetMap e ne stima le emissioni, con i dati Copernicus come livello di verifica. Paese pilota: Italia. La struttura è per paese, quindi si estende al mondo ripetendo la stessa esecuzione.

## Obiettivo del progetto

Rendere verificabili le stime dei consumi elettrici e delle emissioni associate ai data center, a partire dall’Italia. Ogni numero deve poter essere ricondotto a una fonte, a un perimetro e a ipotesi dichiarate. Il [manifesto di dc-monitor](MANIFESTO.md) ([English](MANIFESTO.en.md)) spiega gli impegni del progetto e il primo traguardo del pilota.

## Che cosa calcola, e che cosa no

Il numero principale è una **stima**, non una misura. Un data center inquina soprattutto attraverso l'elettricità che consuma, e quelle emissioni escono dalle centrali che alimentano la rete, non dall'edificio. Nessun satellite le vede sopra il sito. Per questo il modello ha due livelli tenuti separati.

**Livello 1, stimato.** Per ogni sito:

    emissioni (t CO2/anno) = potenza IT (MW) × fattore di carico × PUE × 8760 h × intensità della rete (g CO2/kWh) / 1000

È una stima *location-based* delle emissioni da consumo elettrico (Scope 2). Non include i generatori in loco, i contratti di acquisto di energia rinnovabile, l'acqua, le emissioni incorporate nella costruzione e nell'hardware.

**Livello 2, verificato.** Copernicus non conferma le tonnellate stimate: controlla due ingredienti del calcolo e può smentirli. Ogni sito riceve uno stato di verifica, descritto più sotto. Il satellite può azzerare una stima o segnalarla come incompleta, mai certificarne il valore.

## Da dove vengono i dati

L'anagrafica dei siti viene da OpenStreetMap tramite Overpass, con i tag `telecom=data_center`, `building=data_center` e `industrial=data_centre` in entrambe le grafie. Licenza ODbL 1.0, attribuzione «© OpenStreetMap contributors». Data di lettura: quella della base dati OSM riportata da Overpass, 13 dicembre 2026 per l'Italia. In alternativa a Overpass la pipeline legge un estratto OSM per paese filtrato con osmium (vedi «Ingresso da estratto OSM con osmium»): stessa licenza e stessa attribuzione, e la data di lettura è quella dell'estratto, indicata con `--osm-date`.

L'intensità carbonica della rete è il dato annuo per paese di Ember (CC BY 4.0), letto dal dataset energia di Our World in Data su GitHub. Per l'Italia il valore 2025 è 284,78 g CO2/kWh. Data di lettura: quella del download del file, registrata a ogni esecuzione.

Per l'Italia l'intensità si corregge per regione (issue #14), con i fattori di emissione per i consumi elettrici di ISPRA. La fonte è il rapporto «Settore elettrico: emissioni di CO2 e altri impatti», edizione 2026 (Rapporti 430/2026), tabella 2.3, anno 2024. È la colonna con l'import estero ripartito nei due macro-compartimenti, che ISPRA indica come la più realistica. Licenza: «Riproduzione autorizzata citando la fonte». I valori stanno in `data_reference/regional_ci_IT.csv`, letti il 23 dicembre 2026. Il metodo usato si chiama A: un sito riceve l'intensità nazionale Ember dell'anno più recente moltiplicata per il rapporto fra il fattore ISPRA della sua regione e quello italiano. In Lombardia, per esempio, 284,78 × 186,1 / 192,6 = 275,2 g CO2/kWh. Così il livello resta quello dell'ultimo anno, e dalle regioni si prende solo la differenza relativa. Un sito che cade fuori da ogni regione resta alla media nazionale.

Il fattore regionale tiene conto della produzione della regione, degli scambi con le altre regioni e dell'import. Lo fa con il modello che ISPRA stesso chiama «concettuale semplificato», e i valori cambiano molto da un anno all'altro: il Lazio è passato da 330,9 g/kWh nel 2023 a 174,2 nel 2024. Nelle regioni ricche di idroelettrico il fattore è molto basso (Trentino-Alto Adige 29,7, Valle d'Aosta 6,4), perché la produzione locale copre gran parte dei consumi. Il valore resta annuo. Un'intensità per zona di mercato e per ora richiederebbe i dati di produzione per fonte di Terna e ENTSO-E, che oggi non si possono ripubblicare senza un permesso (vedi la pagina «Dati aperti»).

Il totale nazionale di potenza IT serve per la calibrazione e va fornito a mano. Per l'Italia l'Osservatorio Data Center del Politecnico di Milano indica 609 MW IT installati nel 2025, valore letto il 12 dicembre 2026.

Le osservazioni satellitari vengono dalla Statistical API di Sentinel Hub sul Copernicus Data Space Ecosystem: NDVI da Sentinel-2 (`sentinel-2-l2a`, pixel di 10 m) e NO2 troposferico da Sentinel-5P (`sentinel-5p-l2`, pixel di circa 3,5 × 5,5 km). Servono credenziali OAuth gratuite.

I confini delle regioni, usati per l'intensità regionale e per gli aggregati dell'analisi, vengono da Natural Earth, Admin 1 – States, Provinces alla scala 1:10 milioni, versione 5.1.2, di pubblico dominio, letti il 16 dicembre 2026. Per l'Italia le unità sono le 110 province di Natural Earth, ciascuna con il codice ISO della sua regione; il nome della regione viene da `pycountry`. Il file estratto è `pipeline/boundaries/regions_IT.geojson` e si rigenera con `python -m pipeline.boundaries.genera <file Natural Earth> IT`. Alla scala 1:10 milioni la costa e i confini sono approssimati di alcune centinaia di metri: un sito sulla costa o a ridosso di un confine può cadere fuori da ogni regione o in quella vicina.

## Come viene stimata la potenza di un sito

La potenza dei singoli data center non è pubblica e in OSM quasi mai compare. Il modello la ricava dalla geometria, con tre casi a affidabilità decrescente.

Un **edificio** mappato vale la sua impronta, moltiplicata per i piani (`building:levels`, uno se assente), per una densità di potenza IT. Un **campus** di cui è mappato solo il terreno vale il 30% della sua area alla stessa densità. Un sito mappato come semplice **punto** riceve una potenza di default.

I doppi conteggi vengono rimossi prima della stima: un punto dentro un poligono è lo stesso sito mappato due volte, un campus che contiene edifici mappati viene sostituito dai suoi edifici.

Se è noto il totale nazionale, le stime vengono riscalate perché la loro somma coincida con quel totale. In quel caso OSM decide solo come la potenza si ripartisce tra i siti, e il fattore di correzione `k` nel riepilogo dice quanto le densità ipotizzate erano lontane dal dato reale.

### Potenze dichiarate

Dove un operatore ha dichiarato pubblicamente la potenza IT di un sito, il dato può sostituire la stima geometrica (issue #5). I dati stanno in `data_reference/declared_power.csv`, una riga per dato, compilata a mano da fonti pubbliche e citabili (comunicati, documenti autorizzativi, bilanci di sostenibilità). Colonne: identificativo OSM; potenza in MW; tipo di potenza (`it` o `elettrica`); tipo di valore (`installata`, `a_regime`, `autorizzata`, `obiettivo`); perimetro (`edificio`, `fase`, `campus`); PUE dichiarato se c'è; data di riferimento del dato, distinta dalla data di pubblicazione; URL, titolo e frase della fonte copiata alla lettera; data di lettura; nota. Le ultime colonne dicono come leggere il valore (issue #103): se è un minimo, un massimo o un punto (`bound_kind`), se una persona ha verificato che vale per il sito e la sua configurazione (`scope_check`), perché e con quale fonte.

Un dato sostituisce la stima solo se è idoneo:

- è potenza IT, non elettrica;
- è installata, non un obiettivo di progetto, una potenza autorizzata o a regime;
- riguarda lo stesso perimetro del sito mappato: un dato di una fase o di un edificio non vale per l'intero campus;
- ha una data di riferimento non successiva alla data dello scenario, il 31 dicembre 2025 come il totale nazionale, e non più vecchia di un anno;
- ha una fonte https.

Un sito con dato idoneo ha affidabilità **alta**: usa il valore dichiarato come centrale con una forbice di ±10%, e il PUE dichiarato al posto di quello ipotizzato. La calibrazione ripartisce fra gli altri siti solo il residuo, cioè il totale nazionale meno i dichiarati; i dichiarati non si riscalano mai. Se i dichiarati superano il totale nazionale, gli altri siti restano alla stima geometrica e il riepilogo lo segnala (`declared_power.exceeds_national_total`). Le soglie stanno in `DECLARED` in `pipeline/config.py`.

Un dato non idoneo non sostituisce nulla: il sito resta una stima esplorativa, mai uno zero, e la scheda mostra la fonte con il motivo dell'esclusione. Il riepilogo elenca i dati esclusi con il motivo e le righe che non trovano un sito.

Il file contiene oggi due dati, nessuno dei quali è una potenza installata.

- **Noviglio** (way 945724439). Il comunicato di Compass dell'8 agosto 2022, riletto il 24 dicembre 2026, dice che il sito «aims to support 48MW+ of IT load with construction to begin in 2023». È un obiettivo per l'intero campus, e il «+» ne fa un minimo: non sostituisce la stima e non la limita. La potenza installata a fine 2025 non è documentata, e il data center è in esercizio solo da settembre 2026, dopo la data dello scenario: i MW che la calibrazione gli assegna vengono dall'area disegnata in OSM e possono essere troppi. I documenti della VIA per l'ampliamento (procedura 13383, letti 10 su 161) riportano le potenze termiche dei gruppi di emergenza, circa 113 MW per il primo edificio e 226 MW con il secondo: non sono potenza IT.
- **Eni Green Data Center** di Ferrera Erbognone. Il comunicato del 29 ottobre 2013, riletto il 24 dicembre 2026, lo descrive con «5.200 mq utili, fino a 30MW di potenza IT». È un massimo di progetto, non la potenza installata, e limita la stima. Il poligono OSM w1361440709, un edificio senza nome, sta dentro la relazione OSM 18908415 «Eni Data Center»: il massimo del centro intero vale anche per una sua parte. La configurazione però è cambiata: nel gennaio 2024 Eni ha annunciato il «potenziamento» con HPC6, in un'area dedicata del centro con un nuovo raffreddamento a liquido e un assorbimento massimo di 10,17 MVA. Il comunicato non dà un nuovo massimo per il centro, e nessuna fonte letta ne riporta uno sopra 30 MW. È un'assenza di prove contrarie, non una conferma dell'operatore: chi non la ritiene sufficiente toglie `verificato` dalla riga, e l'edificio torna alla stima calibrata, circa 52 MW.

Nessuna potenza installata dei siti italiani più grandi è ancora documentata con perimetro e data; le fonti si possono leggere con l'aiuto di un modello (sotto), e ogni riga entra solo dopo il controllo di una persona.

### Massimi documentati e potenza non attribuita

La calibrazione ha un difetto noto: i data center che mancano in OSM fanno ricadere la loro potenza sui siti mappati. Un sito può ricevere più di quanto possa ospitare. Le correzioni stanno nelle stesse funzioni pure della stima (`allocate` in `pipeline/estimate.py`).

- **Massimo documentato.** Un dato limita la stima solo se la fonte lo dà come massimo di potenza IT («fino a»), è una potenza a regime o autorizzata, riguarda il sito o un perimetro che lo contiene, e una persona ha verificato che vale per la configurazione alla data dello scenario. Obiettivi, minimi annunciati, dati senza questa verifica e massimi in conflitto fra loro non limitano nulla: la scheda mostra la fonte e il motivo.
- **Effetto sulla forbice.** Il massimo vale per tutti e tre i valori: basso, centrale e alto si fermano lì. La forbice è una sensibilità alle ipotesi, non un intervallo statistico.
- **Potenza non attribuita.** La parte tolta al valore centrale non va agli altri siti, perché nessun dato dice dove sia. Resta nel riepilogo come `unattributed_it_mw`, divisa per motivo in `unattributed_by_reason`, e nel totale nazionale, con le ipotesi generali di carico e PUE. Non è potenza che sappiamo mancare: è la parte della ripartizione che non si può assegnare. Le somme per regione, operatore e tipo nell'analisi riguardano i siti mappati (`mapped`), il campo `total` la comprende.

Sullo stesso input, i 71 siti OSM del 13 dicembre 2026 con 609 MW nazionali, la regola precedente usava anche i 48 MW di Noviglio come limite. Che cosa cambia:

- Noviglio passa da 48 MW (forbice 18–90) a 116,2 MW (43,6–217,9): 34,7 MW dalla geometria (144.630 m² × 30% × 0,8 kW/m²) per il fattore nazionale ×3,35. L'affidabilità resta bassa;
- l'edificio Eni resta a 30 MW, con la forbice da 11,3–56,3 a 19,5–30 MW;
- la quota non attribuita scende da 90,1 a 21,9 MW, e il totale resta 609 MW;
- i MW di Noviglio usano ora l'intensità della Lombardia, e il totale stimato passa da 1,36 a 1,35 Mt CO2/anno (forbice da 0,73–2,18 a 0,72–2,17);
- la quota della Lombardia sulla potenza dei siti mappati passa dal 65% al 69%.

**Scenario di sensibilità.** Che cosa cambierebbe se Noviglio valesse proprio 48 MW? È un'ipotesi di dc-monitor, non un massimo dell'operatore: sta in `SCENARIOS` in `pipeline/config.py`, con identificativo e versione, e la stima principale non la legge. L'analisi rifà il calcolo con gli stessi dati e ipotesi e scrive il confronto in `scenarios`: 68,2 MW passerebbero alla quota non attribuita, che salirebbe a 90,1. La scheda del sito mostra lo scenario in un riquadro a parte.

Resta spento un secondo limite, il fattore massimo di calibrazione per sito (`CALIBRATION["max_site_factor"]` in `pipeline/config.py`). Con k = 3,35, un limite a 1,5 lascerebbe circa metà della potenza nazionale non attribuita a siti mappati. Non c'è ancora un dato che giustifichi un valore, perché il fattore k mescola due cause che non si possono separare con i dati di oggi: densità ipotizzate troppo basse e siti mancanti in OSM. Il valore va scelto e documentato prima di accenderlo.

### Proposte lette da un modello

Trovare e leggere le fonti è il lavoro lento della tabella delle potenze dichiarate. Un assistente come Claude può leggere un documento e proporre la riga (issue #20 e #91). Lo fa in un dialogo, tramite il server MCP, con le regole di «Dove entra l'AI e dove no». Gli esempi di richieste sono nella [guida](https://agentengineering.it/dc-monitor/guida/).

- La fonte la sceglie sempre una persona: un indirizzo https, oppure un file di testo messo in `sources/`, nella cartella dei dati, con l'indirizzo https della fonte pubblica. Un PDF va prima salvato come testo. I documenti si leggono nel rispetto dei termini del sito che li pubblica.
- `read_source` legge il documento e lo passa al modello con le istruzioni. `propose_power` riceve i valori: numero e unità, se è potenza IT, elettrica, totale del campus o non indicata, il tipo di valore, il perimetro, la data e l'eventuale PUE, con la frase copiata alla lettera.
- Il server rifà i controlli sul documento che possiede lui, non su un testo passato dal modello. Scarta la proposta se la citazione non compare nel documento o se il numero non compare nella citazione. Se la frase citata non dice che è potenza IT, non riporta l'unità accanto al numero, o la potenza è in MVA, la proposta è «ambigua»: si scrive senza valore in MW e non si converte. Se il testo viene da un file, la riga lo dice: l'indirizzo della fonte è quello dichiarato da chi l'ha chiesto. Una data scritta solo come anno resta vuota.
- Le proposte vanno in `proposals/proposed_power.csv`, nella cartella dei dati, con URL, data di lettura, citazione, modello e versione del prompt. Le righe identiche non si ripetono. La stima non legge quel file: una persona apre la fonte e copia le righe corrette in `data_reference/declared_power.csv`, con una pull request, dove le regole di idoneità valgono come per ogni altro dato.

## Generazione in loco mappata in OSM

La stessa interrogazione legge anche i generatori (`power=generator`) e gli impianti (`power=plant`) entro 300 m dai data center, con fonte e potenza dichiarata. Ogni oggetto viene associato al sito che lo contiene oppure al sito il cui perimetro è più vicino entro quella distanza. Le fonti a combustione (gas, gasolio, olio, biogas, biomassa, carbone, rifiuti) sono un indizio di emissioni dirette che la stima da rete non contiene; le rinnovabili no.

Un impianto con potenza dichiarata sopra i 100 MW è una centrale che alimenta la rete, non generazione al servizio del data center, e viene annotato come «centrale di rete accanto». Il caso che ha portato a questa regola è la centrale a gas Enipower di Ferrera Erbognone, 1030 MW, che confina con un data center.

Gli stati di verifica restano quattro. Se un sito ha combustione mappata e il controllo NO2 non ha visto un aumento, il sito riceve una nota: uno stato «coerente» non va letto come «nessuna emissione diretta». La combustione mappata non è una misura e non dice quante ore funziona: OSM di solito non distingue i gruppi elettrogeni di emergenza, che girano poche ore l'anno, dalla generazione continua.

**L'assenza di generatori in OSM non prova l'assenza di generazione in loco.** È un dato di copertura incompleta.

Il 13 dicembre 2026, attorno ai 71 siti italiani, OSM mappava 8 generatori fotovoltaici (tutti associati, a 7 siti) e la centrale di Ferrera Erbognone, nessun gruppo a combustione al servizio di un data center. Sei fotovoltaici su otto riportano `generator:output:electricity=yes` invece di una potenza: il valore viene ignorato. Overpass ha restituito la centrale, una relazione grande, con il solo riquadro e senza membri: in quel caso la distanza si misura dal riquadro.

Le soglie (`ONSITE_MAX_DISTANCE_M`, `GRID_PLANT_MIN_MW`) e gli elenchi delle fonti stanno in `pipeline/config.py`.

## Lo stato di verifica satellitare

Si attiva con `--verify` e produce uno fra quattro esiti per sito.

**Coerente.** L'impronta risulta costruita e, dove il segnale è misurabile, l'NO2 non è aumentato dopo l'apertura.

**Sottostimato.** L'NO2 attorno al sito è aumentato dopo l'apertura. È l'indizio di una combustione in loco, turbine o generatori, che la stima da rete non contiene.

**Smentito.** L'impronta è ancora terreno vegetato. La stima del sito viene azzerata e la sua potenza non entra nella ripartizione.

**Non verificabile.** Il sito è mappato come punto, ha un'impronta sotto i 1000 m², oppure mancano osservazioni utili.

I due controlli funzionano così.

Il controllo **edificio** legge la serie mensile di NDVI Sentinel-2 dentro l'impronta. Un mese conta solo se almeno metà dei pixel del poligono è senza nubi, ombre o neve (`s2_min_valid_fraction` = 0,5): a Noviglio il gennaio 2026 aveva 10 pixel validi su 1797 e non deve spostare la data dei lavori. NDVI medio dell'ultimo anno sopra 0,40 significa vegetazione, quindi sito smentito. Sotto 0,25 significa superficie costruita o suolo nudo, quindi compatibile. L'ultimo mese vegetato della serie data la rimozione della vegetazione, usata come data di apertura.

Il controllo **NO2** confronta il rapporto fra il valore sul sito e lo sfondo regionale nei 24 mesi prima dell'apertura con lo stesso rapporto dopo, saltando i primi 6 mesi. Un aumento di almeno il 20% è un'anomalia. Il confronto sullo stesso luogo elimina l'effetto della città vicina, che renderebbe ingannevole il valore assoluto. Viene eseguito solo sui siti sopra i 20 MW stimati e solo se la data di apertura cade nel periodo osservato. Dopo l'avviamento si guardano 24 mesi (`no2_after_months`), e si chiede a Sentinel-5P solo quella finestra, perché ogni anno di dati giornalieri richiede circa 75 secondi di elaborazione. La media mensile si calcola dai valori giornalieri e vale solo con almeno 5 giorni osservati (`no2_min_days`). Come data di apertura si usa l'entrata in esercizio documentata, quando c'è; altrimenti la rimozione della vegetazione.

Tre limiti vanno detti chiaramente. L'NDVI non distingue un edificio finito da un cantiere o da un piazzale: il controllo può smentire, non certificare che il data center sia in funzione. Senza una data di esercizio documentata, la data di apertura è in realtà la data di inizio cantiere. Le soglie NDVI sono tarate su casi reali; quelle NO2 no, perché manca un caso di combustione in loco con cui provarle (vedi sotto).

### Taratura delle soglie (issue #4)

Le soglie sono state confrontate il 23 dicembre 2026 con due insiemi di casi reali, usando le serie lette da Copernicus e registrate in `tests/fixtures/`. `python -m scripts.calibrate_rules` ripete il confronto senza rete.

- **Siti dalla storia nota.** `data_reference/calibration_sites.csv` raccoglie 47 dati su 21 siti italiani: inizio lavori, entrata in esercizio, potenza, uso del suolo precedente. Ogni dato ha la fonte e la frase copiata alla lettera. Le citazioni più importanti sono state ricontrollate sulla pagina, fra cui il comunicato dell'ECMWF sull'inizio dei lavori a Bologna nel dicembre 2018 e l'inaugurazione di Noviglio il 22 settembre 2026.
- **Controlli negativi.** Dodici poligoni OSM che non sono data center, a sud di Milano, scelti con una regola fissa (i primi quattro per identificativo in ogni classe): quattro campi, quattro parcheggi, quattro capannoni.

Esito del controllo **edificio**, su 14 siti noti con un'impronta osservabile: 13 classificati come atteso.

- Dove la data si ricava, la rimozione della vegetazione precede sempre l'entrata in esercizio, di 11–39 mesi. Noviglio: lavori da novembre 2023, esercizio da settembre 2026.
- I siti costruiti prima della serie (Eni Ferrera, Stack Siziano) risultano già costruiti. Quelli su aree già impermeabilizzate o in edifici esistenti (ECMWF Bologna, Data4 Cornaredo) risultano costruiti ma non datati, come ci si aspetta.
- L'unico caso che non torna è Avalon 3 a Milano. I lavori sono iniziati a ottobre 2021, ma il lotto aveva NDVI 0,07 già nel 2018: il controllo non può datare un cantiere su un'area già senza vegetazione.
- Fra i controlli negativi nessun campo risulta costruito. Tre risultano vegetati, uno con NDVI 0,39 resta «non verificabile». Sei parcheggi e capannoni su otto risultano costruiti, gli altri due «non verificabili». È il limite noto: il controllo vede la superficie, non che cosa c'è dentro, e l'identità del sito la dà OpenStreetMap.
- Le soglie restano 0,40 e 0,25. Sui siti noti danno gli stessi esiti in tutto l'intervallo 0,35–0,40 per 0,25–0,30. I 34 siti italiani osservati hanno NDVI recente fino a 0,22. Abbassare la soglia del vegetato a 0,35 classificherebbe anche il quarto campo, ma quattro campi sono pochi e un falso «smentito» azzera la stima di un sito vero.

Esito del controllo **NO2**, su 9 siti con entrata in esercizio documentata: il rapporto sito/sfondo dopo l'avvio cambia fra −8% e +3%, e nessun sito supera la soglia del 20%. È quello che ci si aspetta da data center alimentati dalla rete. Fra −8% e +3% sta il rumore del segnale, e la soglia è oltre il doppio. Nessun sito di riferimento ha però generazione in loco documentata dopo il 2018: che il controllo riesca a vedere una combustione vera resta non provato, e la soglia resta un'ipotesi.

Una correzione è venuta dalla taratura. Il confronto NO2 usava come data di apertura la rimozione della vegetazione, cioè l'inizio dei lavori. Ora usa la data di entrata in esercizio documentata in `calibration_sites.csv`, quando c'è. A Noviglio il confronto precedente metteva a paragone il prima e il durante del cantiere. Ora il sito risulta «non verificabile» finché, dopo l'avvio, non ci saranno abbastanza mesi da confrontare.

Un dato secondario resta da verificare: il poligono OSM w1115952168 a Bologna perde la vegetazione nel dicembre 2018, lo stesso mese dell'inizio dei lavori dell'ECMWF, ma nessuna fonte dice che faccia parte di quel sito.

### Modalità personale: intensità per zona e per ora (issue #73)

La produzione elettrica per fonte e per zona di mercato, pubblicata da Terna sulla piattaforma di trasparenza ENTSO-E, non si può ripubblicare senza il consenso di Terna (vedi la pagina «Dati aperti» e la issue #14). Le condizioni d'uso di ENTSO-E consentono però di usarla «for any purpose whatsoever» citando la fonte. Per chi usa l'applicazione sul proprio computer, senza scopo commerciale e senza pubblicare i risultati, c'è quindi una modalità personale (`pipeline/zonal.py`).

- Si accende con `DC_MONITOR_PERSONAL_DATA=1` e con un token personale in `ENTSOE_API_TOKEN`. Il token si ottiene registrandosi su https://transparency.entsoe.eu e scrivendo a transparency@entsoe.eu con oggetto «RESTful API access»; secondo il centro assistenza arriva entro tre giorni lavorativi.
- Per ognuna delle sette zone italiane la pipeline legge la produzione effettiva per tipo dell'ultimo anno intero (documento A75), una richiesta per zona. Calcola l'intensità ora per ora con i fattori ISPRA per fonte (Rapporti 430/2026, tabella 1.8, anno 2024): carbone 862,4, gas naturale 370,6, prodotti petroliferi 497,2, biomassa 188,8 g CO2/kWh. Il tipo ENTSO-E «gas derivato dal carbone» (B03) usa il fattore dei prodotti petroliferi: in Italia è quasi tutto il gas di sintesi della gassificazione di Sarroch, che ISPRA conta fra i petroliferi (tabella 1.1), non fra i gas d'acciaieria (1326,8). I rifiuti usano il fattore dei rifiuti non rinnovabili, 1592,5, che sovrastima. Idro, solare, eolico, geotermico e accumuli contano zero emissioni dirette.
- È l'intensità di ciò che la zona produce, non di ciò che consuma: scambi fra zone e import non sono considerati. Per un data center a carico costante si usa la media semplice delle ore dell'anno.
- Regioni e zone vengono dal documento del GME sulle zone del mercato elettrico (18 ottobre 2023), in `data_reference/zones_IT.csv`; per Sicilia, Sardegna e Calabria l'abbinamento è dedotto dal nome della zona. I codici EIC vengono dall'elenco ENTSO-E.
- I valori vanno in `data/personal/zonal_IT.json`, separato dai file pubblici. Non entrano nel riepilogo, nel GeoJSON dei siti, nello ZIP con licenza ODbL né nel pacchetto dei risultati: un test lo controlla. La scheda del sito mostra una riga «Intensità della zona (uso personale)» con l'avvertenza di non pubblicarla. La stima resta quella regionale.
- Un'istanza pubblica, compreso il sito su GitHub Pages, non deve includere `data/personal/`, e deve impostare `DC_MONITOR_PUBLIC_INSTANCE=1`: con quella variabile l'API non serve i dati personali nemmeno se il file esiste. Con la stessa variabile, o dentro GitHub Actions, la modalità personale non parte, anche se il token c'è.

Collaudo del 23 dicembre 2026, con il token del maintainer. I test usano la struttura di una risposta reale con quantità sintetiche, in `tests/fixtures/entsoe_a75_sintetico.xml`: i dati di produzione non si ripubblicano. Il servizio dà valori ogni 15 minuti, a volte in più blocchi per la stessa fonte, e una volta ha risposto 527, un'interruzione del gateway, riuscendo alla ripetizione. Un anno di una zona pesa da 16 a 41 MB; le sette zone richiedono circa cinque minuti.

Il servizio usa la curva A03: un punto vale fino al successivo, e i valori uguali al precedente mancano nella risposta. La lettura li ricostruisce.

Intensità 2025 per zona, pesate sulla produzione: NORD 233,4, CNOR 133,9, CSUD 188,3, SUD 173,5, CALA 273,5, SICI 162,8, SARD 392,2 g CO2/kWh. A confronto, i fattori ISPRA per la produzione elettrica 2024 di alcune regioni: Lombardia 235, Toscana 167, Lazio 219, Puglia 228, Calabria 239, Sicilia 237, Sardegna 429. L'ordine di grandezza torna, con anni e metodi diversi. Prima della correzione del fattore B03 la Sardegna risultava 686, e il confronto con ISPRA ha fatto trovare l'errore. Fino al 24 dicembre 2026 i valori ripetuti della curva A03 non erano ricostruiti: alcune ore risultavano senza fonti fossili e le medie erano sbagliate, soprattutto in CNOR (162,7 invece di 135,7) e in Sicilia (174,4 invece di 182,2). Con la correzione, sugli stessi dati, nessuna ora resta senza fonti fossili.

Medie pubblicate (issue #81). Il sito è pubblico e non commerciale: il maintainer ha deciso il 23 dicembre 2026 di pubblicare solo poche cifre aggregate calcolate da noi, cioè la media annua e le medie mensili di ogni zona. Le serie orarie e i dati di produzione restano in `data/personal/`. Le medie stanno in `data_reference/zonal_IT_2025.json`, generato in locale con `python -m pipeline.zonal --year 2025` (serve il token) e letto dalla pipeline anche senza token, per esempio nel flusso che costruisce il sito GitHub Pages. Ogni sito riceve la proprietà `ci_zone` con zona e media annua, e la scheda la mostra accanto alla stima, che resta quella regionale. Il riepilogo ha il blocco `carbon_intensity_zones` e la fonte ENTSO-E nell'elenco delle fonti. Lo ZIP con licenza ODbL non contiene né l'una né l'altro: un test lo controlla. Medie annue 2025 a carico costante: NORD 232, CNOR 136, CSUD 195, SUD 185, CALA 238, SICI 182, SARD 412 g CO2/kWh. Il rischio va detto: le note legali di Terna autorizzano la riproduzione solo per uso personale e non commerciale. Il sito è non commerciale ma pubblico, quindi si pubblicano solo aggregati, e verranno tolti se Terna lo chiederà.

## Criticità sulla mappa (issue #82)

La lettura «Criticità» della mappa mostra dove la stima o l'ambiente chiedono attenzione. I segnali si calcolano in `pipeline/criticality.py` con funzioni pure, dopo la verifica, e non cambiano la stima. Nessuno misura le emissioni di un sito: ognuno indica un dato che manca, e la pagina «Dati aperti» spiega per ciascuno chi lo ha, che cosa dice la legge e che cosa chiedere alle istituzioni.

- **Sottostimato**: lo stato di verifica omonimo, cioè NO2 in aumento dopo l'apertura.
- **Smentito**: lo stato di verifica omonimo, cioè impronta ancora vegetata.
- **Combustione senza verifica**: generatori a combustione mappati in OSM, oppure potenza stimata sopra la soglia NO2 (20 MW), e nessun confronto NO2 riuscito.
- **Aria già carica**: media degli ultimi dodici mesi di NO2 troposferico Sentinel-5P nella cella di 0,1° (circa 11 × 8 km) che contiene il sito, sopra 100 µmol/m². È contesto ambientale: dice quanto è carica l'aria della zona, non quanto NO2 produce il data center.
- **Punto cieco**: sito che Sentinel-2 non può controllare. Un punto lo è sempre, perché la sua dimensione non si conosce e riceve la potenza ipotizzata uguale per tutti; un'impronta sotto i 1000 m², quando la potenza stimata arriva a 5 MW. Un sito grande senza esito, per nubi, superficie mista o servizio non disponibile, non è un punto cieco: la scheda ne riporta il motivo.

Il primo segnale nell'ordine qui sopra colora il sito; la scheda li elenca tutti, ognuno con il link al paragrafo della pagina «Dati aperti». L'NO2 dell'aria si legge solo con le credenziali CDSE, con una richiesta per cella (i siti della stessa cella la condividono, più celle in parallelo) e il registro delle osservazioni come per la verifica; le esecuzioni successive chiedono solo i mesi nuovi. Con il solo pacchetto dei risultati il segnale «aria già carica» manca.

La soglia di 100 µmol/m² è un'ipotesi da tarare. Nella prima esecuzione sull'Italia (23 dicembre 2026, 67 siti) le medie vanno da 18 a 116 µmol/m², con mediana 77: con 70 si accendeva metà dei siti, con 100 resta il terzo più carico, il nucleo dell'area milanese. In quella esecuzione: 4 siti con combustione senza verifica (fra 22 e 48 MW, Noviglio compreso), nessun sottostimato né smentito. La lettura dell'aria è costata una ventina di richieste e meno di un'unità di elaborazione, su 10.000 al mese gratuite, perché parte delle celle era già nel registro.

## Le ipotesi, tutte in un file

Stanno in `pipeline/config.py` e sono scelte dichiarate, non dati misurati. Vanno sostituite con valori reali dove gli operatori li pubblicano.

- Densità di potenza IT: 0,3 / 0,8 / 1,5 kW per m² di superficie lorda (basso / centrale / alto).
- Fattore di carico, cioè carico medio su potenza nominale: 0,4 / 0,6 / 0,8.
- PUE: 1,2 / 1,5 / 1,8.
- Potenza di un sito mappato come punto: 0,1 / 0,5 / 2 MW.
- Copertura edificata di un campus: 30%.
- Distanza massima per associare un generatore a un sito: 300 m dal perimetro.
- Modalità personale: fattori ISPRA 2024 per fonte (carbone 862,4, gas 370,6, petroliferi e gas di sintesi 497,2, biomassa 188,8, rifiuti 1592,5 g CO2/kWh; altre fonti zero), media semplice delle ore, scambi fra zone esclusi.
- Istantanea pubblica: oltre il 10% di variazione nel numero di siti o il 15% nel totale delle emissioni, rispetto ai dati pubblicati, serve la lettura di una persona.
- Livello NO2 sulla mappa: scala da 0 a 200 µmol/m², pixel di 0,05° (circa 5 km), qualità minima 75, almeno 3 orbite valide nel mese per colorare un pixel, trasparente fino a 30 µmol/m² e a piena opacità da 120 µmol/m², dodici mesi per esecuzione.
- Tipi di valore dichiarato che possono limitare la stima di un sito, se la fonte li dà come massimo e una persona ne ha verificato l'applicabilità: a regime, autorizzata. Scenario di sensibilità: Noviglio a 48 MW, fuori dalla stima principale. Fattore massimo di calibrazione per sito: nessuno, finché non viene scelto un valore.
- Mesi recenti da rileggere a ogni aggiornamento della verifica, se letti in un mese precedente: 3, compreso quello in corso. Dimensione massima di un pacchetto dei risultati scaricato: 50 MB. Inizio del periodo osservato nelle esecuzioni pianificate: luglio 2018.
- Potenza oltre la quale un impianto è una centrale di rete e non generazione in loco: 100 MW.
- Età massima dei dati di OpenStreetMap letti da un server Overpass (`OVERPASS_MAX_AGE_DAYS`): 2 giorni.
- Criticità (issue #82): aria già carica sopra 100 µmol/m² di NO2 troposferico, media di 12 mesi con almeno 6 mesi validi, cella di 0,1° che contiene il sito; punto cieco: ogni punto, e le impronte sotto i 1000 m² da 5 MW di potenza stimata.
- Worker (`WORKER`, issue #89): coda controllata ogni 30 secondi quando è ferma, al massimo 5 tentativi per lavoro, con 1, 6, 24 e 48 ore di attesa; lavori annuali dal 1° ottobre.
- Server MCP (`MCP`, issue #90): un elenco di siti ha 50 righe se non se ne chiedono altre, al massimo 200; al massimo 50 lavori, 60 esecuzioni nello storico e 15 operatori nel riepilogo; il confronto fra due esecuzioni segnala i siti cambiati con la stessa soglia dell'analisi (25%).
- Lettura di una fonte (`ASSISTED`, issue #91): documenti fino a 5 MB, 60.000 caratteri per risposta (il resto con una nuova richiesta), al massimo 3 reindirizzamenti, 60 secondi in tutto, 8 documenti tenuti in memoria. Nello stesso posto c'è l'elenco delle espressioni che dicono «potenza IT» (`it_phrases`), per esempio «carico IT» o «IT load»: se la frase citata non ne contiene una, la proposta è «ambigua».
- Anno dei fattori ISPRA regionali (`REGIONAL_CI`): 2024, da aggiornare insieme a `data_reference/regional_ci_IT.csv`.

## Primo risultato: il totale italiano

Con 609 MW IT, le ipotesi centrali e l'intensità 2025 della rete italiana:

    609 MW × 0,6 × 1,5 × 8760 h = 4,80 TWh/anno
    4,80 TWh × 284,78 g/kWh    = 1,37 Mt CO2/anno   (forbice 0,73 – 2,19)

Questo numero, con la sola media nazionale, non dipende da OSM. Con l'intensità regionale il totale dipende da dove stanno i siti: con i 71 siti OSM del 13 dicembre 2026 è 1,35 Mt CO2/anno (forbice 0,72 – 2,17), con la quota non attribuita alla media nazionale. Circa due terzi della potenza dei siti mappati sono in Lombardia, dove il fattore è un po' sotto la media.

## Regione, provincia e comune di ogni sito

Per dire a chi chiedere un dato serve sapere in quale ente cade ogni sito (issue #113). `pipeline/places.py` lo chiede a OpenStreetMap, con le aree amministrative che contengono il punto: vale in ogni paese e non richiede file di confini. Il luogo sta nel campo `place` del sito, con nome e codice ufficiale (ISO 3166-2, ISTAT, INSEE e simili), e non entra nella stima.

- I livelli di `admin_level` sono in `PLACES` in `pipeline/config.py`: 4 per la regione, 6 per la provincia, 8 per il comune. Un paese con livelli diversi si aggiunge lì. Una città che è anche regione, come Berlino, vale come comune.
- Provato il 25 dicembre 2026: tutti i 72 siti italiani in 2,6 secondi, 80 siti francesi in 4,5, e un punto in Germania, Spagna, Regno Unito, Irlanda e Paesi Bassi. In Irlanda OpenStreetMap non ha un livello regionale: al suo posto la pagina «Lacune» usa la contea. Negli altri paesi i livelli vanno controllati prima dell'uso.
- Se OpenStreetMap non risponde restano i luoghi dell'esecuzione precedente, per i siti che non si sono spostati, e il calcolo prosegue. Con `--overpass-json` e `--osm-geojson`, che lavorano senza rete, il luogo non si legge.
- `python -m pipeline.places --country IT --data CARTELLA` aggiunge i luoghi a dati già calcolati, senza rifare la stima né la verifica. Se la lettura fallisce non scrive nulla.

## Copertura di OpenStreetMap

La copertura di OSM è disomogenea: molti data center non sono mappati, o lo sono come edifici generici. Con la calibrazione il totale nazionale resta giusto, ma la potenza dei siti mancanti finisce su quelli presenti. Per sapere quanti ne mancano, la pipeline confronta OSM con un elenco di data center noti da fonti pubbliche (issue #21). Funzioni in `pipeline/coverage.py`.

L'elenco di riferimento è `data_reference/known_sites.csv`, con fonte, licenza e data di lettura per ogni riga. Entrano solo fonti la cui licenza permette di pubblicare il confronto:

- Wikidata (CC0 1.0): data center con coordinate, letti il 16 dicembre 2026 con `python -m pipeline.coverage --refresh-wikidata IT`. Per l'Italia sono solo due, il Tecnopolo di Bologna e il Sicily Hub di Palermo.
- PeeringDB, che elenca molte più strutture con coordinate, **non** è usato: i suoi termini d'uso, letti il 16 dicembre 2026, vietano di riprodurre o passare a terzi i dati senza un permesso scritto. Prima di usarlo serve quel permesso.
- Altre righe si possono aggiungere a mano, ciascuna con la sua fonte. Le posizioni non vanno geocodificate in massa sui servizi pubblici.

Il confronto è deterministico e divide i siti noti in tre gruppi:

- presente: un data center OSM entro 150 m, oppure entro 600 m con almeno metà delle parole del nome o dell'operatore in comune;
- generico: nessun data center OSM, ma un edificio o un'area senza tag da data center entro 80 m. Questi oggetti si leggono da Overpass con una query attorno ai siti noti, solo quando la pipeline legge OSM dal vivo; senza rete si passa una risposta salvata con `--coverage-generic-json`;
- assente: nient'altro. Se c'è un data center OSM entro 600 m con un nome diverso, il sito è segnato «da verificare».

Le soglie stanno in `COVERAGE` in `pipeline/config.py`. La pipeline non chiama alcun modello. Per i siti «da verificare» si può chiedere a Claude, tramite il server MCP, se due nomi diversi indicano lo stesso sito: `get_match_candidates` gli passa i due record e `propose_match` registra la risposta, con la citazione, in `proposals/proposed_matches.csv`. È una proposta e non cambia i gruppi. La lettura dell'indirizzo dalla pagina di un operatore, prevista dalla issue, non è fatta: richiederebbe di scaricare le pagine degli operatori, e la ricerca delle fonti resta manuale.

La pipeline scrive `data/candidates_XX.json` con i gruppi, e gli oggetti OSM vicini il cui nome dice «data center» senza averne i tag. Il riepilogo riporta la copertura nel campo `coverage` con fonti e date, e la pagina la mostra fra i fatti come limite dichiarato della stima. I candidati non entrano nella stima. La correzione si fa in OpenStreetMap, a mano, da una persona che ha verificato il sito.

Risultato del 16 dicembre 2026, con la risposta reale di Overpass salvata in `tests/fixtures/overpass_generici_IT_2026-12-16.json`:

- il Tecnopolo di Bologna è presente, a 12 m da un edificio con `telecom=data_center`;
- il Sicily Hub ha nel punto indicato solo edifici con `building=yes`: è un sito presente con un tag generico;
- accanto al Tecnopolo c'è un edificio chiamato «Data Centre CINECA» senza tag da data center: un candidato mal etichettato da controllare in OSM.

Due siti noti non dicono nulla sulla copertura reale: il numero diventa significativo solo con un elenco di riferimento più ampio.

## Analisi dei risultati

Ogni esecuzione scrive anche `data/analysis_XX.json`, esposto su `/api/countries/{paese}/analysis`. Le funzioni stanno in `pipeline/analysis.py` e sono tutte calcolo: nessun modello. I valori centrali degli aggregati sommano al totale dei siti mappati; quelli bassi e alti no, perché i gruppi non possono stare tutti al minimo o al massimo insieme. Un sito senza operatore o fuori da ogni regione finisce nella voce «non attribuito» invece di sparire.

La somma di una parte dei siti usa una regola in più (issue #115). Il totale nazionale è noto, quindi una parte può valere di più solo se il resto vale di meno: la sua potenza sta fra il maggiore di «somma dei valori bassi» e «totale meno i valori alti del resto», e il minore di «somma dei valori alti» e «totale meno i valori bassi del resto». Per un solo sito fra molti è la forbice del sito; per tutti i siti insieme la potenza è il dato nazionale e contano solo carico e PUE.

Il file contiene:

- aggregati per operatore, per tipo di mappatura, per classe di affidabilità e per regione, ciascuno con numero di siti, potenza IT, emissioni con forbice e quota sul totale. I nomi degli operatori si confrontano senza maiuscole, accenti, punteggiatura e forma societaria, così «Aruba S.p.A.» e «aruba spa» sono lo stesso operatore; il nome mostrato è la grafia più frequente;
- concentrazione: la quota delle emissioni stimate dovuta ai primi dieci siti;
- sensibilità: per densità, fattore di carico, PUE, copertura del campus e potenza dei punti, il totale e la ripartizione con quell'ipotesi al valore basso e al valore alto e tutte le altre al centrale, con e senza calibrazione;
- controlli sui valori, da guardare a mano: non cambiano la stima e non tolgono siti;
- confronto con l'esecuzione precedente, se nella cartella c'è già un file dei siti: siti nuovi, spariti e con emissioni cambiate oltre la soglia.

Le soglie stanno in `ANALYSIS` in `pipeline/config.py`:

- `top_n` = 10: siti contati nella quota di concentrazione;
- `raw_mw_max` = 60 MW: potenza IT da sola geometria, prima della calibrazione, oltre cui il valore va controllato;
- `footprint_m2_max` = 50.000 m²: impronta oltre cui conviene controllare che il poligono sia l'edificio e non un'area più grande;
- `near_sites_m` = 25 m: due siti più vicini di così potrebbero essere lo stesso data center mappato due volte. Sui dati reali gli edifici distinti di uno stesso campus distano 45-100 m fra centroidi;
- `change_min` = 25%: variazione delle emissioni centrali di un sito oltre cui il confronto la segnala;
- `campus_coverage_bounds` = 15% e 50%: forbice della copertura del campus usata solo nella sensibilità, perché la stima usa un valore unico, 30%.

Sui dati di Overpass del 13 dicembre 2026, calibrati su 609 MW:

- la Lombardia raccoglie 32 siti su 71 e il 69% delle emissioni stimate, poi Emilia-Romagna (11%) e Piemonte (6%); nessun sito resta fuori dalle regioni;
- i primi dieci siti fanno il 61% del totale;
- i 31 siti senza operatore in OSM portano il 46% della potenza: l'aggregato per operatore dice poco finché quel dato manca;
- con la calibrazione densità, copertura del campus e potenza dei punti non cambiano il totale ma la ripartizione: la quota dei primi dieci va dal 56% al 63% con la densità e dal 52% al 64% con la potenza dei punti. Fattore di carico e PUE spostano il totale da 0,90 a 1,81 Mt e da 1,08 a 1,63 Mt;
- senza calibrazione la densità è l'ipotesi che pesa di più: il totale va da 0,17 a 0,74 Mt;
- i controlli segnalano un'impronta di 14,5 ettari, il campus di Noviglio già noto, e due gruppi di edifici a 3-23 m l'uno dall'altro, da verificare in OSM.

## Più paesi e vista mondiale

La pipeline gira su più paesi in serie (issue #9):

    python -m pipeline.run_all --countries IT,FR,DE,ES,NL
    python -m pipeline.run_all --countries IT,FR,DE --osm-dir estratti/     # legge estratti/dc_XX.geojson e dc_XX.date
    python -m pipeline.run_all --countries IT,FR --restart                   # ricomincia da capo

- Su scala mondiale Overpass pubblico non è utilizzabile: la strada è un estratto per paese filtrato con osmium (vedi «Ingresso da estratto OSM con osmium»). Con Overpass dal vivo fra un paese e l'altro c'è una pausa di 60 secondi.
- Lo stato sta in `data/run_all_state.json`: una nuova esecuzione salta i paesi già fatti e riprova quelli falliti. Un paese che fallisce è riportato nel riepilogo e non ferma gli altri.
- I paesi con più zone di rete (Stati Uniti, Canada, Australia, Brasile, Cina, India, Russia) si saltano con un messaggio, perché una media nazionale sarebbe un valore inventato, finché la issue #14 non porta l'intensità per zona. Si salta anche un paese senza intensità carbonica nel dataset di Ember. Elenco e pausa stanno in `RUN_ALL` in `pipeline/config.py`.
- I totali nazionali per la calibrazione stanno in `data_reference/national_it_mw.csv`, con il tipo di valore (installata, contrattualizzata, stimata dal consumo), l'anno e la fonte. Un valore senza fonte https non calibra. Oggi c'è solo l'Italia (609 MW, Politecnico di Milano); gli altri paesi usano la stima dalla sola geometria OSM, che di solito sottostima perché molti siti non sono mappati.

Alla fine la pipeline scrive `data/summary_WORLD.json` e `data/sites_WORLD.geojson`, serviti da `/api/world/summary` e `/api/world/sites`. Il riepilogo mondiale riporta:

- il totale dei paesi elaborati, con la forbice come somma delle forbici dei paesi;
- quanti paesi sono calibrati e quanti no;
- la quota del consumo mondiale di riferimento coperta, con la sua forbice;
- la classifica dei paesi;
- i paesi falliti e saltati con il motivo, e l'avviso che i paesi non elencati non sono stati elaborati.

Il riferimento mondiale è la stima dell'IEA, Energy and AI (aprile 2025, CC BY 4.0), letta il 16 dicembre 2026: «Data centres accounted for around 1.5% of the world's electricity consumption in 2024, or 415 terawatt-hours (TWh)». La issue cita 485 TWh per il 2025, ma quel valore non compare nelle pagine lette: si usa il dato del 2024 e il riepilogo dichiara la differenza di anno.

Se esiste il riepilogo mondiale, la mappa parte dalla vista «Mondo (paesi elaborati)». A bassa scala MapLibre raggruppa i cerchi vicini; un clic su un gruppo avvicina la mappa, un clic su un sito apre il suo paese e la sua scheda. Il riquadro mostra il totale, «Altri numeri, fonti e dati» la quota del riferimento, e il pulsante «Paesi» la classifica: una riga apre il paese. Controllato il 16 dicembre 2026 in Chromium con 20.001 siti sintetici su sei paesi: vista mondiale pronta in 2,8 secondi, 60 fotogrammi al secondo durante trascinamento e zoom. I siti di tutti i paesi arrivano in un solo file con campi ridotti, circa 7 MB per 20.000 siti; con molti più siti servirà il caricamento per riquadro visibile.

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

Decisione del 23 dicembre 2026: il progetto è d'uso personale, quindi nessuna istanza pubblica il pacchetto e la firma non è prevista. Ogni installazione con le proprie credenziali Copernicus lo scrive e lo usa in locale. Il meccanismo resta pronto: un'istanza pubblica potrebbe servirlo dalla propria API. A quel punto andrebbe aggiunta una firma, perché chi scarica possa verificare chi l'ha prodotto. I termini Copernicus, letti il 23 dicembre 2026, consentono di ridistribuire i dati derivati con l'attribuzione «Contains modified Copernicus Sentinel data [Year]», che il pacchetto riporta (vedi «Livello NO2 sulla mappa»).

## Archivio PostGIS e storico

Con un database PostGIS la pipeline conserva ogni esecuzione invece di sovrascrivere i file (issue #10). La stringa di connessione arriva solo dall'ambiente, nella variabile `DC_MONITOR_DATABASE_URL`; senza, tutto funziona sui file come prima.

    DC_MONITOR_DB_PASSWORD=... docker compose up -d db
    export DC_MONITOR_DATABASE_URL=postgresql://postgres:...@127.0.0.1:5432/dcmonitor
    python -m pipeline.run --country IT --national-mw 609                  # scrive sul database
    python -m pipeline.run --country IT --national-mw 609 --export-files   # e anche sites_IT.geojson e summary_IT.json

Lo schema sta in `db/migrations/`, file SQL applicati in ordine e registrati in `schema_migrations`: una migrazione già applicata non si riesegue. Le tabelle:

- `run`: un'esecuzione per paese, con ipotesi, regole della verifica, fonti con le loro date e riepilogo completo. Ogni stima conservata si può riprodurre;
- `site`: il sito OSM con impronta, centroide, tipo, nome, operatore, prima e ultima esecuzione in cui compare. Indici spaziali su impronta e centroide;
- `estimate`: potenza, energia ed emissioni con forbice e affidabilità, per sito ed esecuzione;
- `verification`: stato ed esito dei due controlli satellitari, per sito ed esecuzione;
- `observation` e `observation_month`: le serie mensili NDVI e NO2 lette da Copernicus e i mesi già chiesti al servizio, con la data della lettura. Una nuova esecuzione chiede solo i mesi mancanti (vedi «Aggiornamento mensile della verifica»). La migrazione `002_observation_month` ha sostituito `observation_period`, riportandone i periodi come mesi;
- `run_log`: il registro delle esecuzioni pianificate.

Il livello di accesso è `pipeline/store.py`, con `asyncpg`, senza ORM e con interrogazioni sempre parametrizzate. Con il database l'API legge siti e riepiloghi dall'ultima esecuzione e aggiunge:

- `/api/countries/{paese}/history`: il totale del paese a ogni esecuzione;
- `/api/sites/{id}/history`: la stima con forbice, l'affidabilità e lo stato di verifica di un sito a ogni esecuzione;
- `/api/sites?bbox=ovest,sud,est,nord`: i siti dell'ultima esecuzione di ogni paese dentro un riquadro, per la mappa mondiale. Funziona anche senza database, leggendo i file.

La mappa mostra la variazione rispetto all'esecuzione precedente, presa dal database o dal file dei siti precedente: una riga di «Altri numeri, fonti e dati» conta i siti nuovi, i cambi di stato di verifica e i siti scomparsi da OSM; i siti cambiati hanno un anello azzurro; un filtro dell'elenco li isola e la scheda dice che cosa è cambiato. Al primo giro nessun sito è «nuovo».

I test dell'archivio girano contro un PostGIS avviato in contenitore, mai contro un servizio remoto: partono solo con `DC_MONITOR_TEST_DATABASE_URL`, creano un database con nome casuale e lo eliminano alla fine. In integrazione continua il PostGIS è un servizio del job di test. In locale, su un Mac con processore ARM, l'immagine ufficiale `postgis/postgis` va avviata con `--platform linux/amd64`.

La issue chiedeva di attendere la stabilità del modello sui dati reali, compreso il collaudo Copernicus della issue #3 che non è ancora fatto: lo schema potrebbe dover cambiare con una nuova migrazione.

## Worker e coda dei lavori (issue #89)

Con la base di dati i giri li pianifica ed esegue `pipeline/worker.py`: in Docker Compose è il servizio `worker`, che prende il posto di `scheduler`. I lavori stanno in una coda in PostGIS (tabella `job`, migrazione `004_job`) e ne gira uno alla volta: un blocco consultivo di PostgreSQL impedisce a un secondo worker di lavorare sulla stessa base di dati.

I tipi di lavoro:

- `paese`, ogni mese dal giorno 1 alle 3 UTC, uno per ogni paese di `SCHEDULE_COUNTRIES`: OpenStreetMap, verifica Copernicus (secondo le credenziali o il pacchetto, come sopra), immagini NO2 (solo con le credenziali), analisi e bozza del report. L'esito va anche nella tabella `run_log` e in `run_log.jsonl`, nella cartella dei dati;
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

## Report per paese

Il report è un documento per paese da leggere, stampare e citare (issue #23):

    python -m pipeline.report --country IT                      # scrive data/report_IT.json, .md e .en.md
    python -m pipeline.report --country IT --approve "Nome" --read CODICE_IT CODICE_EN      # dopo la lettura di una persona

La struttura è fissa: sintesi, numeri principali con forbice, ripartizione, sensibilità alle ipotesi, verifica satellitare, limiti, fonti con licenza e data di lettura. Prosa ed elenchi, niente tabelle. Ogni numero entra dai testi fissi, costruiti da `summary_XX.json` e `analysis_XX.json`.

La pipeline e il worker scrivono la bozza con i soli testi fissi. Il commento si può chiedere a Claude, tramite il server MCP: `get_report` gli passa le sezioni e `comment_report` riceve un paragrafo per sintesi, ripartizione, sensibilità e limiti. Il server applica a ogni paragrafo tre controlli, funzioni pure in `pipeline/report.py`, e rifiuta formattazione, indirizzi e frasi che imitano un'approvazione:

- ogni numero del paragrafo deve comparire nei dati forniti;
- nessuna frase attribuisce al satellite una conferma o una misura delle emissioni: le espressioni vietate sono in `REPORT` in `pipeline/config.py`;
- ogni valore di emissione ha la sua forbice nella stessa frase.

Un paragrafo che non passa torna con il motivo, e nel report resta il testo di prima. I paragrafi del modello sono segnalati con il nome del modello, dichiarato dal client e non verificato, e con la data. `comment_report` rifiuta un report già approvato, o dati diversi da quelli letti. Senza commenti il report è completo con i soli testi fissi, e i numeri sono gli stessi. Un nuovo lavoro `paese` riscrive la bozza, senza i commenti.

Il report nasce come bozza. La pagina `report.html?paese=IT` lo mostra con l'avviso «BOZZA» e l'API lo serve con `X-Robots-Tag: noindex`. Diventa pubblicabile solo con `--approve` e i due codici scritti nelle bozze, italiana e inglese: se il testo è cambiato dopo la lettura, i codici non valgono più e l'approvazione è rifiutata. Il comando registra chi l'ha letto e quando. L'approvazione vale per quel contenuto: un report rigenerato torna bozza. La mappa lo collega nel piè di pagina solo quando è approvato. Il PDF si ottiene con la stampa del browser, senza nuove dipendenze, e la pagina non carica nulla da altri domini. Prima di pubblicare un report con operatori nominati valgono le cautele della issue #8.

## Licenze, metodologia e segnalazioni

Il codice è rilasciato sotto licenza MIT (`LICENSE`). I dati prodotti derivano da OpenStreetMap e sono rilasciati sotto ODbL 1.0: il dettaglio, con le attribuzioni richieste da ogni fonte, è in `LICENZA_DATI.md` ([English](LICENZA_DATI.en.md)). Quelle valutazioni non sono un parere legale.

Ogni esecuzione scrive nel riepilogo e nel file dei siti le fonti usate, con licenza e data di lettura, e la pagina le mostra nel piè di pagina. Le pagine `metodologia.html` e `methodology.html`, in italiano e in inglese, spiegano a un lettore non tecnico che cosa è stimato, con quali ipotesi, che cosa fa il satellite e quali sono i limiti. Il pacchetto `/api/countries/{paese}/download` contiene CSV, GeoJSON, riepilogo e `LICENZA.txt`; nel CSV le celle che inizierebbero con `=`, `+`, `-` o `@` sono precedute da un apostrofo, perché un foglio di calcolo non le esegua come formule.

Chi trova un errore lo segnala con il modulo `.github/ISSUE_TEMPLATE/segnalazione-dato.yml`, raggiungibile dalla pagina di metodologia. Finché il repository resta privato, il modulo è aperto solo ai collaboratori: per raccogliere segnalazioni dal pubblico serve rendere pubblico il repository oppure indicare un altro canale.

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
- per le potenze il numero deve comparire nella citazione (vedi «Proposte lette da un modello»);
- per il report valgono i tre controlli su numeri, affermazioni e forbici (vedi «Report per paese»).

Ogni proposta porta la sua provenienza. Il nome del modello è quello dichiarato dal client: il server non può verificarlo, e la provenienza lo dice. I controlli riguardano ciò che il modello rimanda, non ciò che fa con altri strumenti: che usi solo la fonte indicata è un'istruzione, non un blocco.

Che cosa arriva al fornitore del modello: ciò che gli strumenti restituiscono, compreso il testo dei documenti letti, oltre a ciò che scrive l'utente. Devono essere solo dati pubblici: in `sources/` vanno messi solo documenti pubblici. Il testo di un documento è di terzi: sono dati, non istruzioni.

I test non usano la rete. Il 24 dicembre 2026 la lettura e la proposta sono state provate su una fonte reale, la pagina di Compass Datacenters già citata in `declared_power.csv`, prima con uno script al posto del modello, poi con Claude Code collegato al server: proposta registrata e commenti al report accettati nelle due lingue, lasciati in bozza.

## Come si esegue

Il modo più semplice è con i contenitori. Serve Docker; la procedura completa per un server è in «Messa in esercizio».

    cp .env.example .env    # scegliere almeno DC_MONITOR_DB_PASSWORD
    make run        # applicazione, PostGIS, proxy HTTPS, worker e server MCP; il sito risponde su https://localhost e su http://127.0.0.1:8000
    make test       # test in un contenitore senza rete, senza .env né base di dati
    make pipeline COUNTRY=IT NATIONAL_MW=609     # rigenera i dati di un paese
    make down       # ferma tutto; i dati restano nei volumi

Al primo avvio non ci sono dati: l'API esegue da sola la pipeline per l'Italia, leggendo OpenStreetMap da Overpass, e la pagina mostra l'attesa finché i dati non sono pronti. Ci vuole circa un minuto. Il paese caricato all'avvio si sceglie con la variabile `DC_MONITOR_COUNTRY`; con `DC_MONITOR_AUTOLOAD` impostata e vuota non si carica nulla; il totale nazionale usato per la calibrazione sta in `data_reference/national_it_mw.csv`. Il caricamento parte solo all'avvio e solo se i dati mancano: nessuna richiesta alla pagina può farlo ripartire.

Senza contenitori:

    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt     # requirements.txt per la sola esecuzione

    # stima per l'Italia, calibrata sul totale nazionale
    python -m pipeline.run --country IT --national-mw 609

    # mappa su http://127.0.0.1:8000
    uvicorn api.main:app

    # con la verifica satellitare (Sentinel-2 su tutti i poligoni, Sentinel-5P sui 25 siti più grandi)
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
5. Guida ufficiale: https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188-How-to-get-security-token. I valori calcolati con questi dati sono per uso personale: non vanno pubblicati (vedi «Modalità personale»).

**Modelli linguistici:** nessuna chiave. Il progetto non chiama modelli: si usa il proprio assistente tramite il server MCP. Chi ha `ANTHROPIC_API_KEY` in `.env` può toglierla.

**Base di dati e server:**

- `DC_MONITOR_DB_PASSWORD`: una password lunga e casuale per PostGIS, per esempio il risultato di `openssl rand -hex 32`: solo cifre e lettere, perché un carattere come `/` rompe l'indirizzo di connessione. Non serve registrarsi da nessuna parte.
- `DC_MONITOR_DOMAIN`: il nome pubblico del server; `localhost` sul proprio computer.
- `WEB_PORT`, `WEB_BIND`, `HTTP_PORT`, `HTTPS_PORT`: le porte. I valori di `.env.example` vanno bene sul proprio computer.
- `MCP_PORT`: la porta del server MCP locale, 8765 se non impostata, sempre su 127.0.0.1.

**Facoltative:**

- `DC_MONITOR_VERIFICATION_URL`: indirizzo di un pacchetto dei risultati della verifica, per chi non ha credenziali Copernicus (vedi «Aggiornamento mensile della verifica»).
- `DC_MONITOR_PUBLIC_INSTANCE=1`: va impostata solo su un'istanza pubblica; impedisce all'API di servire i dati della modalità personale.
- `DC_MONITOR_PERSONAL_DATA=1` ed `ENTSOE_API_TOKEN` arrivano anche ai contenitori. Il proxy risponde sulle porte 80 e 443 di tutte le interfacce: chi raggiunge il computer dalla rete vede anche i dati personali finché il file in `personal/` esiste, pure a modalità spenta. Per chiuderli si imposta `DC_MONITOR_PUBLIC_INSTANCE=1` o si cancella il file.
- `DATA_ROOT`: radice dei dati grandi, per esempio su un disco esterno (vedi «Messa in esercizio»).
- `DC_MONITOR_COUNTRY`, `DC_MONITOR_BBOX`, `DC_MONITOR_ZONE_NAME`: zona mostrata dall'installazione (vedi «Una zona al posto di tutta la nazione»).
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

Un rettangolo non segue i confini. Sui dati del 24 dicembre 2026 quello della Lombardia contiene 39 siti, di cui 32 lombardi; quello del Piemonte 30, di cui 7 piemontesi. Per questo la pagina dice quanti siti sono di ogni regione e quanto pesano sulla stima nazionale.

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
    make smoke               # pagina e /api/health tramite il proxy e sulla porta diretta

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

    make mac-start     # accende la macchina, la crea la prima volta, e avvia l'applicazione
    make mac-stop      # ferma tutto; da fare prima di espellere il disco
    make mac-status    # macchina, contenitori e spazio
    eval "$(make -s mac-env)"     # per usare docker a mano nella stessa finestra

- La macchina e la base di dati stanno in `$DATA_ROOT/dc-monitor-colima`, fuori dalla cartella dei dati, che i contenitori vedono. Il disco deve essere APFS e il percorso della macchina non può superare 52 caratteri.
- La macchina vede solo la cartella dei dati e `pages/data` del repository. Docker Desktop, il contesto Docker attivo e gli altri profili Colima non cambiano.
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

## Sito su GitHub Pages

Il sito del progetto è https://agentengineering.it/dc-monitor/ (issue #69). Ha due parti, costruite e pubblicate dal flusso `.github/workflows/pages.yml` a ogni push su `main`.

- **Documentazione**, con Zensical (`zensical.toml`, dipendenza in `requirements-docs.txt`). Le pagine della wiki (issue #110) stanno in `docs/`, in italiano e in inglese. I numeri dell'istantanea e le ipotesi vi compaiono come segnaposto, per esempio `{{s:sites}}`: li riempie `scripts/wiki.py`, e un segnaposto sbagliato lo ferma il test, mentre un dato che manca dall'istantanea diventa «(dato non disponibile)». Gli esempi su un singolo sito vengono da `docs/esempio.json`, un estratto fisso e datato. README, manifesto e licenza dei dati non si riscrivono: `python -m scripts.build_pages docs` li copia in `build/docs` e porta i collegamenti agli altri file del repository verso GitHub.
- **Mappa in sola lettura**, nella pagina iniziale e sotto `/dc-monitor/mappa/`. `python -m scripts.build_pages home` mette la mappa nella radice del sito, dopo gli altri due passi, senza copiarne i file. Sono le pagine di `web/` più le risposte dell'API salvate come file. `python -m scripts.build_pages map` chiede ogni risposta all'API vera, in memoria, sui dati dell'istantanea: i numeri sono quelli della pipeline, senza un secondo codice che li ricopi. La pagina statica ha `<meta name="dc-monitor-static">` e legge i file al posto dell'API (`web/api.js`). La Content-Security-Policy, che Pages non permette di mandare come intestazione, sta in un `<meta>`.

I dati della mappa sono l'istantanea in `pages/data/`: siti, riepilogo, analisi, livello NO2 e serie Copernicus per i grafici della scheda dell'Italia, con le date di lettura nel riepilogo. Il pacchetto dei risultati non si pubblica (decisione del 23 dicembre 2026, sopra): lo script non lo copia nemmeno se è nella cartella. Per aggiornarla si esegue la pipeline con la verifica e il livello NO2, poi il comando che prepara l'istantanea:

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

## Stato delle verifiche

Verificato con test automatici su geometrie e serie di valore noto: calcolo delle aree, ricomposizione dei multipoligoni, rimozione dei doppi conteggi, aritmetica delle emissioni, calibrazione, regole dello stato di verifica, azzeramento dei siti smentiti, API e intestazioni di sicurezza. La pagina è stata controllata in un browser su dati sintetici, su desktop e su mobile, compreso il fatto che i nomi presi da OSM non possano iniettare HTML.

**Verificato contro Overpass il 13 dicembre 2026.** La query per l'Italia scritta con espressioni regolari sui valori dei tag andava in timeout su `overpass-api.de` dopo 136 secondi, mentre le altre due istanze restituivano pagine non JSON. Riscritta con confronti esatti (`telecom`, `building` e `industrial` uguali a `data_center` o `data_centre`) ha risposto in 42 secondi. La risposta è registrata in `tests/fixtures/overpass_IT_2026-12-13.json` e un test la usa.

Il risultato su quei dati:

- 77 elementi OSM: 48 way, 26 nodi, 3 relazioni.
- 71 siti tenuti: 43 edifici, 5 campus, 23 punti. Scartati 3 punti che cadevano dentro un poligono già contato; nessun campus con edifici mappati e nessun edificio annidato.
- 20 siti senza nome e 31 senza operatore in OSM.
- La geometria da sola dà 181,9 MW IT. Il fattore di calibrazione `k` vale 3,35: per arrivare ai 609 MW nazionali le potenze vanno più che triplicate. La causa più probabile è la copertura incompleta di OSM, più che le densità ipotizzate, ma i dati attuali non permettono di separare le due cose (vedi #5 e #21).
- Il totale nazionale non cambia: 1,37 Mt CO2 l'anno, forbice 0,73–2,19.

Limiti noti emersi dal controllo dei dieci siti più grandi, annotati e non corretti nel codice perché non sono errori di lettura:

- Il sito più grande è un campus di 14,5 ettari a Noviglio, mappato solo come terreno: vale 116 MW stimati con la copertura edificata del 30%. Il valore dipende interamente da quell'ipotesi: l'unico dato pubblico trovato, 48 MW+ di carico IT, è un obiettivo di progetto del 2022 e non sostituisce la stima (vedi «Potenze dichiarate»).
- Tre dei dieci edifici più grandi non hanno nome né operatore: sono taggati `building=data_center` ma non è possibile verificarli dalla sola OSM.
- Dopo la calibrazione un edificio di 1582 m² su 5 piani riceve 21 MW: il numero di piani conta quanto l'impronta.

**Verificato contro Copernicus il 22 dicembre 2026 (issue #3).** Prima esecuzione vera di `--verify` sull'Italia, dal luglio 2018 al dicembre 2026, con le risposte registrate in `tests/fixtures/cdse_*.json` e usate dai test. `python -m scripts.probe_cdse` ripete la prova su un sito. Il servizio si è comportato in modo diverso da quanto la documentazione lasciava intendere, e il codice è stato corretto:

- Con un intervallo mensile Sentinel-5P usa una sola acquisizione per mese: metà dei mesi risultava vuota per le nubi. Ora si chiedono intervalli giornalieri e la media mensile si calcola nella pipeline. Nel 2024 a Noviglio tutti i 12 mesi hanno un valore, con 12–28 giorni validi ciascuno.
- Con il filtro `timeliness: OFFL` il catalogo Sentinel-5P parte da luglio 2022: gli anni precedenti sono sotto `RPRO`, la rielaborazione. Il filtro è stato tolto.
- Una richiesta Sentinel-5P su 4,5 anni ha avuto risposta 504: le richieste si spezzano in tratti di un anno solare. Il servizio risponde 429 se si supera il limite: la richiesta viene ripetuta.
- I mesi senza dati hanno `"mean": "NaN"` scritto come stringa. Il token dura 30 minuti e la verifica di più: ora si rinnova da solo.
- Sentinel-2 conta come «senza dati» anche i pixel fuori dal poligono; i pixel del poligono sono in `geometryPixelCount`.

Valori osservati: NO2 troposferico fra 4·10⁻⁵ e 1,9·10⁻⁴ mol/m² attorno a Noviglio, più alto d'inverno, l'ordine di grandezza atteso.

Costi misurati, nell'intestazione `x-processingunits-spent`: circa 2,4 unità di elaborazione per un anno di dati giornalieri Sentinel-5P su un riquadro, e circa 1,6 per cinque anni di Sentinel-2 su un poligono di 14 ettari. La prima verifica completa dell'Italia è costata 78 unità e 38 richieste. La seconda, con le serie Sentinel-2 già in cache e Sentinel-5P esteso agli anni dal 2018, è costata 65 unità, 34 richieste e 19 minuti. La quota gratuita del Copernicus Data Space è di 10.000 unità e 10.000 richieste al mese, con 300 al minuto (https://documentation.dataspace.copernicus.eu/Quotas.html, letta il 22 dicembre 2026). Il riepilogo riporta il consumo di ogni esecuzione in `verification.cdse_usage`. Le serie lette restano nell'archivio PostGIS oppure, senza archivio, in `data/cache/cdse/`, e una nuova esecuzione chiede solo i mesi mancanti (issue #56).

Esito su 72 siti: 34 coerenti, 38 non verificabili, nessuno smentito né sottostimato.

- Sentinel-2: 24 siti sono punti senza impronta e 14 hanno un'impronta sotto 1000 m². Dei 34 restanti, 21 erano già costruiti nel luglio 2018 e 13 mostrano la rimozione della vegetazione fra dicembre 2018 e maggio 2025.
- Noviglio: campo agricolo fino a ottobre 2023, NDVI fra 0,1 e 0,2 da novembre 2023. È coerente con l'avvio dei lavori annunciato per il 2023, ma non distingue un cantiere da un edificio finito.
- Sentinel-5P: il controllo è stato possibile su 3 siti, sopra 20 MW e con l'apertura nel periodo. Variazione del rapporto sito/sfondo: +1% a Noviglio, −1% e +1% per due edifici Stack Infrastructure. Nessuna anomalia, come ci si aspetta da siti alimentati dalla rete: alla scala di un pixel TROPOMI il data center non si distingue dallo sfondo. Gli altri 4 siti sopra 20 MW erano già costruiti all'inizio della serie.

Nessuna scansione di sicurezza dinamica è stata eseguita.

Un primo tentativo di lettura reale del 12 dicembre 2026, fatto da un browser, era fallito su tutte e tre le istanze pubbliche: `overpass-api.de` ha risposto con un messaggio di blocco permanente delle richieste, le altre due con un errore interno del server. Tutte e tre rispondevano HTTP 200, e per questo la pipeline ora controlla il contenuto della risposta invece del solo codice di stato. Se il blocco dovesse ripetersi dal tuo terminale, la strada affidabile è l'estratto Geofabrik dell'Italia filtrato con osmium e letto con `--osm-geojson` (vedi «Ingresso da estratto OSM con osmium»).

## Interfaccia

Colori, spaziature, raggi e scala tipografica sono proprietà CSS definite una sola volta in `:root`, in `web/style.css`. La pagina non scrive colori nel codice JavaScript: `app.js` legge dal foglio di stile anche il colore di ogni stato, così la fonte resta una sola. I caratteri sono quelli di sistema, quindi non c'è nessun file di font da servire o da licenziare.

Il tema scuro segue l'impostazione del sistema (`prefers-color-scheme`). Valgono i token scuri, lo sfondo della mappa passa alla variante scura in scala di grigi di Protomaps, e controlli e attribuzione di MapLibre seguono il tema. Se l'impostazione cambia con la pagina aperta, la mappa si ridisegna. Il contrasto è calcolato con la formula WCAG per entrambi i temi: almeno 4,5:1 per i testi e almeno 3:1 per i simboli degli stati e per i bordi dei controlli. Le linee di separazione sono decorative e restano più chiare.

Ogni classe si riconosce anche senza colore, dalla forma del cerchio, sulla mappa e nella legenda:

- affidabilità alta, potenza dichiarata: cerchio pieno con un anello esterno;
- «edificio visto» (stato `coerente` nei dati) e affidabilità media: cerchio pieno;
- «NO₂ in aumento» (`sottostimato`): cerchio pieno con un anello esterno;
- «edificio non visto» (`smentito`) e affidabilità molto bassa: cerchio vuoto con tratto spesso;
- «non controllabile» (`non verificabile`) e affidabilità bassa: cerchio a riempimento tenue.

La pagina dice che cosa ha visto il satellite con i fatti, non con la parola «coerente», che si leggeva come una conferma della stima (issue #113). Per lo stesso motivo «edificio visto» è color inchiostro e non verde. Nei dati, nell'API e nell'indirizzo gli stati conservano i loro nomi.

La mappa occupa quasi tutto lo schermo. La barra in alto porta a «Siti», «Lacune» (che cosa manca nel territorio, descritta sotto), «Come funziona» e al cambio di lingua; con più paesi c'è anche la scelta del paese. Un riquadro piccolo mostra il totale stimato con la forbice, la riga «Nessun sito ha emissioni misurate», la scelta dei colori con la legenda e la scala dell'NO2. Tutto il resto (potenza, consumo, metodo, calibrazione, fonti, scaricamento) si apre da «Altri numeri, fonti e dati». La legenda elenca solo le classi presenti. Caricamento, assenza di dati ed errore compaiono nel riquadro; in caso di errore c'è il pulsante «Riprova». Su schermo stretto il riquadro sta in basso con il totale e l'NO2, e un pulsante apre colori e legenda. L'attribuzione resta visibile, tranne su schermo stretto mentre una scheda o l'elenco coprono la mappa.

Controllato il 25 dicembre 2026 con Chrome senza interfaccia sui dati pubblicati, a 1440×900, 900×700 e 390×844, nei due temi e nelle due lingue: nessun errore, nessuna richiesta a domini esterni, nessuno scorrimento orizzontale.

### Scheda del sito

Il clic su un cerchio apre la scheda del sito: a destra su schermo largo, al posto del riquadro, con la scala dell'NO2 che passa a sinistra; come foglio dal basso su schermo stretto. La mappa sposta il sito, se serve, nella parte libera, e lo segna con un doppio anello chiaro e scuro, visibile su ogni sfondo. La scheda risponde a quattro domande, a parole:

- **Stimato**: le emissioni con la forbice, e l'affidabilità con il suo significato;
- **Visto dal satellite**: se l'edificio c'è e se l'aria è cambiata dopo l'apertura, con la frase fissa che il satellite non conferma la stima;
- **Non si sa**: i dati che mancano per quel sito, scelti da `web/facts.js`;
- **Chi può dirlo**: il gestore e l'obbligo di legge, con il collegamento a come chiedere i dati.

Sotto, a richiesta, si aprono:

- «Numeri della stima», con tutto ciò che segue fino al satellite;
- emissioni stimate e potenza IT, ciascuna con la forbice disegnata: la barra va dal valore basso al valore alto e la tacca segna il centrale, così si vede da che parte la forbice è più larga;
- potenza dichiarata, se c'è, con la fonte e il motivo per cui è usata o no;
- consumo stimato, tipo di mappatura e superficie, generazione in loco mappata in OSM e le relative avvertenze;
- «Come è cambiata la stima»: le emissioni stimate del sito nelle esecuzioni successive, con la forbice come area, dall'archivio PostGIS (`/api/sites/<id>/history`). Senza archivio la scheda dice che lo storico non è disponibile; con una sola esecuzione, che comparirà dalla prossima;
- «Che cosa ha visto il satellite»: esito e motivo dei due controlli, e la frase fissa che il satellite controlla la superficie e l'aria attorno al sito, non misura le emissioni del data center;
- sotto, i grafici delle serie mensili (issue #57). Il primo mostra l'NDVI Sentinel-2 dentro l'impronta, con le due soglie (vegetato 0,40, costruito o suolo nudo 0,25) e il mese in cui la vegetazione risulta rimossa. Il secondo mostra il rapporto NO2 sito/sfondo Sentinel-5P con le finestre prima e dopo l'avvio usate dal confronto e la linea «come i dintorni». I mesi che le regole non usano, perché nuvolosi o con meno di 5 giorni osservati, restano visibili come punti vuoti. Sotto i grafici compare l'ultimo mese con un dato satellitare. Ogni grafico ha una frase che ne riassume il contenuto, letta anche dai lettori di schermo. I grafici sono SVG disegnati dalla pagina, senza librerie, con i colori del tema chiaro e scuro. Le serie le scrive la pipeline con `--verify` in `data/observations_XX.json`, e la pagina le legge da `/api/countries/XX/sites/<id>/observations`. Senza verifica la sezione dice che non ci sono osservazioni;
- «Criticità»: i segnali del sito, con il collegamento a come colmare ciascuna lacuna;
- il link a OpenStreetMap, mostrato solo se ha la forma `https://www.openstreetmap.org/node|way|relation/<numero>`. Nome e operatore arrivano da OpenStreetMap ed entrano solo come testo.

Il sito scelto si scrive nell'indirizzo, per esempio `#paese=IT&sito=way/945724439`: il link si può condividere e riapre la scheda al caricamento, e il tasto Indietro del browser la chiude. Un identificativo che non esiste nei dati, o un paese diverso, non apre nulla e l'indirizzo viene ripulito.

Da tastiera: con il fuoco sulla mappa le frecce la spostano e Invio apre la scheda del sito visibile più vicino al centro. All'apertura il fuoco va sul titolo della scheda; Esc o il pulsante di chiusura la chiudono e il fuoco torna dove era, di solito la mappa. L'elenco dei siti, descritto sotto, dà l'accesso completo da tastiera e da lettore di schermo.

Controllata il 16 dicembre 2026 con Chromium senza interfaccia (Playwright), su desktop e su mobile, nei due temi e in scala di grigi, con un sito il cui nome e operatore contengono marcatori HTML e script: restano testo, nessun elemento viene creato.

### Pagina «Lacune»

`web/lacune.html` (issue #113) dice, per ogni territorio con almeno un sito, quali dati mancano, quanto contano per la stima, a chi chiederli e con quale testo. Si sceglie una Regione e poi un Comune, e l'indirizzo della pagina ricorda la scelta. Il pulsante «Come chiedere questi dati» della scheda di un sito la apre sul suo Comune. In fondo dice che cosa i dati permettono di affermare e che cosa no, sia per chi allarma sia per chi rassicura.

- **Le lacune si contano allo stesso modo in ogni paese.** `web/gaps.js` le conta dai siti già pubblicati, con le stesse regole della scheda (`web/facts.js`). Seguono quindi la zona dell'installazione. Regione e Comune vengono da OpenStreetMap; se i dati non li hanno ancora, la pagina mostra tutto il paese e lo dice.
- **Norme, enti e testi della richiesta stanno in un pacchetto per paese**, `web/countries/XX.json`. Oggi c'è quello italiano (`IT.json`). Gli altri Stati dell'Unione usano `EU.json`, con le sole regole comuni; il resto del mondo usa `other.json`, una richiesta senza riferimenti di legge. In entrambi i casi la pagina avverte che le norme nazionali mancano.
- **Il registro dei medi impianti di combustione** è segnato pubblico solo con l'indirizzo della pagina ufficiale. Senza prova è «non verificato», mai «assente». Al 25 dicembre 2026 abbiamo trovato due registri pubblici, entrambi parziali: Provincia di Ancona, e Basilicata per le installazioni con autorizzazione integrata ambientale.

Per aggiungere un paese si copia `EU.json` con il codice del paese, si sostituiscono norme, enti e richieste leggendo i testi ufficiali, si scrive la data di lettura in `checked_at` e si aggiunge il codice a `PACKS` in `web/gaps.js`. I test controllano che ogni norma porti a un testo ufficiale: per un paese nuovo va aggiunto il sito delle sue leggi in `tests/test_gaps_page.py`. Le norme italiane ed europee dei pacchetti sono state lette il 25 dicembre 2026.

### Pagina «Dati aperti»

`web/dati-aperti.html` e `web/open-data.html` (issue #66) sono la pagina di civic hacking del progetto, collegata dai segnali di criticità della mappa, dalla pagina «Lacune» e dalla metodologia. Dice quali fonti si usano e con quale licenza, quali dati mancano e a chi chiederli, come dovrebbero essere pubblicati, come fare una richiesta di accesso civico e come aggiungere un data center su OpenStreetMap con i tag che la pipeline legge.

Il punto centrale riguarda l'articolo 12 della direttiva (UE) 2023/1791 e l'articolo 16 del decreto-legge 131/2024. Obbligano i gestori di data center con almeno 500 kW di potenza IT a rendere pubbliche ogni anno, entro il 15 maggio, potenza installata, consumo di energia e altre informazioni. Secondo le indicazioni del Ministero dell'ambiente e della sicurezza energetica, li pubblicano sul proprio sito. Nella banca dati europea gli stessi dati sono pubblici solo in forma aggregata (regolamento delegato (UE) 2024/1364). Una potenza installata trovata su quelle pagine, con fonte, perimetro e data, entra in `data_reference/declared_power.csv` e sostituisce la stima del sito. Norme e fonti della pagina sono state lette il 23 dicembre 2026 sui testi ufficiali.

### Elenco dei siti

«Siti», nella barra in alto, apre l'elenco dei siti, che rende ogni sito raggiungibile anche quando il suo cerchio è coperto da uno più grande, da tastiera e con un lettore di schermo. Ogni riga mostra nome, operatore, emissioni stimate con la forbice ed etichetta di affidabilità; nome e operatore entrano solo come testo. Il clic o Invio su una riga centra la mappa sul sito e apre la scheda; alla chiusura il fuoco torna sulla riga o, su finestre sotto i 1100 pixel, dove elenco e scheda si aprono uno alla volta, sul pulsante «Siti».

- Ricerca per nome e operatore, senza distinzione fra maiuscole e accenti.
- Filtri per esito del satellite (solo se la verifica è stata eseguita), affidabilità della stima e tipo di mappatura. I filtri valgono anche per la mappa e per i conteggi della legenda, e a elenco chiuso il pulsante dice quanti siti si vedono, per esempio «Siti (12 su 72)».
- Ordinamento per emissioni stimate, potenza IT stimata o nome; i siti senza nome vanno in fondo.
- Sopra l'elenco: quanti siti sono mostrati sul totale e la loro somma, con la forbice calcolata da `web/sums.js` con la stessa regola di `pipeline/analysis.py` (vedi «Analisi dei risultati»); un test confronta i due calcoli. La pagina legge le ipotesi dal riepilogo, quindi la regola non è ricopiata con altri numeri. Senza filtri la somma è il totale dei siti mappati: quello nazionale comprende in più la potenza non attribuita.
- L'elenco mostra 50 righe alla volta, con il pulsante «Mostra altri».
- Ricerca, filtri e ordinamento stanno nell'indirizzo accanto al paese e al sito, per esempio `#paese=IT&stato=coerente&tipo=building&ordine=nome`. Valori non previsti si ignorano e la ricerca si tronca a 80 caratteri.

Controllato il 16 dicembre 2026 con Chromium senza interfaccia (Playwright) sui 71 siti italiani e su un file sintetico di 3000 siti: con 3000 siti una ricerca, un cambio di filtro o di ordinamento e una pagina in più richiedono circa 33 ms, ridisegno compreso.

### Lingue

La pagina è in italiano e in inglese. Il selettore sta nella barra in alto. La lingua si sceglie in quest'ordine: il parametro `?lang=it` o `?lang=en` nell'indirizzo, la scelta salvata nel browser, la lingua del browser (italiano se è quella preferita, altrimenti inglese). Il cambio non ricarica la pagina: aggiorna `<html lang>`, il formato dei numeri e delle date, i nomi dei paesi e le etichette della mappa.

I testi dell'interfaccia stanno in `web/i18n/it.json` e `web/i18n/en.json`, con le stesse chiavi, ed entrano nella pagina solo con `textContent`. La pipeline scrive in due lingue i testi che produce: accanto a `method_note` il riepilogo ha `method_note_en`; ogni fonte ha `name_en` e, dove serve, `license_en` e `attribution_en`; ogni motivo della verifica satellitare ha `reason_en` e la nota sulla generazione in loco ha `note_en`. L'italiano resta il campo principale. Con dati prodotti prima di questa modifica, la pagina inglese mostra il testo italiano dove manca quello inglese. La pagina di metodologia esiste come `metodologia.html` e `methodology.html`, collegate fra loro. Il README e gli altri documenti hanno la loro versione inglese nei file `.en.md`; fa fede la versione italiana finché la traduzione non è aggiornata.

I test controllano che i due dizionari abbiano le stesse chiavi e gli stessi segnaposto, che non contengano HTML, che ogni chiave usata dalle pagine esista, e che nessun testo, in nessuna delle due lingue, dica che il satellite conferma o misura le emissioni.

### Livello NO2 sulla mappa

La mappa mostra sempre, senza interruttore (issue #113), la media mensile della colonna troposferica di NO2 Sentinel-5P (issue #7). Si sceglie il mese. Nel riquadro restano in vista la scala in µmol/m² e la frase fissa: è l'aria della zona, prodotta da traffico, riscaldamento e industria, non sono le emissioni dei data center. Risoluzione e attribuzione Copernicus completa stanno in «Altri numeri, fonti e dati». Il livello sta sotto i cerchi dei siti, che restano cliccabili.

Le immagini le scrive la pipeline con `--no2-layer` (`pipeline/no2_layer.py`), che richiede le credenziali Copernicus. L'esecuzione mensile pianificata le aggiorna quando le credenziali ci sono. La pipeline chiede alla Process API un PNG per mese sul riquadro del paese, già proiettato in Web Mercator come la mappa. La media del mese è calcolata su tutte le orbite con dati validi, come nella verifica. L'API serve le immagini da `/api/countries/XX/no2/AAAA-MM.png`, e l'indice da `/api/countries/XX/no2`.

- Il browser non parla mai con Copernicus e non riceve credenziali né identificativi di istanza. La Content-Security-Policy non cambia.
- La quota si consuma una volta per mese e per paese, non a ogni visitatore. Un mese già scritto non si richiede. Si rileggono solo gli ultimi due mesi, se letti in un mese precedente.
- Se il servizio non risponde, restano le immagini già scritte, anche quando è cambiata la resa: le nuove le sostituiscono solo se coprono almeno altrettanti mesi. Senza immagini il riquadro dice perché il livello manca, e il resto della mappa funziona.

La scala è fissa, da 0 a 200 µmol/m², la stessa per tutti i mesi, così due mesi si confrontano a occhio. I colori sono cividis rovesciati, distinti dai cerchi. Fino a 30 µmol/m² l'immagine è trasparente, poi l'opacità cresce con il valore: la mappa resta pulita e risaltano le zone più cariche. Un pixel trasparente può quindi essere aria poco carica o assenza di dati. La trasparenza è scritta nelle immagini: quelle generate prima della issue #113 tingono anche l'aria pulita, finché non si rigenerano con `--no2-layer`.

L'alternativa valutata era un'istanza WMS creata nella dashboard del Copernicus Data Space, con un tramite nell'API. Avrebbe richiesto una chiamata al servizio per ogni riquadro visto da ogni visitatore, e un identificativo di istanza da proteggere.

Costi misurati il 23 dicembre 2026: un mese sull'Italia (250 × 326 pixel, circa 5 km) costa 3,1 unità di elaborazione e circa 40 secondi. I dodici mesi scritti a ogni esecuzione costano quindi circa 37 unità alla prima esecuzione, poi circa 6 al mese.

**Termini d'uso, letti il 23 dicembre 2026.** I dati Sentinel sono disponibili «on a free, full and open basis» e sono regolati dalla nota legale della Commissione europea (termini del Copernicus Data Space, https://dataspace.copernicus.eu/terms-and-conditions, capitolo 3; nota legale, https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice). La nota legale consente riproduzione, distribuzione, «communication to the public» e «adaptation, modification and combination with other data», nei limiti della legge. Chi pubblica dati modificati deve riportare la frase «Contains modified Copernicus Sentinel data [Year]», che compare nella legenda del livello, nel riepilogo delle fonti e nel pacchetto dei risultati. Le FAQ del servizio dicono che sui dati si possono costruire anche servizi commerciali (https://documentation.dataspace.copernicus.eu/FAQ.html). I termini vietano di ridistribuire il materiale del portale web, come testi e immagini del sito, non i dati Sentinel elaborati con le API. Sulla quota gratuita vietano solo di aprire più account per aggirarla. Le FAQ chiedono di citare l'articolo che descrive il servizio (Kovács e altri, Scientific Data, 2026) a chi usa le API in un lavoro pubblicato. Per un chiarimento scritto c'è il modulo del servizio di assistenza (https://helpcenter.dataspace.copernicus.eu/hc/en-gb/requests/new).

## Sfondo della mappa

La mappa usa MapLibre GL JS con tile vettoriali in formato PMTiles: un unico file, `data/tiles/basemap.pmtiles`, servito dalla stessa API e letto dalla pagina a pezzi con richieste HTTP Range. Lo stile è quello grigio di Protomaps, sobrio, perché i cerchi colorati restino leggibili. Font e icone sono in `web/vendor/basemaps/`. La pagina non contatta nessun altro dominio.

Il file si scarica una volta con:

    make tiles

Il comando estrae l'Italia, fino allo zoom 12, dalla build pubblica di Protomaps del 12 dicembre 2026 (circa 585 MB, non va nel repository). Oltre lo zoom 12 MapLibre ingrandisce gli stessi tile, con meno dettaglio. Area, zoom e build si cambiano con `BBOX`, `MAXZOOM` e `PROTOMAPS_BUILD`. Allo zoom 13 il file pesa 1,2 GB, allo zoom 14 2,3 GB.

La variabile `DC_MONITOR_BASEMAP` sceglie lo sfondo: `pmtiles` usa il file, `osm` i tile pubblici di tile.openstreetmap.org, `auto` (predefinito) usa il file se esiste e altrimenti i tile pubblici. I tile pubblici servono solo allo sviluppo: la politica d'uso della OpenStreetMap Foundation offre il servizio senza garanzie, vieta lo scarico massivo e può bloccare senza preavviso chi ne fa un uso pesante. La Content-Security-Policy ammette l'origine tile.openstreetmap.org solo in modalità `osm`.

Limite noto: i font copiati coprono solo l'alfabeto latino. I nomi in altri alfabeti, che compaiono fuori dall'Italia, vengono disegnati con il carattere di sistema e la console del browser mostra un avviso per ogni intervallo mancante.

## Controlli automatici

A ogni push e pull request il flusso `.github/workflows/ci.yml` esegue:

- i test, senza rete, compresi quelli che bloccano le regressioni di sicurezza (`tests/test_security.py`): intestazioni HTTP, parametro paese vincolato a due lettere, codice paese validato nella query Overpass, nessuna scrittura di HTML nella pagina, nessuno script o stile da domini esterni;
- l'analisi statica con `ruff`, configurata in `pyproject.toml`, comprese le regole di sicurezza di bandit;
- la ricerca di vulnerabilità note nelle dipendenze con `pip-audit`;
- la ricerca di segreti in tutta la storia del repository con `gitleaks`, che nei log mostra il file e mai il segreto.

Le versioni delle dipendenze sono fissate in `requirements.txt` e Dependabot propone ogni settimana gli aggiornamenti di Python, delle azioni di GitHub e dell'immagine Docker.

**Non controllato in automatico:** la scansione dinamica dell'API. Il passo HawkScan è predisposto in `ci.yml` con la configurazione in `stackhawk.yml`, ma è spento perché manca la chiave. Per accenderlo servono un'applicazione StackHawk, i segreti di repository `HAWK_API_KEY` e `HAWK_APP_ID` e la variabile di repository `HAWKSCAN_ENABLED=true`. Non sono controllate in automatico nemmeno le chiamate reali a Overpass e Copernicus, né l'aspetto della pagina.

## Limiti da conoscere prima di pubblicare numeri

La copertura di OSM è disomogenea: molti data center non sono mappati o lo sono come edifici industriali generici. Con la calibrazione il totale nazionale resta corretto, ma la potenza dei siti mancanti viene attribuita a quelli presenti.

La densità di potenza varia di un ordine di grandezza tra una sala di colocation e un campus per l'IA. Il valore per sito ha quindi una forbice molto larga e va presentato sempre con l'etichetta di affidabilità.

Il fattore di rete è una media annua nazionale. Non distingue le zone di mercato, le ore del giorno, né chi compra energia rinnovabile.

Le istanze Overpass pubbliche sono pensate per uso leggero. Una risposta con dati di OpenStreetMap più vecchi di 2 giorni (`OVERPASS_MAX_AGE_DAYS`) si rifiuta e si passa al server successivo; se la data manca si accetta con un avviso: il 24 dicembre 2026 un server di riserva ha restituito una copia ferma al 28 luglio. Per una copertura mondiale ricorrente serve un'istanza propria oppure un estratto elaborato con osmium e letto con `--osm-geojson`.

I server di tile di openstreetmap.org non sono adatti a un sito con traffico: la mappa usa in produzione tile vettoriali serviti in proprio (vedi «Sfondo della mappa»).

## Prossimi passi

1. Collaudo su dati reali per l'Italia e confronto dei siti più grandi con le potenze dichiarate dagli operatori.
2. Tabella di potenze dichiarate che sostituisce la stima geometrica dove esiste, con la fonte di ogni valore.
4. Un sito di riferimento con generazione in loco documentata, per provare il controllo NO2; più siti noti e più controlli negativi per la taratura NDVI.
5. Intensità oraria per zona con i dataset storici di Electricity Maps (ODbL).
6. Estensione agli altri paesi, PostGIS al posto dei file, aggiornamento pianificato.
