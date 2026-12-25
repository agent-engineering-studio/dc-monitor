# Dati recuperabili, lacune vere e manifesto

> Nota del 25 dicembre 2026: gestori e aperture sono poi entrati con la #132, in `pipeline/cited.py` e `calibration_sites.csv`. `site_facts.py` e `site_facts.csv`, nominati sotto, non esistono.

Data: 25 dicembre 2026. Base: `origin/main` a 5240826. Stato: approvato dal maintainer il 25 dicembre 2026; la parte sull'Excel per regione è stata chiesta nello stesso messaggio e i suoi dettagli sono proposte.

## Perché

La pagina Lacune segnala come mancanti dati che in parte sono già pubblici. Esempio: per Ferrera Erbognone dice «senza il nome del gestore», ma `declared_power.csv` cita già la fonte Eni. Chi legge deve poter distinguere ciò che esiste e si può usare da ciò che va chiesto, e sapere a chi. A livello di progetto serve un manifesto: perché aprire questi dati, quali, e che cosa può farne una community di civic hacking per uno scopo sociale.

## Obiettivi

1. Nessuna lacuna dichiarata senza aver detto se e dove si è cercato.
2. I dati pubblici riusabili entrano nel progetto con fonte, citazione, licenza o condizioni d'uso, data di lettura e approvazione di una persona.
3. Una sola richiesta. Il destinatario e la norma dipendono dal dato, non da una scheda scelta da chi legge.
4. Un file Excel per regione, con i siti e tutti i dati noti.
5. Un solo manifesto, in una pagina dedicata del sito, al posto di `MANIFESTO.md` e della pagina «Dati aperti».

## Fuori ambito

- Raccolta automatica dalle pagine dei gestori.
- Fonti con licenza assente o che vieta il riuso: si citano, non si importano (Terna Econnextion, mappe di terzi).
- Pacchetti di norme per paesi diversi dall'Italia. EU e `other` restano, adattati al nuovo formato.
- Invio delle richieste agli enti: la pagina prepara il testo, non spedisce.

## Che cosa non deve succedere

- Un dato d'aria al suolo presentato come emissione di un data center.
- «Non trovato» scritto come «non esiste».
- Un valore proposto da un modello che entra nella stima senza una persona.
- Tre testi che ripetono lo stesso manifesto.

## Strade considerate per il manifesto

- **A, scelta.** Una pagina Manifesto sostituisce «Dati aperti» e il manifesto della wiki; il resto di «Dati aperti» va dove serve. Più lavoro, un solo testo.
- B. Una pagina in più: meno lavoro, tre testi sovrapposti.
- C. Solo il manifesto della wiki, ampliato: rapido, ma lontano dalla mappa.

Decisi dal maintainer: strada A; pagina dedicata; territorio come filtro; richiesta unica; ordine dati, Lacune, Manifesto. Tutto il resto è una scelta di chi ha scritto questo documento.

## Fonti verificate il 25 dicembre 2026

