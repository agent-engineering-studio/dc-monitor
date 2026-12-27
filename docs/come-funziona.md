# Come funziona

Nessuno pubblica quanto inquina ogni data center italiano. dc-monitor lo ricava mettendo insieme dati pubblici diversi: ognuno porta un pezzo del conto.

{{svg:flusso}}

## Il percorso in cinque passi

1. **Trovare i siti.** [OpenStreetMap](dati/openstreetmap.md), la mappa libera fatta dai volontari, dice dove sono i data center e quanto è grande ogni edificio.
2. **Stimare la potenza.** La potenza dei singoli siti quasi mai è pubblica: [si ricava dalla superficie](algoritmi/potenza.md). Le stime [si riscalano](algoritmi/calibrazione.md) perché la somma dia il [totale nazionale](dati/potenza-nazionale.md) noto, {{s:national_it_mw_reference|0}} MW. Una [potenza dichiarata](dati/potenze-dichiarate.md) dall'operatore, se ha i requisiti, prende il posto della stima.
3. **Passare alla CO₂.** La potenza [diventa elettricità](algoritmi/emissioni.md) consumata in un anno, e l'elettricità diventa CO₂ con l'intensità della rete: il valore nazionale di [Ember](dati/ember.md), corretto regione per regione con i fattori di [ISPRA](dati/ispra.md).
4. **Controllare dal satellite.** [Copernicus](dati/copernicus.md) guarda se sul terreno c'è un edificio e se il biossido di azoto è aumentato dopo l'apertura. Le [regole](algoritmi/satellite.md) sono pubbliche.
5. **Far leggere a una persona.** Il programma prepara i dati e mostra che cosa è cambiato. Vanno sul sito solo dopo che una persona li ha letti e approvati.

## Le due colonne non si mescolano

La stima e la verifica restano separate. Il satellite non misura le tonnellate: guarda il terreno e l'aria, non le emissioni del data center. Può fare solo due cose:

- **azzerare** la stima di un sito, se l'edificio mappato è ancora un campo. La sua potenza si divide allora fra gli altri siti;
- **segnalare** una stima come incompleta, se l'aria fa pensare a una combustione sul posto.

Ogni sito riceve uno di quattro stati. Oggi sono: coerente {{s:verification.by_status.coerente}}, sottostimato {{s:verification.by_status.sottostimato}}, smentito {{s:verification.by_status.smentito}}, non verificabile {{s:verification.by_status.non verificabile}}. «Coerente» vuol dire che il satellite non ha trovato contraddizioni, non che il valore sia giusto. Spesso vuol dire anche che si è potuto controllare solo l'edificio: il confronto dell'aria è possibile per pochi siti grandi, con una data di apertura nota. Sulla mappa si leggono «edificio visto», «NO₂ in aumento», «edificio non visto» e «non controllabile».

## Quanto fidarsi di un numero

Le ipotesi del conto non sono misure, quindi ogni risultato ha tre valori: basso, centrale e alto. Il totale italiano è più solido dei singoli siti, perché parte da una potenza nazionale nota. Il valore di un singolo sito può essere molto lontano dal vero: per questo porta un'etichetta di affidabilità.

- **Alta:** potenza dichiarata dall'operatore e idonea.
- **Media:** ricavata da un edificio mappato.
- **Bassa:** ricavata dal solo terreno del campus.
- **Molto bassa:** il sito è un punto sulla mappa, senza dimensioni.

Una parte della potenza nazionale non si può assegnare a nessun sito: oggi {{s:unattributed_it_mw|1}} MW. Resta nel totale e viene dichiarata.

## Che cosa non è compreso

Sono contate solo le emissioni dell'elettricità presa dalla rete. Restano fuori i generatori sul posto, i contratti di energia rinnovabile dei singoli operatori, l'acqua, la costruzione degli edifici e la fabbricazione dei computer.

## Dove gira il calcolo

Il sito che stai leggendo non calcola nulla: mostra file già pronti. Il calcolo si fa su un computer con la versione completa, che si installa con la [guida](guida.md).

1. Un programma, il *worker*, legge ogni mese OpenStreetMap e Copernicus, ogni anno Ember, e scrive i risultati in una base di dati. Gli altri dati sono file che una persona aggiorna a mano.
2. Un comando confronta i risultati nuovi con quelli pubblicati. Se cambiano molto, si ferma e chiede a una persona di leggere le differenze.
3. I file approvati entrano nel progetto con una richiesta di modifica pubblica, che chiunque può vedere su GitHub.
4. Il sito si ricostruisce da quei file. Non contatta le fonti e non contiene chiavi.

Il conto delle emissioni non usa l'intelligenza artificiale. Un assistente come Claude può aiutare a leggere documenti e a proporre valori, ma una proposta entra nella stima solo se una persona controlla la fonte e la approva.

## Per continuare

- [Un sito passo per passo](algoritmi/esempio.md): il conto rifatto con la calcolatrice.
- [Le criticità](algoritmi/criticita.md) e [l'analisi](algoritmi/analisi.md): dove guardare meglio.
- [Tutte le fonti](dati/index.md), una scheda per ciascuna.
- [Le chiavi](dati/chiavi.md): quali servono e come averle.
- [La mappa](https://agentengineering.it/dc-monitor/?lang=it) con i risultati.
