# Ember: intensità della rete

Ember è un centro studi che raccoglie i dati sull'elettricità nel mondo. Il dato che usiamo dice quanti grammi di CO₂ (anidride carbonica) escono in media per ogni kilowattora prodotto in un paese. È l'intensità carbonica della rete.

## In breve

- **Chi lo pubblica**: Ember (Yearly Electricity Data). Il progetto lo legge dal dataset energia di Our World in Data su GitHub.
- **Indirizzo**: https://github.com/owid/energy-data
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento, è un file pubblico.
- **Licenza**: CC BY 4.0, citando Ember e Our World in Data.
- **Quanto spesso cambia**: è un dato annuale. Il worker riscarica il file una volta all'anno, dal 1° ottobre.
- **Letto il**: la data del file scaricato, scritta nelle fonti a ogni esecuzione e mostrata nel piè di pagina della mappa.

## A che cosa serve qui

Un data center inquina soprattutto attraverso l'elettricità che consuma. Il progetto stima l'energia annua di ogni sito e la moltiplica per l'intensità della rete. Il risultato è una stima delle emissioni, non una misura.

Per l'Italia il valore nazionale usato nell'istantanea pubblicata è {{s:carbon_intensity_g_kwh|2}} g di CO₂ per kWh. È il dato dell'anno più recente presente nel file. Poi i [fattori ISPRA](ispra.md) lo correggono regione per regione. Il resto del calcolo è in [come funziona](../come-funziona.md), e la potenza viene da [OpenStreetMap](openstreetmap.md) e dal [totale nazionale](potenza-nazionale.md).

## Come si ottiene

1. Non serve registrarsi né avere chiavi.
2. Esegui la pipeline:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

3. Se il file non c'è ancora, la pipeline lo scarica da https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv
4. Il file resta in `cache/owid-energy-data.csv`, nella cartella dei risultati. Il valore usato finisce in `summary_IT.json`, nei campi `carbon_intensity_g_kwh` e `carbon_intensity_year`.

Per aggiornarlo a mano in un'installazione con il worker:

    make job KIND=ember

## Come lo usa il progetto

Il modulo è [pipeline/carbon.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/carbon.py).

- Il codice del paese a due lettere diventa quello a tre lettere (per l'Italia, `ITA`).
- Si leggono le colonne `iso_code`, `year` e `carbon_intensity_elec`.
- Fra le righe del paese con un valore si prende quella dell'anno più recente.
- Il valore è unico per tutto l'anno. È un calcolo «location-based», cioè basato sulla rete del luogo: non guarda i contratti di energia rinnovabile del singolo operatore.
- L'aggiornamento annuale scrive il file nuovo accanto al vecchio. Lo sostituisce solo se ha le colonne attese e almeno un valore.

## Se manca

- Se il file non è in cache e il download fallisce, l'esecuzione del paese si ferma con un errore. Non c'è un valore di ripiego.
- Se il file c'è ma non ha valori per quel paese, la pipeline non inventa: si ferma. Nell'esecuzione su più paesi quel paese risulta saltato.
- Se il file è già in cache, la pipeline non lo riscarica. Resta quello finché non lo aggiorna il lavoro annuale, o finché non lo cancelli.
- Se l'aggiornamento annuale fallisce, resta il file precedente.

## Limiti

- È una media annua nazionale. Non distingue le ore del giorno né le stagioni.
- Non dice quale elettricità arriva davvero a un sito.
- I paesi con reti molto diverse fra loro (Stati Uniti, Canada, Australia, Brasile, Cina, India, Russia) nell'esecuzione su più paesi si saltano: una media nazionale sarebbe fuorviante.
- Per le zone di mercato italiane vedi [ENTSO-E](entsoe.md): è un'informazione in più, la stima non la usa.
