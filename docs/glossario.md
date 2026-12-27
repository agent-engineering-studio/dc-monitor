# Glossario

Le parole che tornano nel sito, spiegate in breve. Ogni voce dice anche che cosa vuol dire qui, perché alcune hanno un significato più stretto del solito.

## Elettricità

- **Potenza IT, in MW.** La potenza elettrica installata per i soli computer: quanta ne possono assorbire al massimo. Non comprende raffreddamento e impianti. In media se ne usa una parte: vedi il fattore di carico.
- **Energia, in MWh o TWh.** La potenza usata per un certo tempo: 1 MW per un'ora fa 1 MWh. Un TWh è un milione di MWh.
- **Fattore di carico.** La quota della potenza IT usata in media nell'anno. Qui è un'ipotesi: {{s:assumptions.load_factor.central}}, con una forbice da {{s:assumptions.load_factor.low}} a {{s:assumptions.load_factor.high}}.
- **PUE.** Tutta l'energia del sito divisa per quella dei soli computer. Con {{s:assumptions.pue.central}}, il valore centrale supposto qui (forbice da {{s:assumptions.pue.low}} a {{s:assumptions.pue.high}}), la parte oltre 1 è raffreddamento e impianti. Più è vicino a 1, meno energia serve oltre ai computer.
- **Generazione in loco.** Elettricità prodotta sul posto, con pannelli, turbine o gruppi elettrogeni. Le emissioni dirette dei generatori non sono nella stima.
- **Zona di mercato.** Una delle parti in cui è divisa la rete elettrica italiana, ciascuna con il suo prezzo. Qui serve solo a mostrare quanto cambia l'elettricità prodotta da un posto all'altro.

## Emissioni

- **CO₂ e tonnellate all'anno.** L'anidride carbonica attribuita all'elettricità consumata in un anno. Mt vuol dire milioni di tonnellate.
- **Intensità carbonica della rete, in g/kWh.** I grammi di CO₂ per ogni kilowattora prodotto. È bassa dove c'è molta energia rinnovabile o nucleare, alta dove si bruciano carbone e gas. Per l'Italia il valore nazionale usato è {{s:carbon_intensity_g_kwh|0}} g/kWh, poi corretto per regione.
- **Scope 2.** Nella contabilità delle emissioni, quelle dovute all'elettricità comprata. Sono le sole stimate qui. Restano fuori quelle dirette del sito (Scope 1) e quelle di costruzione e forniture (Scope 3).
- **Location-based.** Il conto usa l'elettricità che c'è davvero in quella rete, anche se il gestore ha comprato certificati di energia rinnovabile. Il conto che guarda i contratti si chiama market-based.

## Come leggere una stima

- **Stima.** Un numero calcolato da ipotesi dichiarate, non misurato.
- **Forbice.** Il valore basso e quello alto attorno a quello centrale, ottenuti cambiando insieme le ipotesi. Non è un margine di errore statistico: il valore vero può stare anche fuori.
- **Affidabilità.** Quanto si sa della forma del sito. Media: c'è il contorno dell'edificio. Bassa: solo il terreno. Molto bassa: solo un punto. È alta solo se la potenza installata è dichiarata dall'operatore.
- **Impronta.** La superficie del contorno disegnato sulla mappa, in metri quadrati.
- **Densità di potenza.** I kW di potenza IT supposti per ogni metro quadrato. È l'ipotesi che trasforma una superficie in una potenza.
- **Calibrazione e fattore k.** Il passaggio che porta la somma dei siti al totale nazionale noto. Il fattore k è il numero per cui si moltiplica: oggi {{s:calibration_factor_k|2}}.
- **Potenza non attribuita.** La parte del totale nazionale che non si assegna ad alcun sito, perché un massimo documentato lo impedisce o perché il sito non era ancora in funzione. Oggi sono {{s:unattributed_it_mw|1}} MW.
- **Potenza dichiarata.** Un valore pubblicato dall'operatore o in un documento ufficiale, con la fonte citata. Un obiettivo o un minimo annunciato non limita la stima.
- **Scenario.** Una prova del tipo «e se fosse così?» su un solo sito. Non cambia la stima.

## Che cosa vede il satellite

- **Copernicus.** Il programma europeo di osservazione della Terra. I suoi satelliti si chiamano Sentinel e i dati sono gratuiti.
- **Sentinel-2.** Fotografa il suolo, con un dettaglio fino a 10 metri. Serve a vedere se il terreno risulta costruito.
- **NDVI.** Un indice da −1 a 1 che dice quanta vegetazione c'è. Da {{s:verification.rules.ndvi_vegetated|2}} in su qui si legge come terreno vegetato, fino a {{s:verification.rules.ndvi_built|2}} come costruito o suolo nudo.
- **Sentinel-5P.** Osserva i gas nell'aria, con pixel larghi alcuni chilometri. Troppo grandi per isolare un edificio.
- **NO₂, biossido di azoto.** Un gas che nasce dalle combustioni: traffico, riscaldamento, industria. Non è la CO₂ e non dice quanta ne emette un data center.
- **µmol/m².** Micromoli per metro quadrato: quanto NO₂ c'è sopra un metro quadrato, dal suolo fino a una decina di chilometri di quota (la troposfera). Non si confronta con i limiti di legge, che riguardano l'aria che si respira.
- **Stato di verifica.** L'esito dei controlli. Coerente: il terreno risulta costruito e nessun controllo riuscito lo contraddice; spesso l'NO₂ non si è potuto confrontare. Smentito: dove dovrebbe esserci il sito c'è vegetazione. Sottostimato: l'NO₂ è aumentato dopo l'apertura. Non verificabile: il controllo non si può fare. Nessuno di questi conferma le tonnellate stimate.
- **Criticità.** Un segnale che dice dove manca un dato o dove conviene guardare meglio. Non è una classifica di chi inquina.

## Dati e licenze

- **OpenStreetMap.** La mappa libera del mondo, disegnata da volontari. Da qui vengono i siti: chi manca lì manca anche qui.
- **Overpass.** Il servizio con cui si interrogano i dati di OpenStreetMap.
- **ODbL.** La licenza dei dati prodotti. Si possono riusare citando la fonte, e chi pubblica una banca dati derivata deve usare la stessa licenza.
- **Istantanea.** I dati pubblicati sul sito, fermi alla data del calcolo. Quella di oggi è del {{s:generated_at|data}}.
- **Lacuna.** Un dato che serve alla stima e che non abbiamo trovato in una fonte pubblica utilizzabile. La pagina [Cosa manca](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html) dice chi ce l'ha.
- **GeoJSON.** Un formato di testo per dati con una posizione. Lo aprono i programmi di cartografia come QGIS.
