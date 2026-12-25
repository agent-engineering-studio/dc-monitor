# Piano della pull request 2: pagina Lacune (#127)

Attua la sezione «Pull request 2» di `2026-12-25-dati-aperti-lacune-manifesto.md`. Ramo `lacune-127`, sopra quello della #131.

## Contratto

- `web/facts.js`: `datumState(p, datum, summary)` dà `known`, oppure `partial` (pubblicato, non basta), `closed` (pubblico, non riusabile), `notfound`, `unsearched`; `null` se l'istantanea non ha il registro delle ricerche. `siteFacts(p, country, summary)` aggiunge `states`.
- `web/gaps.js`: `DATA`, `shown(summary)`, `gaps(feats, summary)`, `available(feats, summary)`, `searchesFor(summary, datum, feats)`, `letters({pack, summary, feats, chosen, place, country, lang})`. Funzioni pure.
- `web/countries/XX.json`: `request` (apertura, titoli, chiusura), `recipients`, `data`, `registers`. Nessun segnaposto da riempire a mano.
- `source_searches.csv`: `scope` può essere anche il codice di una Regione (`IT-25`).

## Decisioni

- L'indirizzo resta a due livelli, Regione e Comune: i collegamenti già in giro funzionano. La Provincia non si aggiunge.
- Apertura e aria al suolo si contano solo se l'istantanea le ha lette: altrimenti la pagina tace invece di chiamarle mancanti.
- Con un filtro attivo gestori e Comuni hanno una copia ciascuno, scelta da un elenco: a un gestore non si mandano i siti di un altro, a un Comune quelli di un altro Comune.
- Un generatore a combustione segnato su OpenStreetMap vale «pubblicato, non basta»: mancano potenza termica, combustibile e ore.
- Le richieste sui nuovi siti da autorizzare passano al Manifesto (#128): non sono dati che mancano.
- D.Lgs 155/2010 sostituito dal D.Lgs 229/2026, in vigore dal 29 dicembre 2026.

## Compiti

1. Stati del dato in `facts.js`, ambito regionale nel registro delle ricerche.
2. Conteggi, dati disponibili e lettere in `gaps.js`; pacchetti dei paesi.
3. Pagina, testi nelle due lingue, stile; scheda del sito.
4. Documenti nelle due lingue, prova nel browser, revisione indipendente.
