# Aggiungere un paese

Il calcolo funziona già per qualunque paese mappato su OpenStreetMap. Questa pagina spiega che cosa aggiungere perché la stima abbia un confronto, le somme per regione e lettere con le norme giuste. L'esempio è la Francia, il primo paese aggiunto dopo l'Italia.

Ogni valore entra con fonte, licenza e data di lettura, e una persona lo approva nella pull request. Se una fonte non si trova, il campo resta vuoto e si scrive dove si è cercato: non trovato non vuol dire che non ci sia.

## 1. Provare il calcolo

    python -m pipeline.run --country FR --out /percorso/di/una/cartella/di/prova

Il comando legge OpenStreetMap e l'intensità della rete, uguale per tutti i siti del paese. Senza un totale nazionale la stima non è calibrata, e la pagina lo dice.

## 2. Cercare il totale nazionale di potenza

Va in `data_reference/national_it_mw.csv`. Prima di scriverlo, controlla tre cose:

- che riguardi **tutto il paese** e non solo alcuni operatori;
- che sia **potenza IT**, non potenza elettrica totale né richieste di allaccio;
- di che anno è.

Se manca, lascia vuoto `it_mw` e scrivi in `note` dove hai cercato, con la data in `read_at`. In Francia è andata così: la cifra trovata riguardava solo 23 operatori.

## 3. Cercare i consumi ufficiali

Va in `data_reference/national_consumption.csv`, con forbice, anno, perimetro, fonte, licenza e la frase copiata alla lettera. La mappa lo mostra accanto alla stima, ma il calcolo non lo legge. Non usarlo per ricavare la potenza: il risultato dipenderebbe dalle nostre ipotesi. Se le fonti non concordano aggiungile tutte, una riga ciascuna, come per la Francia. Se non ce n'è, non aggiungere righe.

## 4. Generare i confini delle regioni

    python -m pipeline.boundaries.genera ne_10m_admin_1_states_provinces.geojson FR

Il file di ingresso è descritto in [Confini delle regioni](../dati/confini.md). Controlla che i codici siano quelli ISO 3166-2, gli stessi scritti nei siti: Natural Earth a volte ne usa altri, e le correzioni stanno in `ISO_CODES` dentro `genera.py`. Aggiungi il paese ai test in `tests/test_boundaries.py`.

I siti sulla costa o sul confine possono cadere fuori dal contorno: l'analisi li conta come «non attribuito».

Se il paese ha territori lontani su un'altra rete elettrica, aggiungi il riquadro della parte principale a `MAINLAND` in `pipeline/config.py`: i siti fuori non entrano nella stima e il riepilogo dice quanti sono.

## 5. Intensità della rete per regione

È facoltativa. Serve una fonte ufficiale e riusabile, come quella di [ISPRA](../dati/ispra.md) per l'Italia. Senza, tutti i siti usano il valore nazionale e la pagina lo scrive. Per la Francia non l'abbiamo cercata.

## 6. Scrivere norme, enti e lettere

Il pacchetto è `web/countries/XX.json`. Copia `EU.json`, o `other.json` fuori dall'Unione, e poi:

- leggi ogni norma su una pagina ufficiale e scrivi la data in `checked_at`. Una norma che non hai potuto leggere non entra nella lettera;
- scrivi le spiegazioni in italiano e in inglese, le lettere nella lingua del paese (`lang`), e falle rileggere a chi la conosce;
- se una lettera va divisa per provincia, usa `"by": "province"`. Con `party` e `skipped` dai il nome locale, per esempio «Dipartimento»;
- aggiungi un registro in `registers` solo se hai la sua pagina ufficiale;
- aggiungi il codice a `PACKS` in `web/gaps.js` e i siti ufficiali del paese in `tests/test_gaps_page.py`.

## 7. Controllare e pubblicare

Esegui i test e guarda la mappa e la pagina «Lacune» nelle due lingue. Nella pull request elenca le fonti e tutto ciò che non hai potuto verificare.

Pubblicare il paese sul sito è una scelta separata: la prende chi mantiene il progetto, dopo aver guardato i dati.
