# I file dei dati

I numeri della mappa si possono scaricare e riusare con licenza ODbL 1.0 e le attribuzioni della [licenza dei dati](../licenza-dati.md), tranne le medie per zona di mercato. Questa pagina dice che cosa c'è in ogni file e che cosa vuol dire ogni campo. I termini sono spiegati nel [glossario](../glossario.md).

## Da dove cominciare

Per una sola regione c'è un file Excel. Scegli la regione sulla [mappa](https://agentengineering.it/dc-monitor/) o nella pagina [Cosa manca](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=it) e premi «Scarica … in Excel», con il nome della regione. Dentro trovi:

- **Leggimi**: data, licenza e come leggere i numeri;
- **Siti**: una riga per sito con tutti i dati noti. Ogni stima ha i valori basso, centrale e alto, e l'affidabilità;
- **Fonti per dato**: la frase esatta da cui viene ogni valore citato, con l'indirizzo;
- **Dati mancanti**: che cosa manca a ogni sito, a che punto è la ricerca e a chi chiederlo;
- **Campi**: che cosa vuol dire ogni colonna, in italiano e in inglese;
- **Licenze**: come citare ogni fonte.

Una cella vuota vuol dire «non noto», mai zero. Il file c'è solo per le regioni con almeno un sito sulla mappa.

Per mettere i dati nel portale di un ente c'è il [registro open data](registro.md), con file CSV e un modello da completare.

Per tutto il paese c'è il [pacchetto ZIP dell'Italia](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/download.zip). Contiene:

- `siti_IT.csv`: una riga per sito, da aprire in un foglio di calcolo. Le colonne sono in italiano;
- `siti_IT.geojson`: gli stessi siti con tutti i campi, per i programmi di cartografia;
- `riepilogo_IT.json`: totali, ipotesi e fonti;
- `LICENZA.txt`: licenza e attribuzioni da riportare.

Nel CSV `tipo` è `building` (edificio), `campus` o `point` (punto). `potenza_dichiarata_limite` dice se il valore dell'operatore è un minimo o un massimo, `potenza_dichiarata_uso` se nella stima `sostituisce`, `limita` o non conta (`nessuno`). `consumo_dichiarato_uso` dice lo stesso del consumo annuo. `stato_verifica` può valere anche `non eseguita`.

Nel pacchetto e nei file Excel mancano le medie per zona di mercato, che non si possono distribuire con licenza ODbL. Sono invece nei singoli file qui sotto, nei campi `ci_zone` e `carbon_intensity_zones`: toglile prima di ridistribuirli.

Chi scrive programmi può leggere i singoli file, sempre allo stesso indirizzo:

- siti: [countries/IT/sites.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/sites.json)
- riepilogo: [countries/IT/summary.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/summary.json)
- analisi: [countries/IT/analysis.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/analysis.json)
- storico: [countries/IT/history.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/history.json)
- immagini dell'NO₂: [countries/IT/no2.json](https://agentengineering.it/dc-monitor/mappa/api/countries/IT/no2.json)

L'indirizzo dello storico dà solo i totali del paese. I file interi, con i nomi usati qui sotto e tutte le versioni passate, stanno [nel repository](https://github.com/agent-engineering-studio/dc-monitor/tree/main/pages/data).

## Regole comuni

- `low`, `central`, `high`: valore basso, centrale e alto della forbice. Citare il centrale senza gli altri due toglie un'informazione essenziale.
- `_en`: in fondo al nome di un campo, il testo inglese. Senza, il testo è in italiano, come molti codici: `coerente`, `molto bassa`.
- `null`: nessun valore. Di solito il dato manca; in alcuni campi vuol dire che il caso non si applica, per esempio nessun limite in `capped_at_mw`, o terreno già costruito all'inizio delle osservazioni in `built_since`. Non vuol dire zero. Nome e operatore mancanti sono invece un testo vuoto.
- `performed`: se quel passaggio è stato eseguito. Con `false` gli altri campi del blocco mancano.
- `method`, `note`, `attribution`: in testa a un blocco: come è stato calcolato, un'avvertenza e la citazione richiesta dalla fonte.
- `generated_at`: data e ora del calcolo, in UTC. I mesi sono scritti AAAA-MM.

