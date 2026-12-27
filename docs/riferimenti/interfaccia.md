# Interfaccia

Come sono fatte la mappa e le altre pagine, e perché.

## Interfaccia

Colori, spaziature, raggi e scala tipografica sono proprietà CSS definite una sola volta in `:root`, in `web/style.css`. La pagina non scrive colori nel codice JavaScript: `app.js` legge dal foglio di stile anche il colore di ogni stato, così la fonte resta una sola. I caratteri sono quelli di sistema, quindi non c'è nessun file di font da servire o da licenziare.

Il tema scuro segue l'impostazione del sistema (`prefers-color-scheme`). Valgono i token scuri, lo sfondo della mappa passa alla variante scura in scala di grigi di Protomaps, e controlli e attribuzione di MapLibre seguono il tema. Se l'impostazione cambia con la pagina aperta, la mappa si ridisegna. Il contrasto è calcolato con la formula WCAG per entrambi i temi: almeno 4,5:1 per i testi e almeno 3:1 per i simboli degli stati e per i bordi dei controlli. Le linee di separazione sono decorative e restano più chiare.

La grandezza dei cerchi viene dalla stima: più CO₂ stimata, cerchio più grande. Il colore dice quanto sappiamo del sito oppure, se si sceglie «Aria della zona», quanto NO₂ ha letto Sentinel-5P nella zona del sito, in media negli ultimi dodici mesi. Con questa scelta, rosso con un anello vuol dire almeno 100 µmol/m², cioè il segnale «aria già carica» descritto in [Verifica, criticità e prove](verifica.md); la soglia è una scelta nostra, non una norma. Prima si poteva colorare anche per esito del satellite, affidabilità e criticità: tre letture confondevano, e ora stanno nella scheda e nei filtri dell'elenco. La vista mondiale colora per affidabilità, perché l'NO₂ lì non c'è.

Ogni classe si riconosce anche senza colore, dalla forma del cerchio, sulla mappa, nell'elenco e nella scheda:

- affidabilità alta, potenza dichiarata: cerchio pieno con un anello esterno;
- «edificio visto» (stato `coerente` nei dati) e affidabilità media: cerchio pieno;
- «NO₂ in aumento» (`sottostimato`): cerchio pieno con un anello esterno;
- «edificio non visto» (`smentito`) e affidabilità molto bassa: cerchio vuoto con tratto spesso;
- «non controllabile» (`non verificabile`) e affidabilità bassa: cerchio a riempimento tenue.

