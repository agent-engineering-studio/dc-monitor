# Consumi, gestori e aperture citati

Alcuni dati che su OpenStreetMap mancano sono già pubblici altrove: in una pagina del gestore, in un comunicato, in un giornale. Il progetto li raccoglie a mano, con la frase copiata alla lettera, e li mette accanto al sito.

## In breve

- **Chi lo pubblica**: i singoli gestori e i giornali. Il progetto li raccoglie in tre file.
- **Indirizzo**: [consumi](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/declared_energy.csv), [gestori e aperture](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/site_facts.csv), [ricerche fatte](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/source_searches.csv).
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento.
- **Licenza**: dati citati, ciascuno con la sua fonte.
- **Quanto spesso cambia**: quando una persona aggiunge o corregge una riga. I gestori pubblicano i consumi una volta all'anno, entro il 15 maggio.
- **Letto il**: 25 dicembre 2026.

## A che cosa serve qui

Serve a non chiamare «mancante» un dato che si può già leggere.

- **Consumo**: chi gestisce un centro dati con almeno 500 kW di potenza dei computer deve pubblicarne ogni anno i dati, per l'articolo 16 del D.L. 131/2024. Finora ne abbiamo trovato uno solo, quello del CINECA: a Casalecchio di Reno 17.631 MWh nel 2024. Prende il posto dell'energia calcolata, con una forbice di ±{{c:DECLARED.energy_range|%}}. Le emissioni restano una stima, perché dipendono dall'intensità della rete.
- **Gestore**: solo dove OpenStreetMap non ne ha uno.
- **Apertura**: il mese in cui il centro è entrato in funzione.
- **Ricerche fatte**: dove abbiamo cercato e che cosa abbiamo trovato. «Non trovato» non vuol dire che il dato non ci sia.

## Come si ottiene

1. Trova una fonte pubblica con indirizzo https. Gli elenchi commerciali non vanno bene.
2. Copia la frase alla lettera e annota la data di lettura.
3. Aggiungi la riga al file giusto con una pull request.

## Come lo usa il progetto

I moduli sono [pipeline/declared.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/declared.py), [pipeline/site_facts.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/site_facts.py) e [pipeline/searches.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/searches.py). Ogni sito riceve i campi `declared_energy`, `operator_cited` e `opening_cited`, descritti in [I file da scaricare](file.md).

Un consumo è **idoneo** solo se l'anno è quello dello scenario o il precedente, se copre lo stesso perimetro del sito e se una persona lo ha verificato. Allora sostituisce l'energia calcolata del sito; potenza e affidabilità non cambiano.

## Se manca

Il campo non c'è e la stima resta quella di sempre. Una riga di gestori, aperture o ricerche senza fonte o con un campo sbagliato ferma il calcolo. Un consumo incompleto resta escluso, con il motivo.

## Limiti

- Il punto del CINECA sulla mappa si chiama «Leonardo», che sta invece a Bologna. Il maintainer ha deciso che indica il centro di Casalecchio, dove è disegnato. Il dato non comprende una sala.
- Una fonte può parlare dell'intero campus, o di un edificio diverso da quello disegnato: per questo il consumo passa da una verifica.
- Il modo migliore di correggere un gestore mancante resta scriverlo su OpenStreetMap.