## I siti: `sites_IT.geojson`

Un elemento per sito, con la posizione del suo punto centrale o del segno sulla mappa. In testa al file ci sono `license` e `sources`. Ogni sito ha questi campi.

**Chi è e dov'è**

- `id`: l'identificativo su OpenStreetMap: `n` per un punto, `w` per un contorno, `r` per una relazione, poi il numero;
- `name`, `operator`: nome e operatore, come sono scritti su OpenStreetMap. Se manca l'operatore si usa il proprietario;
- `osm_url`: la pagina dell'oggetto su OpenStreetMap;
- `kind`: che cosa è disegnato: `building` un edificio, `campus` il terreno, `point` un punto;
- `change`: solo se il sito è cambiato rispetto al calcolo precedente: `kind` vale `nuovo` o `stato_cambiato`, `status_before` è lo stato di prima;
- `footprint_m2`: superficie del contorno, zero per un punto;
- `documented_area`: `null`, oppure la superficie del data center secondo una fonte, quando il contorno sulla mappa è più grande. `area_m2` è il valore, `status` dice se la stima lo usa al posto di `footprint_m2` (`used`) o no (`excluded`), `reason` il motivo se non lo usa. Poi la fonte (`source_url`, `source_title`), la data in cui è uscita (`published_date`), la frase alla lettera (`quote`), la data di lettura (`read_at`), il giorno dell'approvazione di una persona (`checked_at`) e le note;
- `levels`: numero di piani, se è scritto sulla mappa;
- `place`: dove si trova secondo i confini di OpenStreetMap: `region`, `province` e `municipality`, ciascuno con nome e codice.
- `cited`: gestore (`operator`) e apertura (`in_service`) da fonti citate, con frase, indirizzo e data di lettura. `site_link` dice se il legame con l'edificio è `certo` o `probabile`; `others` elenca altri gestori dello stesso edificio. Vuoto se non c'è nulla.

**La stima**

- `it_mw`: potenza IT, in MW;
- `mwh_y`: elettricità consumata in un anno, in MWh;
- `tco2_y`: emissioni di un anno, in tonnellate di CO₂;
- `ci_g_kwh`: intensità della rete usata per questo sito;
- `ci_zone`: media della zona di mercato, solo per confronto: non entra nella stima. `zone` è la zona, `mean_g_kwh` la media, `year` l'anno;
- `confidence`: affidabilità: `alta`, `media`, `bassa`, `molto bassa`;
- `calibration`: i passaggi del calcolo: `geometry_mw` è la potenza prima della calibrazione, dalla superficie o, per un punto, da un valore uguale per tutti, `factor` il moltiplicatore, `calibrated_mw` il risultato prima dei limiti. `capped_at_mw` è il massimo documentato che ha ridotto il valore centrale, `cap_value_type` il suo tipo, `range_limit_mw` il massimo che fa da valore alto della forbice, `range_scale` di quanto ha ridotto i tre valori;
- `sensitivity`: solo se per il sito c'è uno scenario: la potenza supposta (`it_mw`), il nome (`name`), il motivo (`reason`), la fonte (`source_url`) e i valori che ne verrebbero, in `scenario_it_mw` e `scenario_tco2_y`. `moved_mw` è la potenza tolta al sito, `id` e `version` indicano lo scenario. Non è la stima.
- `estimate_without_declared`: solo se il sito ha un dato dichiarato usato nella stima: che cosa darebbe il modello senza quel dato, con la forbice. `it_mw` c'è se è dichiarata la potenza, `mwh_y` se è dichiarato il consumo, `confidence` è l'affidabilità di quella stima. Serve al confronto e non entra nel calcolo.

**Che cosa ha dichiarato l'operatore: `declared`**

Vale `null` per quasi tutti i siti. Dove c'è, contiene:

