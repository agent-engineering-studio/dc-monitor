# Potenza IT nazionale

Quanta potenza di computer c'è in tutti i data center italiani? Il progetto usa un solo numero: {{s:national_it_mw_reference|0}} MW (megawatt) di potenza IT installata, dall'Osservatorio Data Center del Politecnico di Milano. La potenza IT è quella dei server, senza raffreddamento e impianti.

## In breve

- **Chi lo pubblica**: Osservatorio Data Center del Politecnico di Milano.
- **Indirizzo**: https://www.osservatori.net/
- **Registrazione**: il progetto non accede al sito in automatico. Il valore è copiato a mano.
- **Chiave**: nessuna.
- **Costo**: nessuno per usare il valore, che è già nel progetto. Non abbiamo verificato se il rapporto completo sia a pagamento.
- **Licenza**: nessuna licenza aperta dichiarata. È un solo valore, citato con la fonte.
- **Quanto spesso cambia**: il file tiene un valore per paese, con il suo anno. Per l'Italia è il 2025. Si aggiorna a mano.
- **Letto il**: 12 dicembre 2026.

## A che cosa serve qui

Serve a **calibrare** la stima, cioè a riportarla a un totale noto. Da [OpenStreetMap](openstreetmap.md) la sola geometria dà {{s:raw_it_mw_from_geometry|1}} MW. Per arrivare al totale nazionale le potenze si moltiplicano per un fattore, chiamato k, che oggi vale {{s:calibration_factor_k|2}}.

OpenStreetMap decide quindi solo come il totale si divide fra i siti. Un fattore così alto dice che qualcosa manca: siti non mappati, densità ipotizzate troppo basse, o entrambe le cose. Con i dati di oggi non si possono separare.

Le [potenze dichiarate](potenze-dichiarate.md) idonee si tolgono dal totale prima di ripartire il resto. Un massimo documentato riduce la stima di un sito che lo supererebbe, e la parte in eccesso resta «non attribuita», come quella dei siti non ancora in funzione: oggi {{s:unattributed_it_mw|1}} MW. Con l'intensità della rete ([Ember](ember.md) e [ISPRA](ispra.md)) si arriva a una stima di {{s:total_mtco2_y.central|2}} milioni di tonnellate di CO₂ all'anno, con forbice da {{s:total_mtco2_y.low|2}} a {{s:total_mtco2_y.high|2}}. Vedi [come funziona](../come-funziona.md).

## Come si ottiene

1. Il valore è in [data_reference/national_it_mw.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/national_it_mw.csv), con anno, tipo di valore, fonte e data di lettura.
2. Il caricamento iniziale dell'applicazione, il worker e l'esecuzione su più paesi leggono il file da soli:

        python -m pipeline.run_all --countries IT

3. Il comando per un solo paese invece non legge il file: il valore si passa a mano.

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}
        make pipeline COUNTRY=IT NATIONAL_MW={{s:national_it_mw_reference|cmd}}

4. In `summary_IT.json` compaiono `national_it_mw_reference` e `calibration_factor_k`.

## Come lo usa il progetto

I moduli sono [pipeline/national.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/national.py) e [pipeline/estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py).

- Campi del file: `country`, `it_mw`, `year`, `value_kind`, `source_title`, `source_url`, `read_at`, `note`, `source_title_en`.
- `value_kind` dice che cosa rappresenta il numero, per esempio potenza installata.
- Un valore senza una fonte che inizia con `https://` non si usa.
- Con la calibrazione la potenza totale è trattata come un dato: la forbice di energia ed emissioni totali viene dal fattore di carico e dal PUE (energia totale del sito divisa per quella dei computer).
- Se il valore passato a mano è diverso da quello del file, le fonti lo indicano come «fornito a mano».

## Se manca

- Senza valore la stima non è calibrata: si usa la sola geometria, e la forbice comprende anche l'incertezza sulla potenza.
- Questo succede anche con `python -m pipeline.run` o `make pipeline` senza il valore, pure se il file lo contiene.
- Nel file solo l'Italia ha un numero. Le righe degli altri paesi elencati dicono che non è stato trovato un dato affidabile.
- Senza calibrazione la stima può sbagliare nei due sensi. In Italia la sola geometria dà meno del totale noto; in Francia la forbice è così larga (da 1,49 a 23,84 TWh nella prova del 26 dicembre 2026) che contiene entrambi i consumi ufficiali, pur diversi fra loro.

## Consumi ufficiali accanto alla stima

Per alcuni paesi non c'è un totale di potenza, ma fonti ufficiali stimano quanta elettricità consumano i data center. Il file [data_reference/national_consumption.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/national_consumption.csv) raccoglie questi valori. Oggi c'è solo la Francia, con due fonti lette il 26 dicembre 2026 che non concordano:

- [SDES](https://www.statistiques.developpement-durable.gouv.fr/la-consommation-delectricite-des-centres-de-donnees-entre-2018-et-2023), servizio statistico del ministero dell'ambiente: da 4 a 6 TWh nel 2023, in Francia metropolitana. Licenza aperta, con fonte e data (pubblicazione del 16 ottobre 2025).
- [ADEME](https://librairie.ademe.fr/index.php?controller=attachment&id_attachment=8478), agenzia per la transizione ecologica: 8,16 TWh nel 2024 per 352 centri censiti. Con le sale server negli uffici la stessa fonte arriva a 10 TWh. Tutti i diritti riservati: si citano solo le cifre.

La mappa li mostra entrambi accanto alla stima di tutto il paese. Non entrano nel calcolo e non confermano la stima, perché anno e perimetro sono diversi. Non li si usa nemmeno per ricavare la potenza: si dovrebbe scegliere una fonte contro l'altra, e il risultato dipenderebbe dalle nostre ipotesi su carico e PUE.

Per la Francia non abbiamo trovato un totale nazionale di potenza. L'autorità delle comunicazioni, [Arcep](https://www.arcep.fr/cartes-et-donnees/nos-publications-chiffrees/impact-environnemental/enquete-annuelle-pour-un-numerique-soutenable-edition-2026.html), indica circa 600 MW nel 2024, ma solo per 23 operatori: non è il totale del paese. Riproduzione ammessa con fonte e data, senza uso commerciale; letto il 26 dicembre 2026.

## Limiti

- È un solo numero nazionale: non dice dove sia la potenza.
- La potenza dei siti assenti dalla mappa finisce su quelli presenti.
- La fonte indicata è l'indirizzo generale dell'Osservatorio: il file non contiene un documento preciso né la frase copiata.
- La [data dello scenario](potenze-dichiarate.md) è legata a questo numero: potenza installata a fine 2025.