La pagina dice che cosa ha visto il satellite con i fatti, non con la parola «coerente», che si leggeva come una conferma della stima (issue #113). Per lo stesso motivo «edificio visto» è color inchiostro e non verde. Nei dati, nell'API e nell'indirizzo gli stati conservano i loro nomi.

La mappa occupa quasi tutto lo schermo. La barra in alto porta a «Siti», «Cosa manca» (che cosa manca nel territorio, descritta sotto), «Manifesto», «Come funziona» e al cambio di lingua; con più paesi c'è anche la scelta del paese. Un riquadro piccolo mostra il totale stimato con la forbice, la scelta di che cosa dice il colore dei cerchi con la sua legenda, e le barre della CO₂ stimata per regione. Tutto il resto (potenza, consumo, metodo, calibrazione, fonti, scaricamento) si apre da «Altri numeri, fonti e dati». La legenda elenca solo le classi presenti. Caricamento, assenza di dati ed errore compaiono nel riquadro; in caso di errore c'è il pulsante «Riprova». Su schermo stretto il riquadro sta in basso con il totale, e un pulsante apre la legenda. L'attribuzione resta visibile, tranne su schermo stretto mentre una scheda o l'elenco coprono la mappa.

Controllato il 25 dicembre 2026 con Chrome senza interfaccia sui dati pubblicati, a 1440×900, 900×700 e 390×844, nei due temi e nelle due lingue: nessun errore, nessuna richiesta a domini esterni, nessuno scorrimento orizzontale.

### Che cosa dice il colore

La grandezza del cerchio viene sempre dalla CO₂ stimata. Il colore si sceglie nel riquadro (issue #177):

- **Quanto ne sappiamo**, la scelta iniziale: quanti dei sette dati che servono abbiamo su quel sito, da nessuno a quattro o più. È una tinta sola, dal chiaro allo scuro (al contrario nel tema scuro), leggibile anche in grigio. Non dice quanto un sito inquina, e la legenda lo scrive;
- **Aria della zona**: l'NO₂ misurato da Sentinel-5P nella zona del sito, sopra o sotto la nostra soglia. Solo con questa scelta la mappa mostra anche il livello mensile dell'NO₂, con la scala, il mese e la frase che non sono le emissioni dei data center.

Sotto, le barre della **CO₂ stimata per regione** hanno la forbice di ciascuna, sommata con la stessa regola del territorio scelto. Un clic sceglie la regione. Una regione senza stima lo dice a parole, perché non è zero. I siti senza territorio sono contati a parte. I calcoli stanno in `web/charts.js`.

### Scelta del territorio

In cima al riquadro si sceglie una Regione, una Provincia o un Comune (issue #115). La mappa si sposta lì; totale, forbice, legenda ed elenco riguardano solo quel territorio, e il collegamento «Cosa manca qui» apre la pagina «Cosa manca» sullo stesso Comune o sulla stessa Regione; quella pagina non ha le province, quindi da una Provincia si apre la sua Regione. Funziona allo stesso modo in locale e nella versione statica, perché usa solo i siti già scaricati.

- **Livelli.** Si vedono solo i territori con almeno un sito mappato. Provincia e Comune compaiono dopo la prima scelta; la Provincia serve a restringere i Comuni e si può saltare. Dove OpenStreetMap non ha un livello, come le regioni in Irlanda, si parte dal successivo. Se i siti non hanno ancora i luoghi, la scelta non compare. Su schermo stretto, a riquadro chiuso, la Provincia si vede solo se è scelta.
- **Totale.** `web/territory.js` somma i siti con la regola di `web/sums.js`, la stessa della pipeline; un test confronta i due calcoli. La potenza installata in un territorio non è nota: è una quota stimata di quella nazionale, e la pagina lo dice. Copertura, cambi e potenza non attribuita valgono solo per il paese intero e in un territorio non ci sono.
- **Indirizzo.** La scelta si può condividere, per esempio `#paese=IT&regione=IT-25` o soltanto `#paese=IT&comune=015146`: la regione si ricava. I codici sono quelli di OpenStreetMap (ISO 3166-2 e ISTAT), oppure il nome dove il codice manca. Un valore sconosciuto si ignora. «Indietro» torna al territorio precedente.
- **Filtri.** Ricerca e filtri dell'elenco lavorano dentro il territorio, e «Azzera ricerca e filtri» non lo cambia. Lo scaricamento dei dati resta completo; accanto compare il file Excel della regione (issue #129), anche con una Provincia o un Comune scelti.

### Stime e dati dichiarati

Nel riquadro, sopra «Altri numeri, fonti e dati», una sezione elenca i siti italiani con un dato dichiarato usato nella stima (issue #167). Per ciascuno mostra il dato, la stima che il modello darebbe senza, la differenza e se il dato cade nella forbice; per primi vengono i più lontani, misurati sul rapporto fra i due valori: il doppio e la metà contano uguale. In cima dice quanti siti hanno potenza e consumo dichiarati, con la regola di «Cosa manca» (`declaredCounts` in `web/gaps.js`). Con un territorio scelto riguarda solo quello. La stessa cosa si legge nella scheda del sito. Le regole stanno in `web/compare.js`: dentro o fuori si decide sulle cifre mostrate. La sezione non compare con dati pubblicati prima di questa funzione.

### Scheda del sito

Il clic su un cerchio apre la scheda del sito: a destra su schermo largo, al posto del riquadro, con la scala dell'NO2, se accesa, che passa a sinistra; come foglio dal basso su schermo stretto. La mappa sposta il sito, se serve, nella parte libera, e lo segna con un doppio anello chiaro e scuro, visibile su ogni sfondo. Accanto a ogni titolo un'etichetta dice da dove viene il dato, sempre a parole e non solo con il colore:

- **Emissioni di CO₂, «stima nostra»**: la forbice disegnata con il valore centrale, la frase che è un calcolo e non una misura, e l'affidabilità;
- **Come arriviamo a questo numero** (issue #172): un passo alla volta, dalla superficie mappata alla potenza ricavata da lì, alla potenza usata, all'elettricità e alla CO₂, ognuno con la forbice. Le potenze stanno sulla stessa scala. Un dato dichiarato prende il posto del passo calcolato, con l'etichetta «da una fonte». Una potenza dichiarata che la stima non usa resta in vista come rombo sulla stessa barra, con il collegamento, e il motivo si apre a richiesta. Le regole stanno in `web/steps.js`;
- **Terreno e aria, «misurati dal satellite»**: quattro domande. C'è un edificio? Com'è l'aria in questa zona, con l'NO₂ fra il valore più basso e il più alto dei siti, la nostra soglia e, dove c'è, la centralina a terra più vicina. Questo NO₂ viene dal data center? Il satellite non può dirlo: il valore è la media di una cella di 0,1° (circa 11 × 8 km alla latitudine di Milano), che la mappa disegna finché la scheda è aperta. E la CO₂? Copernicus oggi non può misurarla. Il confronto prima e dopo l'apertura compare solo dove è riuscito. Se è riuscito un solo controllo l'etichetta è «misurato solo il terreno» o «misurata solo l'aria»; se nessuno, «nessuna misura utile»;
- **Gestore e apertura, «da una fonte»**, solo se una fonte c'è (issue #126): il dato e il collegamento, accanto a OpenStreetMap e mai al suo posto. Un legame dedotto da noi porta «forse» e non toglie il gestore dai dati mancanti;
- **Dati che mancano per questo sito**: solo il numero, con il collegamento alla pagina «Cosa manca» aperta su quel sito.

Un sito senza nome prende quello del Comune, per esempio «Data center a Ferrera Erbognone».

Sotto, a richiesta, si aprono:

- «Tutti i valori stimati e da dove vengono», con tutto ciò che segue fino al satellite;
- emissioni stimate e potenza IT, ciascuna con la forbice disegnata: la barra va dal valore basso al valore alto e la tacca segna il centrale, così si vede da che parte la forbice è più larga;
- potenza dichiarata, se c'è, con la fonte e il motivo per cui è usata o no;
- consumo, stimato o dichiarato dal gestore con la sua fonte, con la forbice e, sotto «Dati usati nel calcolo», intensità della rete, tipo di mappatura e superficie. «Altri dati, non usati nel calcolo» raccoglie la generazione in loco mappata in OSM, l'intensità della zona di mercato e le relative avvertenze;
- «Come è cambiata la stima»: le emissioni stimate del sito nelle esecuzioni successive, con la forbice come area, dall'archivio PostGIS (`/api/sites/<id>/history`). Senza archivio la scheda dice che lo storico non è disponibile; con una sola esecuzione, che comparirà dalla prossima;
- «Il satellite mese per mese»: esito e motivo dei due controlli, e la frase fissa che il satellite controlla la superficie e l'aria attorno al sito, non misura le emissioni del data center;
- «Prima e dopo i lavori, dal satellite» (issue #185): nei siti con la vegetazione rimossa, due immagini Sentinel-2 dello stesso riquadro, con la data, il contorno del sito e la frase che mostrano la superficie e non le emissioni. Se ne manca una, la scheda dice che le immagini non sono disponibili;
- sotto, i grafici delle serie mensili (issue #57). Il primo mostra l'NDVI Sentinel-2 dentro l'impronta, con le due soglie (vegetato 0,40, costruito o suolo nudo 0,25) e il mese in cui la vegetazione risulta rimossa. Il secondo mostra il rapporto NO2 sito/sfondo Sentinel-5P con le finestre prima e dopo l'avvio usate dal confronto e la linea «come i dintorni». I mesi che le regole non usano, perché nuvolosi o con meno di 5 giorni osservati, restano visibili come punti vuoti. Sotto i grafici compare l'ultimo mese con un dato satellitare. Ogni grafico ha una frase che ne riassume il contenuto, letta anche dai lettori di schermo. I grafici sono SVG disegnati dalla pagina, senza librerie, con i colori del tema chiaro e scuro. Le serie le scrive la pipeline con `--verify` in `data/observations_XX.json`, e la pagina le legge da `/api/countries/XX/sites/<id>/observations`. Senza verifica la sezione dice che non ci sono osservazioni;
- «Criticità»: i segnali del sito, con il collegamento a come colmare ciascuna lacuna;
- il link a OpenStreetMap, mostrato solo se ha la forma `https://www.openstreetmap.org/node|way|relation/<numero>`. Nome e operatore arrivano da OpenStreetMap ed entrano solo come testo.

Il sito scelto si scrive nell'indirizzo, per esempio `#paese=IT&sito=way/945724439`: il link si può condividere e riapre la scheda al caricamento, e il tasto Indietro del browser la chiude. Un identificativo che non esiste nei dati, o un paese diverso, non apre nulla e l'indirizzo viene ripulito.

Da tastiera: con il fuoco sulla mappa le frecce la spostano e Invio apre la scheda del sito visibile più vicino al centro. All'apertura il fuoco va sul titolo della scheda; Esc o il pulsante di chiusura la chiudono e il fuoco torna dove era, di solito la mappa. L'elenco dei siti, descritto sotto, dà l'accesso completo da tastiera e da lettore di schermo.

Controllata il 16 dicembre 2026 con Chromium senza interfaccia (Playwright), su desktop e su mobile, nei due temi e in scala di grigi, con un sito il cui nome e operatore contengono marcatori HTML e script: restano testo, nessun elemento viene creato.

### Pagina «Cosa manca»

`web/cosa-manca.html` (issue #113, #127 e #177) mostra con grafici che cosa sappiamo dei data center e che cosa no. Si apre sul paese intero; Regione e Comune sono un filtro facoltativo, che l'indirizzo della pagina ricorda. La scheda di un sito la apre su quel sito solo (`cosa-manca.html#IT/sito/w86005985`, issue #172). Il vecchio indirizzo, che si chiamava «lacune», porta qui e conserva lingua, territorio e sito.

- **Che cosa sappiamo e che cosa no**: una barra per dato, lunga quanto i siti e divisa per stato. Gli stati sono «noto»; «pubblicato, ma non basta», se una fonte c'è ma non dà ciò che serve; «pubblico, ma non riusabile per il singolo sito»; «cercato e non trovato»; «non ancora cercato». Gli ultimi tre vengono da `data_reference/source_searches.csv`: per ogni sito vale la riga più precisa fra sito, Regione e paese. La pagina non dice mai che un dato non esiste. Aprendo una riga si legge a che cosa serve il dato, chi lo ha, la norma, la fonte dei valori noti e dove si è cercato.
- **Come si arriva alla CO₂**: potenza × uso dei server × raffreddamento × emissioni della rete. Ogni riquadro dice se il valore è dichiarato, stimato, un'ipotesi o un dato pubblicato. Dove il gestore dichiara il consumo, quel valore prende il posto dei primi tre. I generatori sono a parte, perché non entrano nel conto.
- **Quanto cambia con un dato vero**: la forbice del sito più grande con il consumo dichiarato, accanto a quella del sito con la stima centrale più vicina fra quelli stimati dalla superficie. È un esempio, e la pagina lo scrive.
- **Regione per regione**: quanti siti di ogni regione hanno ciascun dato. Scegliendo una regione la pagina si apre lì; con un territorio o un sito aperto la tabella non c'è.

I controlli del satellite stanno in un blocco a parte, perché non sono dati che qualcuno può pubblicare. In fondo la pagina dice che cosa i dati permettono di affermare e che cosa no, sia per chi allarma sia per chi rassicura.

Quel blocco divide ogni limite per causa, con il numero di siti e che cosa può risolverlo (issue #183). Dove ci sono, riporta le due mappe Copernicus del costruito, con anno e limiti. Subito dopo, «Che cosa manca su OpenStreetMap» conta le voci mancanti; aperta su un sito, elenca le voci, gli edifici già disegnati da controllare e il collegamento all'editor. Con dati calcolati prima di questa novità le due parti non compaiono.

- **Le regole sono le stesse in ogni paese e nella scheda.** Lo stato di un dato lo decide `datumState` in `web/facts.js`; `web/gaps.js` conta i siti e `web/charts.js` prepara i grafici, con funzioni pure. Un gestore legato al sito solo da una nostra deduzione vale «pubblicato, ma non basta».
- **Un'istantanea vecchia non produce lacune false.** Se nei dati manca il registro delle ricerche la pagina scrive solo «manca»; se le date di apertura o le centraline non sono state lette, quelle voci non compaiono.
- **Un riquadro non fa passare una parte per il tutto.** In un'installazione con `DC_MONITOR_BBOX` la pagina dice che riguarda solo i siti nel riquadro ed elenca i territori presenti. Per una Regione o un Comune tagliati scrive quanti siti si vedono su quanti mappati, per esempio «4 di 10», e avverte che stima e dati mancanti riguardano solo quelli. Il file Excel porta gli stessi due numeri. Quali siti restano fuori non si dice; se di alcuni non si conosce ancora il territorio, pagina e file avvertono che il totale può essere più alto. Un territorio senza siti nel riquadro non compare, e la pagina ricorda che può averne fuori.
- **Norme ed enti stanno in un pacchetto per paese**, `web/countries/XX.json`: `recipients` per chi ha i dati, `data` per ciascun dato, `registers` per i registri. Oggi ci sono quello italiano (`IT.json`) e quello francese (`FR.json`). Gli altri Stati dell'Unione usano `EU.json`, con le sole regole comuni; il resto del mondo usa `other.json`, senza riferimenti di legge. In entrambi i casi la pagina avverte che le norme nazionali mancano.
- **Il registro dei medi impianti di combustione** è segnato pubblico solo con l'indirizzo della pagina ufficiale. Senza prova è «non verificato», mai «assente». Al 25 dicembre 2026 abbiamo trovato due registri pubblici, entrambi parziali: Provincia di Ancona, e Basilicata per le installazioni con autorizzazione integrata ambientale. Il 26 dicembre 2026 se ne è aggiunto un terzo: la Città metropolitana di Torino pubblica in open data nome, indirizzo e data dei medi impianti con autorizzazione generale, senza potenza, combustibile e ore. Per le altre regioni con siti la pagina dice dove si è cercato senza trovarne uno da consultare.
- **Chi autorizza le emissioni cambia con la Regione.** Dove il pacchetto lo sa (`regions` in `recipients.authority`, con la pagina ufficiale e la data), la pagina lo dice nella riga dei generatori: di solito la Provincia o la Città metropolitana, in Toscana e Campania la Regione, in Emilia-Romagna Arpae.

Per aggiungere un paese c'è una [guida](nuovo-paese.md). I test controllano che ogni norma porti a un testo ufficiale. Le norme italiane ed europee dei pacchetti sono state lette il 25 dicembre 2026, quelle francesi il 26 dicembre 2026 su AIDA, il sito dell'ente pubblico Ineris: Légifrance non accetta la lettura automatica. Per la qualità dell'aria si cita il D.Lgs 229/2026, che dal 29 dicembre 2026 sostituisce il D.Lgs 155/2010.

### Pagina «Manifesto»

`web/manifesto.html` e `web/manifesto-en.html` (issue #128, #178 e #182) sono un testo generale, che chiunque può firmare e condividere con licenza CC BY 4.0. Ha sei parti: che cosa chiediamo; che cosa dice già la legge, con il collegamento a ogni articolo; le Regioni da cui prendere esempio; che cosa chiediamo a Stato, Regioni, Comuni e gestori; gli obiettivi di una comunità civica; i pulsanti per condividere. Gli obblighi di legge e le richieste stanno in parti diverse. I pulsanti per X, Facebook, LinkedIn e mail sono semplici collegamenti, senza script dei social network, e portano tutti lo stesso testo. Facebook non accetta un testo già scritto: mostra la scheda della pagina, che ha quel testo come descrizione (`og:description`). Il testo è fisso e la pagina non usa script. Quanti siti hanno potenza e consumo dichiarati si legge in «Cosa manca» e nel riquadro della mappa. Quando una norma cambia si aggiornano insieme le due pagine e la data di lettura.

I vecchi indirizzi `web/dati-aperti.html` e `web/open-data.html` restano come rimandi: le ancore dei segnali portano alla [pagina delle criticità](../algoritmi/criticita.md), tutto il resto al Manifesto. La guida a OpenStreetMap è in [Contribuire](../contribuire.md).

### Elenco dei siti

«Siti», nella barra in alto, apre l'elenco dei siti, che rende ogni sito raggiungibile anche quando il suo cerchio è coperto da uno più grande, da tastiera e con un lettore di schermo. Ogni riga mostra nome, operatore, emissioni stimate con la forbice ed etichetta di affidabilità; nome e operatore entrano solo come testo. Il clic o Invio su una riga centra la mappa sul sito e apre la scheda; alla chiusura il fuoco torna sulla riga o, su finestre sotto i 1100 pixel, dove elenco e scheda si aprono uno alla volta, sul pulsante «Siti».

- Ricerca per nome e operatore, senza distinzione fra maiuscole e accenti.
- Filtri per esito del satellite (solo se la verifica è stata eseguita), affidabilità della stima e tipo di mappatura. I filtri valgono anche per la mappa e per i conteggi della legenda, e a elenco chiuso il pulsante dice quanti siti si vedono, per esempio «Siti (12 su 72)».
- Ordinamento per emissioni stimate, potenza IT stimata o nome; i siti senza nome vanno in fondo.
- Sopra l'elenco: quanti siti sono mostrati sul totale e la loro somma, con la forbice calcolata da `web/sums.js` con la stessa regola di `pipeline/analysis.py` (vedi [Analisi dei risultati](calcolo.md#analisi-dei-risultati)); un test confronta i due calcoli. La pagina legge le ipotesi dal riepilogo, quindi la regola non è ricopiata con altri numeri. Senza filtri la somma è il totale dei siti mappati: quello nazionale comprende in più la potenza non attribuita.
- L'elenco mostra 50 righe alla volta, con il pulsante «Mostra altri».
- Ricerca, filtri e ordinamento stanno nell'indirizzo accanto al paese e al sito, per esempio `#paese=IT&stato=coerente&tipo=building&ordine=nome`. Valori non previsti si ignorano e la ricerca si tronca a 80 caratteri.

Controllato il 16 dicembre 2026 con Chromium senza interfaccia (Playwright) sui 71 siti italiani e su un file sintetico di 3000 siti: con 3000 siti una ricerca, un cambio di filtro o di ordinamento e una pagina in più richiedono circa 33 ms, ridisegno compreso.

### Lingue

La pagina è in italiano e in inglese. Il selettore sta nella barra in alto. La lingua si sceglie in quest'ordine: il parametro `?lang=it` o `?lang=en` nell'indirizzo, la scelta salvata nel browser, la lingua del browser (italiano se è quella preferita, altrimenti inglese). Il cambio non ricarica la pagina: aggiorna `<html lang>`, il formato dei numeri e delle date, i nomi dei paesi e le etichette della mappa.

I testi dell'interfaccia stanno in `web/i18n/it.json` e `web/i18n/en.json`, con le stesse chiavi, ed entrano nella pagina solo con `textContent`. La pipeline scrive in due lingue i testi che produce: accanto a `method_note` il riepilogo ha `method_note_en`; ogni fonte ha `name_en` e, dove serve, `license_en` e `attribution_en`; ogni motivo della verifica satellitare ha `reason_en` e la nota sulla generazione in loco ha `note_en`. L'italiano resta il campo principale. Con dati prodotti prima di questa modifica, la pagina inglese mostra il testo italiano dove manca quello inglese. La pagina di metodologia esiste come `metodologia.html` e `methodology.html`, collegate fra loro. README, manifesto e licenza dei dati hanno la versione inglese nei file `.en.md`, le pagine di `docs/` in `docs/en/`; fa fede la versione italiana finché la traduzione non è aggiornata.

I test controllano che i due dizionari abbiano le stesse chiavi e gli stessi segnaposto, che non contengano HTML, che ogni chiave usata dalle pagine esista, e che nessun testo, in nessuna delle due lingue, dica che il satellite conferma o misura le emissioni.

### Livello NO2 sulla mappa

Con «Aria della zona» (issue #177) la mappa mostra la media mensile della colonna troposferica di NO2 Sentinel-5P (issue #7). Si sceglie il mese. Nel riquadro restano in vista la scala in µmol/m² e la frase fissa: è l'aria della zona, prodotta da traffico, riscaldamento e industria, non sono le emissioni dei data center. Risoluzione e attribuzione Copernicus completa stanno in «Altri numeri, fonti e dati». Il livello sta sotto i cerchi dei siti, che restano cliccabili.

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