- **Pubblicazioni obbligatorie dei gestori** (D.L. 131/2024, art. 16, da 500 kW IT). Le [FAQ del ministero](https://www.mase.gov.it/portale/documents/d/guest/faq_datacenter-pdf) dicono di pubblicarle «in apposita sezione del proprio sito internet».
- **[CINECA](https://cineca.amministrazionetrasparente.cineca.it/archiviofile/cineca/CINECA_Rendicontazione%20Direttiva%20EED%202023-1791.pdf)**, unica trovata finora, anno 2024. Casalecchio: 1.638 kW IT, 17.631.071 kWh, PUE 1,4309, in funzione da 01/1990; esclude la sala F. Tecnopolo di Bologna: 9.125 kW IT, 48.244.466 kWh, PUE 1,1981, da 07/2022; i dati energetici riguardano l'intero sito delle botti B5 e C2, condiviso con INFN.
- **[Centraline NO₂ di ARPA Lombardia](https://www.dati.lombardia.it/d/ib47-atvt)**, anagrafica, CC0 1.0: 87 stazioni attive; 31 siti lombardi su 32 ne hanno una entro 10 km, 7 entro 5 km. Le [misure](https://www.dati.lombardia.it/d/g2hp-ar79) sono anch'esse CC0: la centralina «Ferrera Erbognone ENI» dà una media NO₂ 2025 di 14,4 µg/m³ su 8.632 ore valide.
- **Schede VIA del ministero**: leggibili una per una; la ricerca libera è temporaneamente disabilitata.
- **Banca dati europea**: solo aggregati. **Terna**: richieste di connessione, nessuna licenza di riuso trovata. **Registri dei medi impianti**: nessun elenco nazionale trovato; Ancona e Basilicata già nel pacchetto IT.
- Non lette: pagine di Equinix (403) e di altri gestori, da cercare nella prima fase.

## Pull request 1: dati recuperabili

**Consumo dichiarato.** Nuovo `data_reference/declared_energy.csv`: `osm_id, year, energy_mwh, pue, perimeter, source_url, source_title, quote, read_at, scope_check, scope_note, scope_note_en`. Funzioni pure in `pipeline/declared.py`. Un consumo è idoneo se copre un anno intero, l'anno è quello dello scenario o il precedente, il perimetro è quello del sito OSM e `scope_check` è `verificato`. Prima si fa la ricerca: il calcolo si modifica solo se trova almeno un consumo idoneo, altrimenti il consumo si mostra con la fonte e basta. Se idoneo sostituisce l'energia calcolata del sito, con forbice ±10% (nuova ipotesi `DECLARED["energy_range"]`, che copre differenze di anno e perimetro). Le emissioni si ricalcolano dall'intensità di rete: restano una stima. La potenza non cambia per effetto del consumo. I totali sommano l'energia usata per ogni sito; la stessa regola vale in `estimate.py`, `analysis.py`, `zone.py` e `web/sums.js`. L'etichetta di affidabilità resta quella della potenza; accanto all'energia una nota dice «consumo dichiarato», con la fonte.

**Gestore da fonte citata.** Nuovo `data_reference/site_facts.csv`: `osm_id, field, value, source_url, source_title, quote, read_at`; `field` vale `operator` o `opening`. Il dato di OSM ha la precedenza. In uscita `operator` non cambia e si aggiunge `operator_cited: {value, source_url, read_at}`, perché ODbL e fonte restino distinguibili. Prima riga: Ferrera Erbognone, Eni. Le date di apertura e le identità già in `calibration_sites.csv` si riusano, esclusi gli elenchi commerciali (`source_kind=elenco`) finché non se ne verificano i termini.

**Condizioni d'uso.** Un singolo valore detto da un gestore in un documento pubblico si riporta come citazione, con fonte e testo alla lettera, come già si fa per Eni e Noviglio. Non si copiano documenti né elenchi interi. La pagina scrive «valore citato dalla fonte» al posto della licenza.

**Registro delle ricerche.** Nuovo `data_reference/source_searches.csv`: `country, scope, datum, status, url, checked_at, note_it, note_en`. `scope` è un id OSM o `*` per tutto il paese. `status`: `pubblico_non_riusabile` o `non_trovato`. Un dato usato si riconosce dai dati stessi. Un valore citato ma non idoneo (Eni: 30 MW è un massimo di progetto) ha lo stato «pubblicato, non basta per la stima», ricavato da `status` e `reason`: si mostra il valore e si chiede solo ciò che manca. Una coppia assente vale «non ancora cercato». `datum`: `power, energy, operator, generators, size, opening, ground_air, list`. Il registro arriva alla pagina dentro `summary_XX.json` (`source_searches`).

**Aria al suolo.** `pipeline/air_stations.py` legge l'anagrafica di ARPA Lombardia e scrive per ogni sito la stazione NO₂ attiva più vicina entro 10 km (`AIR_STATIONS["max_km"]`): nome, distanza, fonte. Si aggiunge la media dell'anno dello scenario, se le ore valide sono almeno il 75% (`AIR_STATIONS["min_valid"]`, ipotesi). Il testo dice sempre che è l'aria della zona. Se il servizio non risponde la pipeline va avanti e il campo manca.

**Primo passo: ciò che è già nel repository.** `calibration_sites.csv` cita, da fonti che non sono elenchi commerciali, la potenza di 8 siti: 6 non sono in `declared_power.csv` e la pagina li conta come lacune (Stack MIL01A 19 MW, Avalon 3 3,2 MW, Quadrivium 12 MW, Aruba IT4 30 MW su due edifici, Data Felix 1 MW). Cita anche il gestore di Melegnano (Vantage). Si riportano in `declared_power.csv` e `site_facts.csv` rileggendo le fonti; se siano idonei alla stima lo dicono le regole esistenti.

**Raccolta.** Ricerca manuale assistita delle pubblicazioni dell'articolo 16, partendo dai siti con stima più alta; ogni ricerca finisce nel registro, ogni valore nei CSV della pull request, che il maintainer approva.

**Dati CINECA: per ora non collegati.** `calibration_sites.csv` dice che l'edificio OSM `w149066780`, nel punto del Tecnopolo, contiene ECMWF, INFN-CNAF e la «Botte B4». La rendicontazione CINECA riguarda le botti B5 e C2. Non sono quindi lo stesso perimetro, per quanto se ne sa, e i due valori non si confrontano. Il punto `n10648561696` si chiama Leonardo ma sta a Casalecchio, sede dell'altro centro CINECA: va corretto su OpenStreetMap. Le righe entrano con `scope_check` vuoto, si mostrano come da verificare e non cambiano la stima.

I dati ricalcolati escono dopo, in una pull request di soli dati con `make site-pr`, prima della pull request 2. Con un'istantanea vecchia, senza i campi nuovi, la pagina non mostra gli stati della ricerca invece di dire «non ancora cercato».

## Pull request 2: pagina Lacune

La pagina si apre sul paese intero. Il territorio è un filtro facoltativo, con le funzioni di `web/territory.js` già usate dalla mappa; gli indirizzi `#IT/IT-25/018062` continuano a funzionare. Spariscono le schede Regione, Comune, Gestore e Stato.

1. **Già disponibile.** Per ogni dato: quanti siti ce l'hanno, fonte, licenza o condizioni, data di lettura.
2. **Manca davvero.** Una voce per dato: siti interessati, effetto sulla stima, stato (pubblicato ma non basta per la stima, pubblico ma non riusabile, non trovato, non ancora cercato), dove si è cercato, a chi chiederlo.
3. **La richiesta.** Si spuntano i dati. Il testo ha apertura e chiusura uguali per tutti; cambiano elenco dei dati, norma e destinatario. Se i dati scelti hanno destinatari diversi, la pagina mostra una copia per tipo di destinatario. Per i gestori, con un filtro attivo, una copia per gestore con i soli suoi siti; quelli senza gestore restano fuori e la pagina lo dice. Nessun segnaposto da riempire: con un filtro attivo il testo elenca i siti interessati (nome o indirizzo OSM, Comune), senza filtro dice «nel territorio di vostra competenza».

Destinatari in Italia: potenza, consumo → gestore; generatori (potenza termica, combustibile, ore: un generatore segnato su OpenStreetMap non basta) → autorità che autorizza le emissioni (Regione, Provincia autonoma o ente delegato, spesso la Provincia); aria al suolo → agenzia ambientale regionale o provinciale; superficie e data di apertura → Comune; elenco dei siti → Ministero dell'ambiente. Il gestore mancante non si chiede a un ente: si rimanda a OpenStreetMap o alla segnalazione di una fonte.

I pacchetti in `web/countries/` passano da `holders` a `data`: per ogni dato `recipient, why, laws, ask`; più `recipients` e un modello di richiesta. `gaps.js` conta gli stati e compone il testo con funzioni pure. Restano i controlli del satellite, in un blocco separato: non sono dati da chiedere. Resta il blocco «che cosa i dati permettono di dire». La scheda del sito sulla mappa usa gli stessi stati e `operator_cited`.

## Pull request 3: Manifesto

Pagine `web/manifesto.html` e `web/manifesto-en.html`, nel menu dopo Lacune. Contenuto, in quest'ordine: perché; obiettivo; che cosa chiediamo di aprire (potenza, consumo, generatori e ore d'uso, acqua, superficie, data di apertura, aria al suolo); come (file e licenza aperti, indirizzo stabile, identificativo del sito, aggiornamento annuale); i nostri impegni, dai sei di `MANIFESTO.md` senza i riferimenti al prototipo; che cosa può fare una community; a che punto siamo. L'ultimo punto conta dai dati pubblicati i siti con potenza installata e con consumo dichiarati e idonei, sul totale. I principi valgono in ogni paese; norme ed enti stanno in Lacune.

Dove va il resto di «Dati aperti»: fonti in `docs/dati/index.md`; segnali della mappa in `docs/algoritmi/criticita.md`; guida a OpenStreetMap in una nuova `docs/contribuire.md`; norme e richieste in Lacune. `dati-aperti.html` e `open-data.html` restano come rimandi brevi: `#criticita` alla wiki, il resto al Manifesto. `MANIFESTO.md` e la gemella diventano un rimando alla pagina; il menu della wiki porta lì. Si aggiornano collegamenti, README, `CLAUDE.md` e test.

## Pull request 4: Excel per regione

Dalla mappa e dalla pagina Lacune, scelta una regione, si scarica `dc-monitor_IT-25_Lombardia.xlsx`. Lo compone il server da `pipeline/export.py` e `scripts/build_pages.py` lo salva come file per ogni regione con almeno un sito, quindi funziona anche sul sito statico. Usa gli stessi dati della mappa: nessun calcolo a parte.

Fogli:

- **Leggimi**: regione, data dei dati, licenza ODbL, avviso che le emissioni sono stimate, significato di forbice e affidabilità.
- **Siti**: una riga per sito con tutti i dati noti: identità e gestore (con la fonte, se citato), Provincia e Comune, coordinate, superficie, piani, potenza, consumo ed emissioni con forbice e affidabilità, valori dichiarati, data di apertura, generatori, esiti del satellite, criticità, centralina più vicina con la media NO₂.
- **Fonti per dato**: sito, dato, valore, citazione, indirizzo, data di lettura.
- **Dati mancanti**: sito, dato, stato, a chi chiederlo.
- **Campi**: nome, unità e significato di ogni colonna, in italiano e in inglese.
- **Licenze**: fonti usate con licenza e attribuzione.

Una cella vuota vuol dire «non noto», mai zero. Restano fuori le medie per zona ENTSO-E, che non sono sotto ODbL. I testi di OpenStreetMap passano da `safe_cell`. Il file si scrive con `openpyxl`, dipendenza nuova.

## Vincoli

Quelli di `CLAUDE.md`: italiano e inglese insieme, test senza rete, decisioni in funzioni pure, ipotesi in `config.py` e `docs/riferimenti/calcolo.md`, nessuna risorsa esterna nelle pagine, testi da OSM solo come testo. Una issue e un ramo per pull request.

## Accettazione

- Ferrera Erbognone mostra Eni con la fonte e non compare fra i siti senza gestore.
- Un consumo non verificato non cambia nulla; uno idoneo, se la ricerca lo trova, cambia energia ed emissioni del sito e i totali.
- Ferrera mostra i 30 MW di Eni come massimo di progetto e chiede la potenza installata, non «la potenza».
- Ogni dato non usato mostra uno dei quattro stati; nessun testo dice «non esiste».
- Scegliendo potenza e generatori escono due testi, con destinatari e norme giusti e senza segnaposto.
- L'Excel della Lombardia ha tante righe quanti sono i siti della regione sulla mappa, con gli stessi valori, e non contiene `ci_zone`.
- I vecchi indirizzi portano alla pagina giusta; esiste un solo testo del manifesto.

## Lasciato a chi costruisce

Aspetto delle pagine nel sistema visivo esistente, nomi delle chiavi dei testi, struttura interna dei moduli.