- `it_mw`, `power_kind`, `pue`: la potenza in MW, se è quella dei computer (`it`), quella elettrica totale (`elettrica`) o se la fonte non lo dice (`non_indicata`), e il PUE dichiarato;
- `value_type`: `installata`, `a_regime` (a pieno sviluppo), `autorizzata`, `obiettivo` o `non_indicato`;
- `perimeter`: se riguarda l'edificio, una fase o tutto il campus;
- `bound_kind`: se il numero è un minimo (`inferiore`), un massimo (`superiore`), un valore esatto (`puntuale`) o non si sa (`non_noto`);
- `source_url`, `source_title`, `quote`: la fonte e la frase copiata alla lettera;
- `reference_date`, `published_date`, `read_at`: a quando si riferisce il dato, quando è uscito, quando è stato letto;
- `status`, `reason`: `used` se sostituisce la stima, `excluded` se no, e perché;
- `cap`, `cap_reason`: se vale come massimo per la stima, e se no perché;
- `scope_check`, `scope_note`, `scope_source_url`: `verificato` se una persona ha controllato che il dato riguardi proprio questo sito, con spiegazione e fonte;
- `others`: altri valori dichiarati per lo stesso sito.

**I dati pubblici citati**

Questi campi ci sono solo dove il dato è stato trovato. Nella stima entra solo un consumo con `status` uguale a `used`.

- `declared_energy`: il consumo annuo dichiarato dal gestore: `energy_mwh` in MWh, `pue`, `year` l'anno, `perimeter` che cosa copre, `status` (`used` se prende il posto dell'energia calcolata, `excluded` se no) con il motivo in `reason`. Poi la fonte (`source_url`, `source_title`), la frase alla lettera (`quote`), la data di lettura (`read_at`), la verifica di una persona (`scope_check`) e il suo perché nelle due lingue (`scope_note`, `scope_note_en`);
- `service`: `null` per i siti nella stima. Per un sito non ancora in funzione alla data della stima (`scenario_date`) dice perché: `state` (`aperto_dopo` o `in_costruzione`), `opened` il mese di apertura, `state_date` la data della fonte che lo dice in costruzione, `partial` se una parte era già attiva, `site_link` quanto è sicuro il legame con l'edificio, `removed_mw` la potenza passata alla quota non attribuita. Poi la fonte (`source_url`, `source_title`), la data in cui è uscita (`published_date`), la frase alla lettera (`quote`), la data di lettura (`read_at`), il giorno dell'approvazione di una persona (`checked_at`) e le note. I suoi valori a zero **non** sono una stima di zero emissioni;
- `air_station`: la centralina di qualità dell'aria più vicina: `name` e `municipality` dicono qual è, `distance_km` quanto dista, `no2_ug_m3` la media di NO₂ dell'anno `year` in µg/m³, `hours` le ore valide, `url` la fonte. È l'aria di quel punto, non l'emissione del sito. Senza abbastanza ore valide la media è `null`.

**I controlli dal satellite: `verification`**

- `status`: `coerente`, `sottostimato`, `smentito` o `non verificabile`. Nessuno conferma le emissioni stimate. Un sito `smentito` ha la stima portata a zero;
- `building`: il controllo del terreno. `result` è `compatibile`, `non_costruito` o `non_verificabile`, con il motivo in `reason`. `ndvi_recent` è l'NDVI medio recente, `built_since` il mese in cui il terreno ha smesso di essere vegetato;
- `no2`: il confronto dell'aria prima e dopo l'apertura. `result` è `anomalia`, `nessuna_anomalia` o `non_verificabile`, con il motivo in `reason`. `change` confronta, dopo e prima, il rapporto fra l'NO₂ sul sito e quello dei dintorni: 1 vuol dire che il sito non è cambiato rispetto ai dintorni. `months_before` e `months_after` dicono quanti mesi si sono usati. `opened` è il mese preso come apertura e `opened_source` da dove viene: `dichiarata`, da un documento, o `sentinel2`, il mese in cui il satellite vede sparire la vegetazione, cioè l'inizio dei lavori;
- `note`: un'avvertenza, se serve.

**Segnali e impianti vicini**

