# Il calcolo nei dettagli

Fonti, formule, ipotesi e limiti della stima, con i nomi dei file in cui stanno. Per una spiegazione più discorsiva c'è [Come funziona](../come-funziona.md).

## Che cosa calcola, e che cosa no

Il numero principale è una **stima**, non una misura. Un data center inquina soprattutto attraverso l'elettricità che consuma, e quelle emissioni escono dalle centrali che alimentano la rete, non dall'edificio. Nessun satellite le vede sopra il sito. Per questo il modello ha due livelli tenuti separati.

**Livello 1, stimato.** Per ogni sito, salvo dove il gestore ha [dichiarato il consumo annuo](#dati-pubblici-citati-e-aria-al-suolo):

    emissioni (t CO2/anno) = potenza IT (MW) × fattore di carico × PUE × 8760 h × intensità della rete (g CO2/kWh) / 1000

È una stima *location-based* delle emissioni da consumo elettrico (Scope 2). Non include i generatori in loco, i contratti di acquisto di energia rinnovabile, l'acqua, le emissioni incorporate nella costruzione e nell'hardware.

**Livello 2, verificato.** Copernicus non conferma le tonnellate stimate: controlla due ingredienti del calcolo e può smentirli. Ogni sito riceve uno [stato di verifica](verifica.md#lo-stato-di-verifica-satellitare). Il satellite può azzerare una stima o segnalarla come incompleta, mai certificarne il valore.

## Da dove vengono i dati

L'anagrafica dei siti viene da OpenStreetMap tramite Overpass, con i tag `telecom=data_center`, `building=data_center` e `industrial=data_centre` in entrambe le grafie. Licenza ODbL 1.0, attribuzione «© OpenStreetMap contributors». Data di lettura: quella della base dati OSM riportata da Overpass, scritta nel riepilogo a ogni esecuzione. Gli esempi di questa pagina usano la lettura del 13 dicembre 2026, dove non è detto altro. In alternativa a Overpass la pipeline legge un estratto OSM per paese filtrato con osmium (vedi [Ingresso da estratto OSM con osmium](installazione.md#ingresso-da-estratto-osm-con-osmium)): stessa licenza e stessa attribuzione, e la data di lettura è quella dell'estratto, indicata con `--osm-date`.

L'intensità carbonica della rete è il dato annuo per paese di Ember (CC BY 4.0), letto dal dataset energia di Our World in Data su GitHub. Per l'Italia il valore 2025 è 284,78 g CO2/kWh. Data di lettura: quella del download del file, registrata a ogni esecuzione.

Per l'Italia l'intensità si corregge per regione (issue #14), con i fattori di emissione per i consumi elettrici di ISPRA. La fonte è il rapporto «Settore elettrico: emissioni di CO2 e altri impatti», edizione 2026 (Rapporti 430/2026), tabella 2.3, anno 2024. È la colonna con l'import estero ripartito nei due macro-compartimenti, che ISPRA indica come la più realistica. Licenza: «Riproduzione autorizzata citando la fonte». I valori stanno in `data_reference/regional_ci_IT.csv`, letti il 23 dicembre 2026. Il metodo usato si chiama A: un sito riceve l'intensità nazionale Ember dell'anno più recente moltiplicata per il rapporto fra il fattore ISPRA della sua regione e quello italiano. In Lombardia, per esempio, 284,78 × 186,1 / 192,6 = 275,2 g CO2/kWh. Così il livello resta quello dell'ultimo anno, e dalle regioni si prende solo la differenza relativa. Un sito che cade fuori da ogni regione resta alla media nazionale.

Il fattore regionale tiene conto della produzione della regione, degli scambi con le altre regioni e dell'import. Lo fa con il modello che ISPRA stesso chiama «concettuale semplificato», e i valori cambiano molto da un anno all'altro: il Lazio è passato da 330,9 g/kWh nel 2023 a 174,2 nel 2024. Nelle regioni ricche di idroelettrico il fattore è molto basso (Trentino-Alto Adige 29,7, Valle d'Aosta 6,4), perché la produzione locale copre gran parte dei consumi. Il valore resta annuo. Per zona di mercato si pubblicano solo le medie annue e mensili calcolate da noi: le serie orarie restano sul computer di chi ha il token (vedi [Modalità personale](#modalita-personale-intensita-per-zona-e-per-ora-issue-73)).

Il totale nazionale di potenza IT serve per la calibrazione e va fornito a mano. Per l'Italia l'Osservatorio Data Center del Politecnico di Milano indica 609 MW IT installati nel 2025, valore letto il 12 dicembre 2026.

Per la Francia non abbiamo trovato un totale nazionale di potenza, quindi la stima non è calibrata. Accanto alla stima si mostrano due consumi stimati da fonti ufficiali, che non concordano: da 4 a 6 TWh nel 2023 per il servizio statistico del ministero dell'ambiente (SDES, licenza aperta) e 8,16 TWh nel 2024 per ADEME (tutti i diritti riservati, si cita la cifra). Letti il 26 dicembre 2026, non entrano nel calcolo. [Potenza IT nazionale](../dati/potenza-nazionale.md) riporta indirizzi e perimetri.

La stima francese riguarda la Francia metropolitana con la Corsica (`MAINLAND` in `pipeline/config.py`, un riquadro scelto da noi). I siti d'oltremare restano fuori, perché stanno su altre reti e l'intensità nazionale non è la loro. Il riepilogo dice quanti sono: 4 nella prova del 26 dicembre 2026.

Le osservazioni satellitari vengono dalla Statistical API di Sentinel Hub sul Copernicus Data Space Ecosystem: NDVI da Sentinel-2 (`sentinel-2-l2a`, pixel di 10 m) e NO2 troposferico da Sentinel-5P (`sentinel-5p-l2`, pixel di circa 3,5 × 5,5 km). Servono credenziali OAuth gratuite.

Per i siti il cui edificio Sentinel-2 non può controllare si leggono anche due mappe già pronte del Copernicus Land Monitoring Service, a 10 m, dallo stesso Copernicus Data Space (issue #183): la [copertura del suolo 2020](https://land.copernicus.eu/en/products/global-dynamic-land-cover/land-cover-2020-raster-10-m-global-annual) e l'[altezza degli edifici 2021](https://land.copernicus.eu/en/products/urban-atlas/building-height-2021) di Urban Atlas. Accesso completo, aperto e gratuito, con attribuzione. Pagine lette il 27 dicembre 2026; la data di lettura dei valori sta nel riepilogo.

I confini delle regioni, usati per l'intensità regionale e per gli aggregati dell'analisi, vengono da Natural Earth, Admin 1 – States, Provinces alla scala 1:10 milioni, versione 5.1.2, di pubblico dominio, letti il 16 dicembre 2026. Per l'Italia le unità sono le 110 province di Natural Earth, ciascuna con il codice ISO della sua regione; il nome della regione viene da `pycountry`. Il file estratto è `pipeline/boundaries/regions_IT.geojson` e si rigenera con `python -m pipeline.boundaries.genera <file Natural Earth> IT`. Per la Francia (`regions_FR.geojson`, file letto il 26 dicembre 2026) le unità sono 101 dipartimenti in 18 regioni. Alla scala 1:10 milioni la costa e i confini sono approssimati di alcune centinaia di metri: un sito sulla costa o a ridosso di un confine può cadere fuori da ogni regione o in quella vicina.

## Come viene stimata la potenza di un sito

La potenza dei singoli data center non è pubblica e in OSM quasi mai compare. Il modello la ricava dalla geometria, con tre casi a affidabilità decrescente.

Un **edificio** mappato vale la sua impronta, moltiplicata per i piani (`building:levels`, uno se assente), per una densità di potenza IT. Un **campus** di cui è mappato solo il terreno vale il 30% della sua area alla stessa densità. Un sito mappato come semplice **punto** riceve una potenza di default.

**Contorno più grande del data center** (issue #199). Se il contorno copre un intero complesso, la potenza ricavata dalla superficie è troppo alta. `data_reference/site_areas.csv` elenca la superficie del data center secondo una fonte, con la frase copiata alla lettera. La regola è in `pipeline/areas.py`: il valore prende il posto del contorno in tutti i calcoli se una persona ha approvato la riga (`checked_at`) e se è più piccolo. Due righe con valori diversi per lo stesso sito si annullano. Per un campus la superficie è quella del terreno, e vale ancora la quota edificata del 30%. `footprint_m2` resta la superficie del contorno. Oggi vale solo per TIM Acilia (`r7129758`): 7.900 m² secondo ChannelCity (7 aprile 2022, letta il 27 dicembre 2026), contro circa 30.200 m² sulla mappa. La fonte non dice se siano a terra o somma dei piani.

I doppi conteggi vengono rimossi prima della stima: un punto dentro un poligono è lo stesso sito mappato due volte, un campus che contiene edifici mappati viene sostituito dai suoi edifici.

Se è noto il totale nazionale, le stime vengono riscalate perché la loro somma coincida con quel totale. In quel caso OSM decide solo come la potenza si ripartisce tra i siti, e il fattore di correzione `k` nel riepilogo dice quanto le densità ipotizzate erano lontane dal dato reale.

### Potenze dichiarate

Dove un operatore ha dichiarato pubblicamente la potenza IT di un sito, il dato può sostituire la stima geometrica (issue #5). I dati stanno in `data_reference/declared_power.csv`, una riga per dato, compilata a mano da fonti pubbliche e citabili (comunicati, documenti autorizzativi, bilanci di sostenibilità). Colonne: identificativo OSM; potenza in MW; tipo di potenza (`it`, `elettrica`, o `non_indicata` se la fonte non lo dice); tipo di valore (`installata`, `a_regime`, `autorizzata`, `obiettivo`, o `non_indicato`); perimetro (`edificio`, `fase`, `campus`); PUE dichiarato se c'è; data di riferimento del dato, distinta dalla data di pubblicazione; URL, titolo e frase della fonte copiata alla lettera; data di lettura; nota. Le ultime colonne dicono come leggere il valore (issue #103): se è un minimo, un massimo o un punto (`bound_kind`), se una persona ha verificato che vale per il sito e la sua configurazione (`scope_check`), perché e con quale fonte.

Un dato sostituisce la stima solo se è idoneo:

- è potenza IT, non elettrica;
- è installata, non un obiettivo di progetto, una potenza autorizzata o a regime;
- riguarda lo stesso perimetro del sito mappato: un dato di una fase o di un edificio non vale per l'intero campus;
- ha una data di riferimento non successiva alla data dello scenario, il 31 dicembre 2025 come il totale nazionale, e non più vecchia di un anno;
- ha una fonte https.

Un sito con dato idoneo ha affidabilità **alta**: usa il valore dichiarato come centrale con una forbice di ±10%, e il PUE dichiarato al posto di quello ipotizzato. La calibrazione ripartisce fra gli altri siti solo il residuo, cioè il totale nazionale meno i dichiarati; i dichiarati non si riscalano mai. Se i dichiarati superano il totale nazionale, gli altri siti restano alla stima geometrica e il riepilogo lo segnala (`declared_power.exceeds_national_total`). Le soglie stanno in `DECLARED` in `pipeline/config.py`.

Un dato non idoneo non sostituisce nulla: il sito resta una stima esplorativa, mai uno zero, e la scheda mostra la fonte con il motivo dell'esclusione. Il riepilogo elenca i dati esclusi con il motivo e le righe che non trovano un sito.

Il file contiene oggi quattordici dati. Quattro sono potenze IT installate con perimetro e data, e sostituiscono la stima:

- **CINECA** di Casalecchio di Reno (node 10648561696): 1.850 kW IT installati nel 2025, con PUE 1,3502, dalla rendicontazione per la direttiva europea sull'efficienza energetica. La fonte dà l'anno, non il giorno: vale il 31 dicembre 2025. Nel 2024 la fonte escludeva la sala F; per il 2025 non dice se è compresa. Su OpenStreetMap il punto si chiama «Leonardo»: il maintainer ha deciso il 25 dicembre 2026 che indica questo centro. La potenza conta per la calibrazione degli altri siti; energia ed emissioni vengono dal [consumo dichiarato](#dati-pubblici-citati-e-aria-al-suolo) nella stessa fonte.
- **Aruba**: 2.000 kW nel centro IT1 e 1.200 nell'IT2 di Arezzo (way 182828550 e 45840658), 3.000 nel Data Center A di Roma (way 1269297686). Vengono dagli indicatori 2025 pubblicati per l'articolo 16 del D.L. 131/2024, letti il 26 dicembre 2026. Aruba chiama il dato «potenza installata» e lo calcola «come la massima potenza IT erogabile dai moduli». Il documento non dà né consumo né PUE: energia ed emissioni restano calcolate con le ipotesi generali di carico e PUE. La forbice di ±10% copre arrotondamenti e differenze di definizione: il suo valore alto può superare di poco quel massimo. I tre centri di Ponte San Pietro (12.000, 8.000 e 3.000 kW) non hanno un sito tra quelli letti da OpenStreetMap.
- **Quale edificio di Roma.** I documenti della verifica di assoggettabilità a VIA (procedura 13164, [parere n. 922 del 2026](https://va.mite.gov.it/File/Documento/1410650)) dicono che il Data Center A è l'edificio «maggiormente distante da Via di Salone»: su OpenStreetMap è quello a nord-est, a circa 360 m dalla via contro i 300 dell'altro. Lo conferma la [planimetria di cantiere di Aruba](https://va.mite.gov.it/File/Documento/1278522) del 5 maggio 2025, letta il 26 dicembre 2026: scrive «Data Center A realizzato in fase 1» sull'edificio a nord-est e mette nell'area di cantiere quello accanto, a sud-ovest, nella tavola «Planimetria fase 2A - Datacenter B». L'altro (way 1269297685) è quindi il Data Center B: nel parere è «in fase di costruzione», e Aruba non lo elenca per il 2025. La sua stima, calcolata dalla superficie, può essere quindi troppo alta.

Nove non toccano la stima e si mostrano soltanto: Noviglio (sotto), STACK MIL01A (19 MW, annunciati nel 2015) e MIL02 (10 MW), Aruba Roma (30 MW a regime per il campus intero, su due edifici), Avalon 3 (3,2 MW), Quadrivium QGEN01 (12 MW, annunciati), Data Felix DF01 (1 MW) e TIM Acilia (10 MW elettrici totali, da verificare). Quello di Eni la limita. I due più importanti:

- **Noviglio** (way 945724439). Il comunicato di Compass dell'8 agosto 2022, riletto il 24 dicembre 2026, dice che il sito «aims to support 48MW+ of IT load with construction to begin in 2023». È un obiettivo per l'intero campus, e il «+» ne fa un minimo: non sostituisce la stima e non la limita. La potenza installata a fine 2025 non è documentata, e il data center è in esercizio solo da settembre 2026, dopo la data dello scenario: i MW che la calibrazione gli assegna vengono dall'area disegnata in OSM e possono essere troppi. I documenti della VIA per l'ampliamento (procedura 13383, letti 10 su 161) riportano le potenze termiche dei gruppi di emergenza, circa 113 MW per il primo edificio e 226 MW con il secondo: non sono potenza IT.
- **Eni Green Data Center** di Ferrera Erbognone. Il comunicato del 29 ottobre 2013, riletto il 24 dicembre 2026, lo descrive con «5.200 mq utili, fino a 30MW di potenza IT». È un massimo di progetto, non la potenza installata, e limita la stima. Il poligono OSM w1361440709, un edificio senza nome, sta dentro la relazione OSM 18908415 «Eni Data Center»: il massimo del centro intero vale anche per una sua parte. La configurazione però è cambiata: nel gennaio 2024 Eni ha annunciato il «potenziamento» con HPC6, in un'area dedicata del centro con un nuovo raffreddamento a liquido e un assorbimento massimo di 10,17 MVA. Il comunicato non dà un nuovo massimo per il centro, e nessuna fonte letta ne riporta uno sopra 30 MW. È un'assenza di prove contrarie, non una conferma dell'operatore: chi non la ritiene sufficiente toglie `verificato` dalla riga, e l'edificio torna alla stima calibrata, circa 53 MW.

Nessuna potenza installata dei siti italiani più grandi è ancora documentata con perimetro e data; le fonti si possono leggere con l'aiuto di un modello (sotto), e ogni riga entra solo dopo il controllo di una persona.

### Quanto si discosta la stima dai dati dichiarati

Un dato dichiarato usato prende il posto della stima. Per non perdere il confronto, la pipeline rifà il calcolo un sito alla volta, senza la potenza, il PUE e il consumo dichiarati da quel sito e con tutti gli altri invariati (`without_declared` in `pipeline/analysis.py`, issue #167). Il risultato si mostra accanto al dato e non entra nella stima.

Prova del 26 dicembre 2026 sui 72 siti pubblicati, con 609 MW nazionali e carico 0,35 / 0,5 / 0,7:

- **CINECA, Casalecchio di Reno:** consumo dichiarato 15.725 MWh, stimato 11.188 (1.253 – 75.183); potenza dichiarata 1,85 MW, stimata 1,7 (0,3 – 6,8).
- **Aruba IT2, Arezzo:** potenza dichiarata 1,2 MW, stimata 2,4 (0,9 – 4,6).
- **Aruba IT1, Arezzo:** dichiarata 2,0 MW, stimata 5,3 (2,0 – 10,0).
- **Aruba, Data Center A di Roma:** dichiarata 3,0 MW, stimata 10,4 (3,9 – 19,5). Il dato è fuori dalla forbice.

Come leggerlo:

- i valori sono dichiarati dai gestori, non misurati da noi. Quelli di Aruba sono la potenza massima erogabile dai moduli;
- quattro siti non dicono quanto è precisa la stima per l'Italia, quindi non calcoliamo un errore medio;
- un dato dentro la forbice non dimostra che la stima sia giusta: la forbice è larga;
- le emissioni non si confrontano, perché non abbiamo trovato misure pubbliche per nessun sito.

### Massimi documentati e potenza non attribuita

La calibrazione ha un difetto noto: i data center che mancano in OSM fanno ricadere la loro potenza sui siti mappati. Un sito può ricevere più di quanto possa ospitare. Le correzioni stanno nelle stesse funzioni pure della stima (`allocate` in `pipeline/estimate.py`).

- **Massimo documentato.** Un dato limita la stima solo se la fonte lo dà come massimo di potenza IT («fino a»), è una potenza a regime o autorizzata, riguarda il sito o un perimetro che lo contiene, e una persona ha verificato che vale per la configurazione alla data dello scenario. Obiettivi, minimi annunciati, dati senza questa verifica e massimi in conflitto fra loro non limitano nulla: la scheda mostra la fonte e il motivo.
- **Potenza elettrica totale.** La potenza IT ne è una parte, quindi non può superarla (issue #195). Un dato elettrico può perciò limitare la stima anche quando è un valore puntuale o installato, con la stessa verifica di una persona. Non sostituisce mai la stima e non si converte in potenza IT con un PUE ipotizzato: come massimo è largo, perché comprende raffreddamento e perdite. Un dato che non dice se la potenza è installata non limita: è il caso di TIM Acilia (relazione 7129758), dove la fonte del 2022 parla di «una potenza elettrica totale di 10 Mw» su 7.900 m², mentre il contorno su OpenStreetMap ne misura circa 30.200.
- **Effetto sulla forbice.** Il massimo dice solo che la potenza non è più alta: non è il valore più probabile. Se il valore alto della stima lo supera, il massimo diventa il valore alto, e quelli basso e centrale scendono nella stessa proporzione (issue #197). È un'ipotesi nostra, non un dato dell'operatore. Per un sito limitato la superficie non conta più: un edificio vale sempre circa il 20%, il 53% e il 100% del massimo. Prima del 27 dicembre 2026 i tre valori si fermavano tutti al massimo; i confronti qui sotto sono di quel periodo. La forbice è una sensibilità alle ipotesi, non un intervallo statistico.
- **Potenza non attribuita.** La parte tolta al valore centrale non va agli altri siti, perché nessun dato dice dove sia. Resta nel riepilogo come `unattributed_it_mw`, divisa per motivo in `unattributed_by_reason`, e nel totale nazionale, con le ipotesi generali di carico e PUE. Non è potenza che sappiamo mancare: è la parte della ripartizione che non si può assegnare. Le somme per regione, operatore e tipo nell'analisi riguardano i siti mappati (`mapped`), il campo `total` la comprende.

Sullo stesso input, i 71 siti OSM del 13 dicembre 2026 con 609 MW nazionali, la regola precedente usava anche i 48 MW di Noviglio come limite. Il confronto è precedente ai dati di CINECA e Aruba, che portano il fattore a ×3,42. Che cosa cambia:

- Noviglio passa da 48 MW (forbice 18–90) a 116,2 MW (43,6–217,9): 34,7 MW dalla geometria (144.630 m² × 30% × 0,8 kW/m²) per il fattore nazionale ×3,35. L'affidabilità resta bassa;
- l'edificio Eni resta a 30 MW, con la forbice da 11,3–56,3 a 19,5–30 MW;
- la quota non attribuita scende da 90,1 a 21,9 MW, e il totale resta 609 MW;
- i MW di Noviglio usano ora l'intensità della Lombardia, e il totale stimato passa da 1,36 a 1,35 Mt CO2/anno (forbice da 0,73–2,18 a 0,72–2,17);
- la quota della Lombardia sulla potenza dei siti mappati passa dal 65% al 69%.

**Scenario di sensibilità.** Che cosa cambierebbe se Noviglio valesse proprio 48 MW? È un'ipotesi di dc-monitor, non un massimo dell'operatore: sta in `SCENARIOS` in `pipeline/config.py`, con identificativo e versione, e la stima principale non la legge. L'analisi rifà il calcolo con gli stessi dati e ipotesi e scrive il confronto in `scenarios`: 70,5 MW passerebbero alla quota non attribuita, che salirebbe a 93,4. La scheda del sito mostra lo scenario in un riquadro a parte.

**Siti non ancora in funzione** (issue #140). `data_reference/service_status.csv` elenca i siti che alla data dello scenario, il 31 dicembre 2025, non erano in funzione. La regola è in `pipeline/service.py`:

- con `aperto_dopo` conta il mese di apertura, che deve essere successivo a quello dello scenario;
- con `in_costruzione` la fonte deve essere di quella data o dopo: un cantiere visto prima può essere finito in tempo. Se riprende documenti più vecchi, la nota lo dice e chi approva ne tiene conto;
- servono fonte https, frase alla lettera e il giorno in cui una persona ha approvato la riga (`checked_at`). Senza, la riga non ha effetto e il riepilogo dice perché;
- con `partial=si`, cioè una parte già attiva, il sito resta nella stima. Con `non_noto` esce, e la scheda lo dice.

Il sito vale zero, ma la sua superficie resta nel calcolo del fattore k: la potenza che avrebbe ricevuto va nella quota non attribuita, con il motivo `not_in_service`, e gli altri siti non cambiano. È una scelta: darla agli altri li alzerebbe fino al 27% senza alcun dato nuovo su di loro. Lo scenario su un sito fuori dalla stima non si calcola.

Le righe sono due e hanno effetto dal primo calcolo dopo l'approvazione. In una simulazione sui dati pubblicati il 25 dicembre 2026 tolgono 118,2 MW a **Noviglio** (aperto a settembre 2026) e 10,4 MW al secondo edificio di **Aruba a Roma** (way 1269297685, in costruzione secondo il parere del ministero dell'8 giugno 2026, che riprende documenti di Aruba del maggio 2025; che sia il Data Center B lo mostra la [planimetria di cantiere](https://va.mite.gov.it/File/Documento/1278522); il [cronoprogramma](https://va.mite.gov.it/File/Documento/1278520) metteva finiture e impianti fra il 9 giugno 2025 e il 22 maggio 2026, quindi a cavallo della data dello scenario. Se i lavori siano finiti nei tempi non lo sappiamo). La quota non attribuita passa da 22,8 a 151,4 MW, un quarto del totale nazionale. Il totale passa da 1,36 a 1,37 Mt, perché quella quota usa l'intensità media nazionale.

Resta spento un secondo limite, il fattore massimo di calibrazione per sito (`CALIBRATION["max_site_factor"]` in `pipeline/config.py`). Con k = 3,42, un limite a 1,5 lascerebbe circa metà della potenza nazionale non attribuita a siti mappati. Non c'è ancora un dato che giustifichi un valore, perché il fattore k mescola due cause che non si possono separare con i dati di oggi: densità ipotizzate troppo basse e siti mancanti in OSM. Il valore va scelto e documentato prima di accenderlo.

### Proposte lette da un modello

Trovare e leggere le fonti è il lavoro lento della tabella delle potenze dichiarate. Un assistente come Claude può leggere un documento e proporre la riga (issue #20 e #91). Lo fa in un dialogo, tramite il server MCP, con le regole di [Dove entra l'AI e dove no](servizi.md#dove-entra-lai-e-dove-no). Gli esempi di richieste sono nella [guida](https://agentengineering.it/dc-monitor/guida/).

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

## Modalità personale: intensità per zona e per ora (issue #73)

La produzione elettrica per fonte e per zona di mercato, pubblicata da Terna sulla piattaforma di trasparenza ENTSO-E, non si può ripubblicare senza il consenso di Terna (vedi la pagina [ENTSO-E](../dati/entsoe.md) e la issue #14). Le condizioni d'uso di ENTSO-E consentono però di usarla «for any purpose whatsoever» citando la fonte. Per chi usa l'applicazione sul proprio computer, senza scopo commerciale e senza pubblicare i risultati, c'è quindi una modalità personale (`pipeline/zonal.py`).

- Si accende con `DC_MONITOR_PERSONAL_DATA=1` e con un token personale in `ENTSOE_API_TOKEN`. Il token si ottiene registrandosi su https://transparency.entsoe.eu e scrivendo a transparency@entsoe.eu con oggetto «RESTful API access»; secondo il centro assistenza arriva entro tre giorni lavorativi.
- Per ognuna delle sette zone italiane la pipeline legge la produzione effettiva per tipo dell'ultimo anno intero (documento A75), una richiesta per zona. Calcola l'intensità ora per ora con i fattori ISPRA per fonte (Rapporti 430/2026, tabella 1.8, anno 2024): carbone 862,4, gas naturale 370,6, prodotti petroliferi 497,2, biomassa 188,8 g CO2/kWh. Il tipo ENTSO-E «gas derivato dal carbone» (B03) usa il fattore dei prodotti petroliferi: in Italia è quasi tutto il gas di sintesi della gassificazione di Sarroch, che ISPRA conta fra i petroliferi (tabella 1.1), non fra i gas d'acciaieria (1326,8). I rifiuti usano il fattore dei rifiuti non rinnovabili, 1592,5, che sovrastima. Idro, solare, eolico, geotermico e accumuli contano zero emissioni dirette.
- È l'intensità di ciò che la zona produce, non di ciò che consuma: scambi fra zone e import non sono considerati. Per un data center a carico costante si usa la media semplice delle ore dell'anno.
- Regioni e zone vengono dal documento del GME sulle zone del mercato elettrico (18 ottobre 2023), in `data_reference/zones_IT.csv`; per Sicilia, Sardegna e Calabria l'abbinamento è dedotto dal nome della zona. I codici EIC vengono dall'elenco ENTSO-E.
- I valori vanno in `data/personal/zonal_IT.json`, separato dai file pubblici. Non entrano nel riepilogo, nel GeoJSON dei siti, nello ZIP con licenza ODbL né nel pacchetto dei risultati: un test lo controlla. Se il sito non ha già la media pubblicata della sua zona, la scheda mostra una riga «Intensità della zona (uso personale)» con l'avvertenza di non pubblicarla. La stima resta quella regionale.
- Un'istanza pubblica, compreso il sito su GitHub Pages, non deve includere `data/personal/`, e deve impostare `DC_MONITOR_PUBLIC_INSTANCE=1`: con quella variabile l'API non serve i dati personali nemmeno se il file esiste. Con la stessa variabile, o dentro GitHub Actions, la modalità personale non parte, anche se il token c'è.

Collaudo del 23 dicembre 2026, con il token del maintainer. I test usano la struttura di una risposta reale con quantità sintetiche, in `tests/fixtures/entsoe_a75_sintetico.xml`: i dati di produzione non si ripubblicano. Il servizio dà valori ogni 15 minuti, a volte in più blocchi per la stessa fonte, e una volta ha risposto 527, un'interruzione del gateway, riuscendo alla ripetizione. Un anno di una zona pesa da 16 a 41 MB; le sette zone richiedono circa cinque minuti.

Il servizio usa la curva A03: un punto vale fino al successivo, e i valori uguali al precedente mancano nella risposta. La lettura li ricostruisce.

Intensità 2025 per zona, pesate sulla produzione: NORD 233,4, CNOR 133,9, CSUD 188,3, SUD 173,5, CALA 273,5, SICI 162,8, SARD 392,2 g CO2/kWh. A confronto, i fattori ISPRA per la produzione elettrica 2024 di alcune regioni: Lombardia 235, Toscana 167, Lazio 219, Puglia 228, Calabria 239, Sicilia 237, Sardegna 429. L'ordine di grandezza torna, con anni e metodi diversi. Prima della correzione del fattore B03 la Sardegna risultava 686, e il confronto con ISPRA ha fatto trovare l'errore. Fino al 24 dicembre 2026 i valori ripetuti della curva A03 non erano ricostruiti: alcune ore risultavano senza fonti fossili e le medie erano sbagliate, soprattutto in CNOR (162,7 invece di 135,7) e in Sicilia (174,4 invece di 182,2). Con la correzione, sugli stessi dati, nessuna ora resta senza fonti fossili.

Medie pubblicate (issue #81). Il sito è pubblico e non commerciale: il maintainer ha deciso il 23 dicembre 2026 di pubblicare solo poche cifre aggregate calcolate da noi, cioè la media annua e le medie mensili di ogni zona. Le serie orarie e i dati di produzione restano in `data/personal/`. Le medie stanno in `data_reference/zonal_IT_2025.json`, generato in locale con `python -m pipeline.zonal --year 2025` (serve il token) e letto dalla pipeline anche senza token, per esempio nel flusso che costruisce il sito GitHub Pages. Ogni sito riceve la proprietà `ci_zone` con zona e media annua, e la scheda la mostra accanto alla stima, che resta quella regionale. Il riepilogo ha il blocco `carbon_intensity_zones` e la fonte ENTSO-E nell'elenco delle fonti. Lo ZIP con licenza ODbL non contiene né l'una né l'altro: un test lo controlla. Medie annue 2025 a carico costante: NORD 232, CNOR 136, CSUD 195, SUD 185, CALA 238, SICI 182, SARD 412 g CO2/kWh. Il rischio va detto: le note legali di Terna autorizzano la riproduzione solo per uso personale e non commerciale. Il sito è non commerciale ma pubblico, quindi si pubblicano solo aggregati, e verranno tolti se Terna lo chiederà.

## Le ipotesi, tutte in un file

Stanno in `pipeline/config.py` e sono scelte dichiarate, non dati misurati. Vanno sostituite con valori reali dove gli operatori li pubblicano.

- Densità di potenza IT: 0,3 / 0,8 / 1,5 kW per m² di superficie lorda (basso / centrale / alto).
- Fattore di carico, cioè carico medio su potenza nominale: 0,35 / 0,5 / 0,7. Le fonti sono [qui sotto](#da-dove-viene-il-fattore-di-carico).
- PUE: 1,2 / 1,5 / 1,8.
- Potenza di un sito mappato come punto: 0,1 / 0,5 / 2 MW.
- Copertura edificata di un campus: 30%.
- Distanza massima per associare un generatore a un sito: 300 m dal perimetro.
- Modalità personale: fattori ISPRA 2024 per fonte (carbone 862,4, gas 370,6, petroliferi e gas di sintesi 497,2, biomassa 188,8, rifiuti 1592,5 g CO2/kWh; altre fonti zero), media semplice delle ore, scambi fra zone esclusi.
- Istantanea pubblica: oltre il 10% di variazione nel numero di siti o il 15% nel totale delle emissioni, rispetto ai dati pubblicati, serve la lettura di una persona.
- Livello NO2 sulla mappa: scala da 0 a 200 µmol/m², pixel di 0,05° (circa 5 km), qualità minima 75, almeno 3 orbite valide nel mese per colorare un pixel, trasparente fino a 30 µmol/m² e a piena opacità da 120 µmol/m², dodici mesi per esecuzione.
- Forbice di un sito limitato da un massimo (issue #197): il massimo è il valore alto, basso e centrale scendono nella stessa proporzione.
- Tipi di valore dichiarato che possono limitare la stima di un sito, se la fonte li dà come massimo e una persona ne ha verificato l'applicabilità: a regime, autorizzata; per una potenza elettrica totale anche installata. Scenario di sensibilità: Noviglio a 48 MW, fuori dalla stima principale. Fattore massimo di calibrazione per sito: nessuno, finché non viene scelto un valore. Un sito non ancora in funzione il 31 dicembre 2025 vale zero, e la sua potenza resta non attribuita.
- Mesi recenti da rileggere a ogni aggiornamento della verifica, se letti in un mese precedente: 3, compreso quello in corso. Dimensione massima di un pacchetto dei risultati scaricato: 50 MB. Inizio del periodo osservato nelle esecuzioni pianificate: luglio 2018.
- Potenza oltre la quale un impianto è una centrale di rete e non generazione in loco: 100 MW.
- Età massima dei dati di OpenStreetMap letti da un server Overpass (`OVERPASS_MAX_AGE_DAYS`): 2 giorni.
- Criticità (issue #82): aria già carica sopra 100 µmol/m² di NO2 troposferico, media di 12 mesi con almeno 6 mesi validi, cella di 0,1° che contiene il sito; punto cieco: ogni punto, e le impronte sotto i 1000 m² da 5 MW di potenza stimata.
- Worker (`WORKER`, issue #89): coda controllata ogni 30 secondi quando è ferma, al massimo 5 tentativi per lavoro, con 1, 6, 24 e 48 ore di attesa; lavori annuali dal 1° ottobre.
- Server MCP (`MCP`, issue #90): un elenco di siti ha 50 righe se non se ne chiedono altre, al massimo 200; al massimo 50 lavori, 60 esecuzioni nello storico e 15 operatori nel riepilogo; il confronto fra due esecuzioni segnala i siti cambiati con la stessa soglia dell'analisi (25%).
- Lettura di una fonte (`ASSISTED`, issue #91): documenti fino a 5 MB, 60.000 caratteri per risposta (il resto con una nuova richiesta), al massimo 3 reindirizzamenti, 60 secondi in tutto, 8 documenti tenuti in memoria. Nello stesso posto c'è l'elenco delle espressioni che dicono «potenza IT» (`it_phrases`), per esempio «carico IT» o «IT load»: se la frase citata non ne contiene una, la proposta è «ambigua».
- Forbice attorno a un consumo annuo dichiarato (`DECLARED["energy_range"]`, issue #126): ±10%, per la distanza fra l'anno del dato e quello dello scenario e per piccole differenze di perimetro.
- Aria al suolo (`AIR_STATIONS`, issue #126): si associa la centralina NO2 più vicina entro 10 km; la media annua si pubblica solo con almeno il 75% delle ore dell'anno valide.
- Costruito attorno ai siti non controllabili (`BUILT`, issue #183): cerchio di 50 m attorno al punto o al centro dell'impronta; una zona senza edifici entro 1 km vale come non coperta dalla mappa delle altezze; dopo 3 errori di fila su una mappa non si insiste. Non entra nella stima.
- Immagini prima e dopo i lavori (`VIEWS`, issue #185), solo per l'Italia: riquadro di 1 km a 10 m per pixel; siti con un'impronta di almeno 1500 m²; stagione da maggio a settembre; un solo giorno, il più recente con almeno il 98% del riquadro senza nubi, ombre o neve; colori schiariti di 2,8 volte; dopo 3 errori di fila non si insiste; al massimo 60 KB per immagine. La stima non le legge.
- Che cosa manca su OpenStreetMap (`OSM_GAPS`, issue #183): un edificio entro 50 m dal punto è un candidato da controllare, scelto fra quelli che Overpass trova entro 200 m, perché Overpass misura la distanza dai muri; al massimo 5 edifici per attività. Non entra nella stima.
- Anno dei fattori ISPRA regionali (`REGIONAL_CI`): 2024, da aggiornare insieme a `data_reference/regional_ci_IT.csv`.

### Da dove viene il fattore di carico

Fino a dicembre 2026 era 0,4 / 0,6 / 0,8, senza una fonte. Il maintainer ha scelto 0,35 / 0,5 / 0,7 il 26 dicembre 2026 (issue #163), dopo il confronto con i dati qui sotto, letti lo stesso giorno. Resta un'ipotesi. Dove non è scritto altro, il rapporto è un calcolo nostro: energia totale / PUE / (potenza IT × ore dell'anno).

- **Italia, periodo 2025: 0,52.** 42 centri, 131.900 kW IT, 863.562.045 kWh, PUE 1,43. Nel periodo 2024 era 0,42, con 33 centri, 113.348 kW, 634.857.393 kWh e PUE 1,52. Fonte: [cruscotto della Commissione europea](https://link.europa.eu/q7x39t) sui centri dati, aggiornato al 26 novembre 2026, © Unione europea, CC BY 4.0.
- **Quindici paesi dell'Unione, periodo 2025: 0,42.** 1.053 centri, 5.568.841 kW IT, 27.021.740.983 kWh, PUE 1,31. La Francia, da sola, dà 0,45. Stessa fonte.
- **Colocation francese, 2024: 0,36.** Circa 600 MW e 1,9 TWh dei soli apparati informatici, per 23 operatori. Fonte: [Arcep, Pour un numérique soutenable 2026](https://www.arcep.fr/fileadmin/user_upload/observatoire/enquete-pns/edition-2026/enquete-annuelle-pour-un-numerique-soutenable_edition2026_mai2026.pdf), dati citati.
- **Germania, 2026: 0,52.** 3.300 MW e 15 miliardi di kWh dei soli apparati informatici: sono stime di Borderstep, non dichiarazioni. Fonte: [studio Bitkom 2026](https://www.bitkom.org/sites/main/files/2026-12/bitkom-studie-rechenzentren-in-deutschland-2026.pdf), dati citati.
- **CINECA, Casalecchio di Reno, 2025: 0,72.** 1.850 kW IT, 15.724.746 kWh, PUE 1,3502. Fonte: [rendicontazione del CINECA](https://cineca.amministrazionetrasparente.cineca.it/archiviofile/cineca/Informazioni%20ambientali/2026_CINECA_Direttiva%20Efficienza%20Energetica%202023-1791.pdf), dati citati.
- **Un'altra ipotesi, per confronto: 0,5-0,6** per i centri commerciali, nel [rapporto dell'Università di Padova e del WWF](https://www.wwf.it/uploads/WWF-Report-Data-Center-2026.pdf).

Il valore centrale sta vicino al dato italiano più recente, quello basso alla colocation francese, quello alto al CINECA. Vanno letti con quattro cautele:

- i 42 centri italiani sono circa il 22% dei 609 MW e possono non rappresentare gli altri;
- sono dati dichiarati dai gestori: nel [primo rapporto](https://op.europa.eu/o/opportal-service/download-handler?identifier=83be4c3e-5c79-11f0-a9d0-01aa75ed71a1&format=PDF&language=en&productionSystem=cellar) la Commissione considerava affidabile il 70,1% dei centri;
- il [regolamento europeo](https://eur-lex.europa.eu/eli/reg_del/2024/1364/oj) conta la potenza nominale degli apparati installati o, se non si può determinare, quella massima che il centro può reggere. Del totale del Politecnico non abbiamo trovato la definizione esatta: le due potenze possono non coincidere;
- 609 MW è la potenza a fine 2025. I centri appena aperti si riempiono poco alla volta, e un anno intero a quel carico può essere una sovrastima.

Il PUE resta 1,5, anche se i centri italiani del cruscotto dichiarano 1,43.

## Primo risultato: il totale italiano

Con 609 MW IT, le ipotesi centrali e l'intensità 2025 della rete italiana:

    609 MW × 0,5 × 1,5 × 8760 h = 4,00 TWh/anno
    4,00 TWh × 284,78 g/kWh    = 1,14 Mt CO2/anno   (forbice 0,64 – 1,91)

Questo numero, con la sola media nazionale, non dipende da OSM. Con l'intensità regionale il totale dipende da dove stanno i siti: con i 71 siti OSM del 13 dicembre 2026 e il fattore di carico di allora (0,4 / 0,6 / 0,8) era 1,36 Mt CO2/anno (forbice 0,73 – 2,17), compreso il consumo dichiarato dal CINECA, con la quota non attribuita alla media nazionale. Circa due terzi della potenza dei siti mappati sono in Lombardia, dove il fattore è un po' sotto la media.

## Regione, provincia e comune di ogni sito

Per dire a chi chiedere un dato serve sapere in quale ente cade ogni sito (issue #113). `pipeline/places.py` lo chiede a OpenStreetMap, con le aree amministrative che contengono il punto: vale in ogni paese e non richiede file di confini. Il luogo sta nel campo `place` del sito, con nome e codice ufficiale (ISO 3166-2, ISTAT, INSEE e simili), e non entra nella stima.

- I livelli di `admin_level` sono in `PLACES` in `pipeline/config.py`: 4 per la regione, 6 per la provincia, 8 per il comune. Un paese con livelli diversi si aggiunge lì. Una città che è anche regione, come Berlino, vale come comune.
- Provato il 25 dicembre 2026: tutti i 72 siti italiani in 2,6 secondi, 80 siti francesi in 4,5, e un punto in Germania, Spagna, Regno Unito, Irlanda e Paesi Bassi. In Irlanda OpenStreetMap non ha un livello regionale: al suo posto la pagina «Cosa manca» usa la contea. Negli altri paesi i livelli vanno controllati prima dell'uso.
- Se OpenStreetMap non risponde restano i luoghi dell'esecuzione precedente, per i siti che non si sono spostati, e il calcolo prosegue. Con `--overpass-json` e `--osm-geojson`, che lavorano senza rete, il luogo non si legge.
- `python -m pipeline.places --country IT --data CARTELLA` aggiunge i luoghi a dati già calcolati, senza rifare la stima né la verifica. Se la lettura fallisce non scrive nulla.

## Dati pubblici citati e aria al suolo

Accanto alla stima ogni sito porta i dati che altri hanno già pubblicato (issue #126). Solo un consumo dichiarato idoneo entra nella stima; gli altri campi no.

- **Consumo dichiarato** (`declared_energy`): consumo annuo totale e PUE che il gestore pubblica, per esempio per l'articolo 16 del D.L. 131/2024. I dati stanno in `data_reference/declared_energy.csv`, con frase della fonte e data di lettura. Un consumo è idoneo solo se l'anno è quello dello scenario o il precedente, il perimetro è quello del sito e una persona ha scritto `verificato` in `scope_check`. Un consumo idoneo prende il posto dell'energia calcolata da potenza, carico e PUE, con una forbice di ±10%, e le emissioni si ricalcolano con l'intensità della rete: restano una stima. Potenza, calibrazione e affidabilità del sito non cambiano, e i totali sommano l'energia usata per ogni sito. Un sito smentito dal satellite resta a zero. Oggi l'unica riga è quella del CINECA a Casalecchio di Reno: 15.725 MWh nel 2025, PUE 1,3502, letti il 25 dicembre 2026. Il punto su OpenStreetMap si chiama «Leonardo», che però sta al Tecnopolo di Bologna: il 25 dicembre 2026 il maintainer ha deciso che il punto, disegnato a Casalecchio, indica quel centro. Nel 2024 la fonte escludeva la sala F e per il 2025 non dice se è compresa: il consumo vero può essere più alto.
- **Gestore e apertura citati** (`cited`): da comunicati, giornali ed elenchi, in `data_reference/calibration_sites.csv`. Il gestore scritto su OpenStreetMap resta il primo; un legame dedotto da noi è segnato `probabile`.
- **Centralina più vicina** (`air_station`): la media annua di NO2 misurata al suolo da ARPA Lombardia, licenza CC0 1.0, letta a ogni esecuzione con la rete. La centralina misura l'aria di quel punto, traffico e riscaldamento compresi: non dice quanto emette un data center. Contano solo le ore che ARPA segna come valide (`VA`). Fuori dalla Lombardia e dai siti vicini al suo confine il campo manca. Se il servizio non risponde il calcolo prosegue, e il riepilogo scrive `performed: false`.
- **Ricerche fatte** (`source_searches` nel riepilogo): dove si è cercato un dato e con quale esito, da `data_reference/source_searches.csv`. «Non trovato» dice dove abbiamo guardato, non che il dato non ci sia.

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

## Che cosa manca su OpenStreetMap

Per ogni sito `pipeline/osm_gaps.py` scrive che cosa manca (issue #183), nel campo `osm_missing`: il contorno dell'edificio, il nome, il gestore, il numero di piani. I piani non si chiedono per il perimetro di un campus, dove quell'etichetta non va. I generatori non sono nell'elenco: può essere vero che non ci siano.

- **Edifici da controllare** (`osm_candidates`): per i siti segnati come punto, gli edifici già disegnati che contengono il punto o che stanno entro 50 m. La vicinanza non prova che siano il data center, e la stima non li legge. Prova del 27 dicembre 2026: dei 24 punti italiani, 19 cadono dentro un edificio disegnato, 4 ne hanno uno vicino e 1 nessuno.
- **File per MapRoulette**: a ogni esecuzione la pipeline scrive `osm_tasks_XX.geojson`, un'attività per ogni sito con qualcosa che manca. Una persona può caricarlo su [MapRoulette](https://maproulette.org). Contiene solo dati di OpenStreetMap: i valori dichiarati o citati da altre fonti restano fuori, perché licenza e fonte le controlla chi mappa.
- **Nessuna scrittura automatica.** Le regole di OpenStreetMap sulle [modifiche automatiche](https://wiki.openstreetmap.org/wiki/Automated_Edits_code_of_conduct), lette il 27 dicembre 2026, chiedono prima una discussione con la comunità. Qui decide e scrive una persona.
- **Le voci si chiudono da sole.** Quando qualcuno completa un sito, l'esecuzione successiva legge il dato nuovo e toglie la voce dalla pagina e dal file.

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

Sui dati di Overpass del 13 dicembre 2026, calibrati su 609 MW e con il fattore di carico di allora (0,4 / 0,6 / 0,8):

- la Lombardia raccoglie 32 siti su 71 e il 70% delle emissioni stimate, poi Emilia-Romagna (11%) e Piemonte (6%); nessun sito resta fuori dalle regioni;
- i primi dieci siti fanno il 62% del totale;
- i 31 siti senza operatore in OSM portano il 47% della potenza: l'aggregato per operatore dice poco finché quel dato manca;
- con la calibrazione densità, copertura del campus e potenza dei punti cambiano poco il totale, molto la ripartizione: la quota dei primi dieci va dal 57% al 64% con la densità e dal 53% al 65% con la potenza dei punti. Fattore di carico e PUE spostano il totale da 0,91 a 1,81 Mt e da 1,09 a 1,63 Mt;
- senza calibrazione la densità è l'ipotesi che pesa di più: il totale va da 0,18 a 0,73 Mt;
- i controlli segnalano un'impronta di 14,5 ettari, il campus di Noviglio già noto, e due gruppi di edifici a 3-23 m l'uno dall'altro, da verificare in OSM.

## Limiti da conoscere prima di pubblicare numeri

La copertura di OSM è disomogenea: molti data center non sono mappati o lo sono come edifici industriali generici. Con la calibrazione il totale nazionale resta corretto, ma la potenza dei siti mancanti viene attribuita a quelli presenti.

La densità di potenza varia di un ordine di grandezza tra una sala di colocation e un campus per l'IA. Il valore per sito ha quindi una forbice molto larga e va presentato sempre con l'etichetta di affidabilità.

Il fattore di rete è una media annua, corretta per regione in Italia. Non distingue le zone di mercato, le ore del giorno, né chi compra energia rinnovabile.

Le istanze Overpass pubbliche sono pensate per uso leggero. Una risposta con dati di OpenStreetMap più vecchi di 2 giorni (`OVERPASS_MAX_AGE_DAYS`) si rifiuta e si passa al server successivo; se la data manca si accetta con un avviso: il 24 dicembre 2026 un server di riserva ha restituito una copia ferma al 28 luglio. Per una copertura mondiale ricorrente serve un'istanza propria oppure un estratto elaborato con osmium e letto con `--osm-geojson`.

I server di tile di openstreetmap.org non sono adatti a un sito con traffico: la mappa usa in produzione tile vettoriali serviti in proprio (vedi [Sfondo della mappa](interfaccia.md#sfondo-della-mappa)).
