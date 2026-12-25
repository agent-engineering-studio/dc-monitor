# Le criticità

La mappa può colorare i siti per **criticità**. Non è una classifica di chi inquina di più: è un elenco di posti dove manca un dato o dove conviene guardare meglio.

## I cinque segnali

Sono in ordine di priorità: il primo presente dà il colore al sito, la scheda li elenca tutti.

1. **Sottostimato.** L'NO₂ attorno al sito è aumentato dopo l'apertura: può esserci una combustione sul posto. Oggi: {{s:criticality.by_signal.sottostimato}}.
2. **Smentito.** Dove la mappa indica un data center c'è ancora terreno vegetato. Oggi: {{s:criticality.by_signal.smentito}}.
3. **Combustione senza verifica.** Sulla mappa ci sono generatori a combustione, oppure la potenza stimata arriva a {{s:criticality.thresholds.no2_min_it_mw}} MW, e nessun confronto dell'NO₂ è riuscito. Oggi: {{s:criticality.by_signal.combustione}}.
4. **Aria già carica.** L'aria della zona ha già molto NO₂, qualunque ne sia la causa. Oggi: {{s:criticality.by_signal.aria}}.
5. **Punto cieco.** Il satellite non può controllare il sito, perché è un punto senza dimensioni oppure è piccolo e con molta potenza stimata. Oggi: {{s:criticality.by_signal.cieco}}.

I siti senza alcun segnale sono {{s:criticality.none}}. Un sito può averne più di uno.

## Come si calcola l'aria già carica

Si divide il territorio in celle di {{c:CRITICALITY.air_cell_deg}} gradi, circa 11 × 8 km. Per la cella di ogni sito si fa la media dell'NO₂ di Sentinel-5P negli ultimi {{s:criticality.thresholds.air_months}} mesi interi. Servono almeno {{c:CRITICALITY.air_min_months}} mesi utili. Il segnale si accende da {{s:criticality.thresholds.air_loaded_umol_m2|0}} µmol/m².

Quella soglia non è una norma: è una scelta fatta guardando i siti italiani, per mettere in evidenza le zone con l'aria più carica. Dice com'è l'aria della zona, non quanto NO₂ produce il data center.

## Quando un sito piccolo è un punto cieco

Un punto lo è sempre. Un'impronta sotto {{s:verification.rules.min_footprint_m2|0}} m² lo è solo se la potenza stimata arriva a {{s:criticality.thresholds.blind_min_mw|0}} MW. Se invece il controllo manca per le nubi o per un servizio fermo, non è un punto cieco: la scheda ne riporta il motivo.

## Che cosa farne

Ogni segnale rimanda alla pagina [Dati aperti](https://agentengineering.it/dc-monitor/mappa/dati-aperti.html#criticita), che dice chi ha il dato mancante e come chiederlo. I segnali non cambiano la stima.

## Nel codice

Funzioni `signals`, `air_mean` e `assess` in [criticality.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/criticality.py); soglie in `CRITICALITY`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

## Limiti

- L'assenza di segnali non è un certificato: vuol dire che nessuna di queste cinque condizioni è risultata vera con i dati disponibili.
- Pochi generatori sono disegnati su OpenStreetMap. La combustione può esserci e non risultare.
- Senza credenziali Copernicus il segnale dell'aria manca.