- `criticality`: i [segnali](../algoritmi/criticita.md) del sito. `signals` li elenca, `main` è il primo per priorità, `air_umol_m2` è l'NO₂ medio dell'aria della zona, non del sito;
- `onsite_generation`: i generatori disegnati sulla mappa attorno al sito: `count` quanti, `by_class` di che tipo, `sources` le fonti di energia, `declared_output` la potenza scritta sulla mappa, `combustion` se almeno uno brucia qualcosa, `nearby_grid_plants` le centrali di rete accanto.
- `built`: solo per i siti il cui edificio non è controllabile, che cosa dicono due mappe Copernicus entro 50 m. `land_cover` è la copertura del suolo, `height` l'altezza degli edifici. `result` è `presente`, `assente`, `non_coperto` (la mappa non arriva lì) o `non_letto`; `year` è l'anno della mappa, `read_at` la data di lettura. È un indizio: non dice che l'edificio sia il data center;
- `views`: solo per i siti in cui la vegetazione risulta rimossa e l'impronta è di almeno 1500 m², le due immagini Sentinel-2 di prima e dopo i lavori. `before` e `after` hanno il giorno dell'immagine (`day`) e la data di lettura (`read_at`), oppure `null` se l'immagine non è disponibile. `bbox` è il riquadro in metri (EPSG:3857), `outline` il contorno del sito in millesimi dell'immagine dall'angolo in alto a sinistra, `settings` la resa: metà lato in metri, pixel per lato, schiarimento;
- `osm_missing`: che cosa manca su OpenStreetMap: `outline` (contorno), `name`, `operator`, `levels` (piani);
- `osm_candidates`: per i siti segnati come punto, gli edifici già disegnati che lo contengono (`contains`) o che stanno entro 50 m (`distance_m`), con la superficie `area_m2` e se hanno già i piani (`levels`). Un elenco vuoto vuol dire che non ce ne sono; se il campo manca, non sono stati letti. La stima non li usa;

## Il riepilogo: `summary_IT.json`

I totali del paese e tutto ciò che serve per rifare il conto.

**I totali**

- `country`, `sites`, `sites_by_kind`: il paese, quanti siti e quanti per tipo;
- `total_it_mw`: potenza IT totale, in MW. Con la calibrazione i tre valori sono uguali: il totale nazionale è preso come dato, non vuol dire che sia certo;
- `total_twh_y`: elettricità di un anno, in TWh;
- `total_mtco2_y`: emissioni di un anno, in milioni di tonnellate di CO₂;
- `method_note`: in due righe, che cosa è compreso e che cosa no.

**La calibrazione**

- `raw_it_mw_from_geometry`: la somma delle potenze dei siti prima della calibrazione;
- `national_it_mw_reference`: il totale nazionale noto, da una fonte citata;
- `national_consumption`: solo nei paesi che lo hanno, l'elenco dei consumi dei data center stimati da fonti ufficiali, ciascuno con forbice, anno, perimetro, fonte, licenza e citazione. Si mostra accanto alla stima e non entra nel calcolo;
- `outside_mainland`: solo per i paesi con territori su un'altra rete elettrica, quanti siti d'oltremare restano fuori dalla stima;
- `calibration_factor_k`: il fattore k che porta dall'una all'altro;
- `sites_capped`, `max_site_factor`: i siti con la stima ridotta da un massimo documentato e il limite al moltiplicatore, se è impostato;
- `unattributed_it_mw`, `unattributed_by_reason`: la potenza non attribuita ad alcun sito, e perché;
- `service`: i siti fuori dalla stima perché non ancora in funzione (`not_in_service`) alla data `reference_date`, le righe senza effetto con il motivo (`unused`) e la data dell'ultima lettura (`read_at`);
- `not_in_service_it_mw`: per ciascuno di questi siti, con il suo codice, la potenza in MW che avrebbe avuto nella stima;
- `declared_power`: quanti valori dichiarati sono stati letti (`rows`), usati (`sites_used`) ed esclusi (`excluded`), quanta potenza coprono (`it_mw`), quanta ne resta (`residual_it_mw`) e se superano il totale nazionale (`exceeds_national_total`). `unmatched` elenca quelli senza un sito sulla mappa, `reference_date` è la data a cui si valutano, `schema` la versione dei campi.
- `cited`: quanti siti hanno dati da fonti citate (`sites`), quanti un gestore (`operator`), quanti una data di apertura (`in_service`), e la data dell'ultima lettura (`read_at`).
- `declared_comparison`: solo per l'Italia, `performed` dice che il confronto fra stima e dati dichiarati è stato calcolato;

