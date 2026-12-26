# Dalla potenza alla CO₂

Nota la potenza dei computer, mancano tre passaggi: quanto lavorano, quanta energia serve al resto dell'edificio, e quanta CO₂ produce la rete per ogni kilowattora.

## La formula

    energia (MWh/anno)   = potenza IT (MW) × fattore di carico × PUE × 8760 ore
    emissioni (t/anno)   = energia (MWh) × intensità della rete (g/kWh) / 1000

- **Fattore di carico:** un data center non lavora sempre al massimo. Si suppone in media il {{s:assumptions.load_factor.central|%}} della potenza installata, con una forbice da {{s:assumptions.load_factor.low|%}} a {{s:assumptions.load_factor.high|%}}. I confronti con i dati pubblici sono nei [dettagli del calcolo](../riferimenti/calcolo.md#da-dove-viene-il-fattore-di-carico).
- **PUE:** tutta l'energia del sito divisa per quella dei soli computer. Si suppone {{s:assumptions.pue.central}}. Per esempio, un PUE di 1,5 vuol dire mezzo kilowattora in più, per raffreddamento e impianti, per ogni kilowattora dei computer. La forbice va da {{s:assumptions.pue.low}} a {{s:assumptions.pue.high}}. Se un operatore ha un dato idoneo con il suo PUE, si usa quello.
- **8760** sono le ore di un anno.

Se il gestore ha pubblicato il consumo annuo e una persona lo ha verificato, si usa quello al posto della prima riga, con una forbice di ±{{c:DECLARED.energy_range|%}}. Vedi [Consumi dichiarati e ricerche fatte](../dati/dati-citati.md).

## L'intensità della rete

Dice quanti grammi di CO₂ si emettono in media per ogni kilowattora. Il valore italiano di [Ember](../dati/ember.md) è {{s:carbon_intensity_g_kwh|2}} g/kWh. Le regioni però sono diverse, e i fattori di [ISPRA](../dati/ispra.md) dicono di quanto:

    intensità di un sito = valore nazionale Ember × (ISPRA della regione / ISPRA Italia)

In Lombardia il rapporto è {{s:carbon_intensity_regional.ratios.IT-25|3}}, quindi poco sotto la media. In Sardegna è {{s:carbon_intensity_regional.ratios.IT-88|2}}, in Trentino-Alto Adige {{s:carbon_intensity_regional.ratios.IT-32|2}}. Un sito fuori da ogni regione, e la potenza non attribuita, usano il valore nazionale.

## Perché tre valori

Ogni ipotesi ha un valore basso, uno centrale e uno alto. Il risultato basso le prende tutte basse, quello alto tutte alte. È una prova di quanto il risultato dipenda dalle ipotesi, non un margine statistico: non dice con quale probabilità il valore vero stia lì dentro.

**Per un sito** la forbice viene da densità, carico e PUE. Il numero di piani, la quota costruita dei campus e l'intensità della rete hanno invece un solo valore: l'incertezza vera è più ampia.

**Per il totale italiano** la potenza è un dato noto, e contano solo carico e PUE. Per questo la forbice del totale è più stretta di quella dei singoli siti.

**Per una parte dei siti**, come una regione, la forbice sta nel mezzo: la parte può valere di più solo se il resto d'Italia vale di meno, perché il totale non cambia.

## Il totale di oggi

- Elettricità: {{s:total_twh_y.central|2}} TWh all'anno, da {{s:total_twh_y.low|2}} a {{s:total_twh_y.high|2}}.
- Emissioni stimate: **{{s:total_mtco2_y.central|2}} milioni di tonnellate di CO₂ all'anno**, da {{s:total_mtco2_y.low|2}} a {{s:total_mtco2_y.high|2}}.

## Che cosa resta fuori

Il metodo si chiama *location-based*: guarda la rete del luogo, non i contratti. Chi compra energia rinnovabile certificata riceve lo stesso valore di chi non la compra. Restano fuori anche i generatori sul posto, l'acqua, la costruzione dell'edificio e la fabbricazione dei computer.

Accanto alla stima, la scheda di un sito mostra la media della sua [zona di mercato](../dati/entsoe.md). È un'informazione in più e non cambia il conto.

## Nel codice

Funzioni `energy_mwh`, `emissions_tco2`, `total_energy` e `total_emissions` in [estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py); intensità in [carbon.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/carbon.py).

## Limiti

- L'intensità è una media annua: di notte e d'inverno la rete è diversa.
- Carico e PUE sono ipotesi uguali per tutti, dove l'operatore non ha dichiarato il suo PUE.
