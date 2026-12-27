# La calibrazione

La somma delle potenze ricavate dalla mappa non torna con il totale nazionale. La calibrazione le corregge tutte insieme, perché la somma dia il valore noto.

## L'idea

Si conosce la potenza di tutti i data center italiani messi insieme: {{s:national_it_mw_reference|0}} MW. La mappa dice come dividerla. Se un sito, per superficie, vale il doppio di un altro, riceve il doppio della potenza.

    k = totale nazionale / somma delle potenze dalla geometria
    potenza calibrata = potenza dalla geometria × k

Oggi k vale **{{s:calibration_factor_k|2}}**. Più k è lontano da 1, più conviene essere prudenti: la mappa può essere incompleta, le densità ipotizzate troppo basse, o tutte e due le cose.

## Prima i valori dichiarati

Una [potenza dichiarata](../dati/potenze-dichiarate.md) dall'operatore, se ha i requisiti, prende il posto della stima e non si riscala mai. Si toglie dal totale, e solo il resto si divide fra gli altri siti.

    k = (totale nazionale − potenze dichiarate) / somma delle altre potenze dalla geometria

Se i valori dichiarati superassero da soli il totale nazionale, ci sarebbe un errore in una delle fonti: gli altri siti resterebbero alla stima geometrica e il riepilogo lo segnalerebbe. Oggi i siti con un dato di questo tipo sono {{s:declared_power.sites_used}}.

## Un tetto dove è documentato

I data center che mancano dalla mappa lasciano la loro potenza a quelli presenti. Un sito può quindi riceverne più di quanta possa ospitare. Se una fonte dice «fino a» un certo valore, e una persona ha verificato che vale per quel sito, quando la stima lo supererebbe quel valore diventa il limite alto della stima. I valori basso e centrale scendono nella stessa proporzione, perché un massimo dice quanto la potenza non supera, non quanta è.

È il caso dell'edificio Eni di Ferrera Erbognone. Nel calcolo del {{es:generated_at|data}} la calibrazione gli darebbe {{es:eni.calibration.calibrated_mw|1}} MW; con il massimo documentato il valore centrale scende a {{es:eni.it_mw.central|0}}, con forbice da {{es:eni.it_mw.low|0}} a {{es:eni.it_mw.high|0}} e affidabilità media.

Un obiettivo o un minimo annunciato non è un tetto. «Almeno 48 MW» non dice che non siano di più.

## La potenza non attribuita

Ciò che un tetto toglie non si sposta sugli altri siti: nessun dato dice dove sia. Resta nel totale nazionale come **potenza non attribuita**, oggi {{s:unattributed_it_mw|1}} MW. Non è potenza che sappiamo mancare: è la parte che non si può assegnare onestamente a nessuno.

## I siti non ancora in funzione

Il totale nazionale è quello di fine 2025. Un sito aperto dopo, o ancora in costruzione a quella data, non ne fa parte: resta sulla mappa, ma **fuori dalla stima**. Servono una fonte citata e l'approvazione di una persona, riga per riga, in [service_status.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/service_status.csv).

La potenza che la ripartizione gli avrebbe dato non passa agli altri siti: diventa potenza non attribuita. Così gli altri numeri non salgono senza un dato nuovo.

Se la fonte dice che una parte era già attiva, il sito resta nella stima. Se non lo dice, la scheda lo scrive.

## «E se fosse così?»

Per un sito molto incerto si può chiedere che cosa cambierebbe con un'altra potenza. È uno **scenario**: rifà il conto con gli stessi dati e cambia una sola ipotesi. La stima principale non lo legge mai. Ne è previsto uno, su Noviglio, descritto nell'[esempio](esempio.md): non si calcola quando il sito è fuori dalla stima.

## Senza totale nazionale

Per un paese di cui non si conosce la potenza totale, k vale 1: resta la sola geometria, che per l'Italia da sola darebbe un totale molto diverso da quello noto.

## Nel codice

Funzioni `estimate` e `allocate` in [estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py); regole dei valori dichiarati in [declared.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/declared.py); scenari in `SCENARIOS`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

Esiste anche un limite generale al fattore k per ogni sito, `max_site_factor`. È spento, perché nessun dato giustifica un valore.

## Limiti

- La somma nazionale è giusta quanto il dato da cui parte.
- La potenza di un singolo sito può essere molto lontana dal vero: il fattore k è lo stesso per tutti.
- Un data center nuovo sulla mappa toglie potenza agli altri, anche se nella realtà non è cambiato nulla.