**L'elettricità**

- `carbon_intensity_g_kwh`, `carbon_intensity_year`: intensità media nazionale e anno a cui si riferisce;
- `carbon_intensity_regional`: la correzione per regione: `ratios` dice per quanto si moltiplica in ciascuna, `reference_year` l'anno dei fattori, `sites` i siti corretti, `outside_regions` quelli fuori da ogni confine;
- `carbon_intensity_zones`: le medie per zona di mercato, annue e mensili (`zones`) dell'anno `year`, solo per confronto. `published` dice se si possono pubblicare.

**Come sono stati letti i siti**

- `osm_input`, `osm_timestamp`, `osm_elements`: da dove è stato letto OpenStreetMap, a quale data e quanti oggetti;
- `dropped_duplicates`: i doppioni tolti, per tipo;
- `unusable_geometry`: quanti data center di OpenStreetMap restano fuori perché il loro contorno non è leggibile;
- `onsite_generators`: i generatori trovati e collegati ai siti;
- `places`: per quanti siti si sono letti Regione, provincia e Comune (`read`), per quanti restano quelli di prima (`kept`), quante letture sono fallite (`failed`) e quanti siti ne sono senza (`missing`);
- `air_stations`: se le centraline sono state lette (`performed`), per quale anno (`year`) e per quanti siti (`sites`);
- `built`: le letture delle due mappe Copernicus attorno ai siti con l'edificio non controllabile. `performed` dice se ce n'è almeno una, `read` quante sono riuscite, `kept` quante sono conservate da un calcolo precedente, `failed` quante non sono riuscite, `radius_m` il raggio in metri;
- `osm_gaps`: la ricerca degli edifici attorno ai siti segnati come punto e le voci che mancano su OpenStreetMap. `performed` dice se è riuscita per almeno un punto, `read` per quanti punti è riuscita, `failed` per quanti no, `nearby_m` la distanza massima in metri, `missing` quanti siti mancano di ciascuna voce;
- `views`: le immagini prima e dopo i lavori. `sites` dice quanti siti sono adatti, `read` quante immagini sono state lette in questa esecuzione, `kept` quante sono conservate da un calcolo precedente, `failed` quante non sono state lette, perché il servizio non ha risposto o non c'era un giorno sereno;
- `declared_energy`: quanti siti hanno un consumo dichiarato (`sites`), quanti lo usano nella stima (`used`) e i consumi rimasti senza sito (`unmatched`);
- `source_searches`: le ricerche di dati già fatte: `scope` è il sito, il codice di una Regione, o `*` per tutto il paese, `datum` il dato cercato, `status` l'esito, `url` dove, `checked_at` quando, `note` che cosa si è trovato;
- `coverage`: quanti data center noti da altre fonti ci sono anche su OpenStreetMap. Dei siti noti (`known`) dice quanti sono `presente`, quanti solo un edificio `generico` e quanti `assente`; `share_mapped` è la quota dei presenti, `generic_checked` se si sono cercati gli edifici generici, `limits` le distanze usate, `sources` le fonti;
- `changes`: siti nuovi (`new`), spariti (`gone`) e con stato cambiato (`status_changed`) rispetto al calcolo precedente, del `previous_generated_at`;
- `run_id`: il numero dell'esecuzione nell'archivio.

**Verifica, ipotesi e fonti**

