# ISPRA: fattori di emissione

ISPRA è l'Istituto Superiore per la Protezione e la Ricerca Ambientale. Ogni anno calcola quanta CO₂ (anidride carbonica) è legata all'elettricità in Italia. Usiamo due tabelle: una per regione e una per fonte di produzione, come gas o carbone.

## In breve

- **Chi lo pubblica**: ISPRA, «Settore elettrico: emissioni di CO2 e altri impatti», edizione 2026, Rapporti 430/2026.
- **Indirizzo**: https://emissioni.sina.isprambiente.it/wp-content/uploads/2026/07/R430-2026_emissioni-CO2-settore-elettrico.pdf
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento, è un documento pubblico.
- **Licenza**: «Riproduzione autorizzata citando la fonte».
- **Quanto spesso cambia**: un'edizione all'anno. I valori usati qui si riferiscono al 2024.
- **Letto il**: 23 dicembre 2026.

## A che cosa serve qui

**Fattori regionali.** La media nazionale di [Ember](ember.md) è uguale ovunque, ma le regioni sono diverse. Il progetto usa il cosiddetto metodo A: intensità nazionale Ember × fattore ISPRA della regione / fattore ISPRA dell'Italia.

Così il livello resta quello dell'anno più recente, e da ISPRA si prende solo la differenza fra regioni. Per la Lombardia la tabella dà 186,1 g di CO₂ per kWh, contro 192,6 per l'Italia: il rapporto è {{s:carbon_intensity_regional.ratios.IT-25|3}}. A Noviglio, nel calcolo del {{es:generated_at|data}}, l'intensità usata è {{es:noviglio.ci_g_kwh|1}} g/kWh.

**Fattori per fonte.** Servono solo per calcolare l'intensità per zona di mercato da [ENTSO-E](entsoe.md). Il carbone vale {{c:ZONAL.factors_g_kwh.B02|1}} g/kWh, il gas naturale {{c:ZONAL.factors_g_kwh.B04|1}}, i prodotti petroliferi {{c:ZONAL.factors_g_kwh.B06|1}}, la biomassa {{c:ZONAL.factors_g_kwh.B01|1}}.

## Come si ottiene

1. Apri il PDF all'indirizzo sopra. Non serve alcuna chiave.
2. I fattori regionali sono nella tabella 2.3, colonna «Consumi elettrici» con l'import ripartito, quella che ISPRA indica come più realistica. Il progetto li tiene già in [data_reference/regional_ci_IT.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/regional_ci_IT.csv).
3. I fattori per fonte sono nella tabella 1.8. Il progetto li tiene in [pipeline/config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).
4. Esegui la pipeline:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

5. In `summary_IT.json` il blocco `carbon_intensity_regional` riporta il metodo e i rapporti usati. Ogni sito ha l'intensità che gli spetta.

Quando esce una nuova edizione, una persona aggiorna a mano il file CSV e l'anno in `REGIONAL_CI`. Il worker controlla una volta all'anno se il file è indietro, ma non lo modifica.

## Come lo usa il progetto

Il modulo è [pipeline/carbon.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/carbon.py).

- Il file CSV ha tre campi: `region_code` (codice internazionale della regione, per esempio `IT-25`), `region` e `g_co2_kwh`.
- La riga `IT` è il riferimento nazionale.
- La regione di ogni sito si trova con i [confini](confini.md).
- Un sito fuori da ogni regione resta alla media nazionale Ember.
- La potenza che non si può assegnare a un sito usa la media nazionale.

## Se manca

- Se non c'è il file `regional_ci_IT.csv`, o mancano i confini delle regioni, tutti i siti usano la media nazionale. Il riepilogo lo segnala con `performed` uguale a falso.
- Oggi il file regionale esiste solo per l'Italia. Gli altri paesi usano sempre la media nazionale.

## Limiti

- ISPRA usa per gli scambi fra regioni un modello che chiama «concettuale semplificato».
- I valori cambiano molto da un anno all'altro: il Lazio è passato da 330,9 g/kWh nel 2023 a 174,2 nel 2024.
- Nelle regioni con molto idroelettrico il fattore è molto basso.
- È un valore annuo, non orario.
- Il rapporto è del 2024, il livello nazionale è dell'anno più recente di Ember: si assume che le differenze fra regioni restino simili.
