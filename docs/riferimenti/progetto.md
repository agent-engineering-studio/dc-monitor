# Licenze e controlli del codice

Con quali licenze escono codice e dati, come si segnala un errore e che cosa si controlla a ogni modifica.

## Licenze, metodologia e segnalazioni

Il codice è rilasciato sotto licenza MIT (`LICENSE`). I dati prodotti derivano da OpenStreetMap e sono rilasciati sotto ODbL 1.0: il dettaglio, con le attribuzioni richieste da ogni fonte, è in [Licenza dei dati](../licenza-dati.md). Quelle valutazioni non sono un parere legale.

Ogni esecuzione scrive nel riepilogo e nel file dei siti le fonti usate, con licenza e data di lettura, e la pagina le mostra nel piè di pagina. Le pagine `metodologia.html` e `methodology.html`, in italiano e in inglese, spiegano a un lettore non tecnico che cosa è stimato, con quali ipotesi, che cosa fa il satellite e quali sono i limiti. Il pacchetto `/api/countries/{paese}/download` contiene CSV, GeoJSON, riepilogo e `LICENZA.txt`; nel CSV le celle che inizierebbero con `=`, `+`, `-` o `@` sono precedute da un apostrofo, perché un foglio di calcolo non le esegua come formule.

Chi trova un errore lo segnala con il modulo `.github/ISSUE_TEMPLATE/segnalazione-dato.yml`, raggiungibile dalla pagina di metodologia. Il repository è pubblico: basta un account GitHub gratuito.

## Controlli automatici

A ogni push e pull request il flusso `.github/workflows/ci.yml` esegue:

- i test, senza rete, compresi quelli che bloccano le regressioni di sicurezza (`tests/test_security.py`): intestazioni HTTP, parametro paese vincolato a due lettere, codice paese validato nella query Overpass, nessuna scrittura di HTML nella pagina, nessuno script o stile da domini esterni;
- l'analisi statica con `ruff`, configurata in `pyproject.toml`, comprese le regole di sicurezza di bandit;
- la ricerca di vulnerabilità note nelle dipendenze con `pip-audit`;
- la ricerca di segreti in tutta la storia del repository con `gitleaks`, che nei log mostra il file e mai il segreto.

Le versioni delle dipendenze sono fissate in `requirements.txt` e Dependabot propone ogni settimana gli aggiornamenti di Python, delle azioni di GitHub e dell'immagine Docker.

**Non controllato in automatico:** la scansione dinamica dell'API. Il passo HawkScan è predisposto in `ci.yml` con la configurazione in `stackhawk.yml`, ma è spento perché manca la chiave. Per accenderlo servono un'applicazione StackHawk, i segreti di repository `HAWK_API_KEY` e `HAWK_APP_ID` e la variabile di repository `HAWKSCAN_ENABLED=true`. Non sono controllate in automatico nemmeno le chiamate reali a Overpass e Copernicus, né l'aspetto della pagina.