- `verification`: periodo osservato (`from`, `to`, `last_month`), soglie usate (`rules`), numero di siti per stato (`by_status`), origine dei dati (`mode`, `bundle`), siti per cui si è usata una data di apertura documentata (`openings_used`) e giorno in cui quelle date sono state lette (`openings_read_at`), consumo del servizio (`cdse_usage`) e codice di controllo del pacchetto della verifica, che non è fra i file pubblicati (`published_sha256`);
- `criticality`: quanti siti hanno ciascun segnale (`by_signal`), quanti nessuno (`none`) e le soglie (`thresholds`);
- `no2_layer`: quanti mesi di immagini dell'NO₂ ci sono (`months`), l'ultimo (`last_month`), quelli non riusciti (`failed`) e il consumo del servizio (`cdse_usage`);
- `assumptions`: le [ipotesi della stima](../riferimenti/calcolo.md): densità, piani, quota costruita dei campus, potenza di un punto, carico, PUE;
- `sources`: ogni fonte con licenza, attribuzione, indirizzo e data di lettura;
- `license`: la licenza dei dati prodotti.

## L'analisi: `analysis_IT.json`

Gli stessi numeri raggruppati. Come si leggono è spiegato in [L'analisi dei risultati](../algoritmi/analisi.md).

- `calibrated`: se i valori sono calibrati sul totale nazionale;
- `total`, `mapped`, `unattributed_it_mw`, `unattributed_by_reason`: il totale del paese, la parte assegnata ai siti e quella che resta fuori;
- `by_operator`, `by_kind`, `by_confidence`, `by_region`: i gruppi, per operatore, tipo, affidabilità e regione. Ognuno ha `label`, `sites`, potenza, emissioni e `share`, la quota della potenza IT dei siti mappati, da 0 a 1;
- `concentration`: la quota di emissioni dei siti maggiori (`share`): `top` dice quanti se ne contano;
- `sensitivity`: come cambiano i risultati spostando una sola ipotesi alla volta (`param`), con e senza calibrazione;
- `scenarios`: le prove «e se fosse così?» su un sito, con i valori della stima (`baseline`) e quelli dell'ipotesi (`scenario`);
- `checks`: i valori da ricontrollare a mano: `check` dice quale regola è scattata, `value` il valore, `limit` la soglia;
- `compared_with_previous`: i siti nuovi, spariti o cambiati oltre la soglia `min_change`;
- `limits`: le soglie usate in questo file;
- `country`, `sources`, `license`: come nel riepilogo.

## Gli altri file

- `observations_IT.json`: le osservazioni di Copernicus mese per mese attorno ai siti. `ndvi` è la serie del terreno, `no2_ratio` il rapporto fra l'NO₂ sul sito e quello dei dintorni, `ok` dice se il mese ha abbastanza osservazioni valide. Non sono misure delle emissioni;
- `views/`: le immagini Sentinel-2 di prima e dopo i lavori, 100 × 100 pixel da 10 m. Il nome ha il paese, il sito e il giorno. Mostrano la superficie, non le emissioni;
- `no2_IT.json`: l'indice delle immagini mensili dell'NO₂: riquadro (`bbox`), mesi (`months`), scala dei colori (`stops`) e unità, mol/m². Nei siti `air_umol_m2` è invece in milionesimi, µmol/m². Le immagini PNG stanno nella cartella `no2/`;
- `history_IT.json`: una voce per ogni pubblicazione: i totali in `runs` e la stima di ogni sito in `sites`. Lì `it_mw` è il solo valore centrale, senza forbice;
- `candidates_IT.json`: i data center noti da altre fonti, confrontati con OpenStreetMap. Quelli che mancano sulla mappa non entrano nella stima;
- `osm_tasks_IT.geojson`: un'attività per ogni sito con qualcosa che manca su OpenStreetMap, da caricare a mano su MapRoulette;
- `manifest_IT.json`: dimensione e codice di controllo (`sha256`) dei file, e versione del programma con cui è stata preparata la pubblicazione (`code_version`).

## Prima di riusarli

- Scrivi che sono **stime** e riporta la forbice.
- Per un singolo sito il valore è molto incerto: il totale nazionale è più solido.
- Non confrontare due siti per dire chi inquina di più: la differenza può venire da come sono disegnati sulla mappa.
- Cita dc-monitor, la data del calcolo e le attribuzioni della [licenza dei dati](../licenza-dati.md).
