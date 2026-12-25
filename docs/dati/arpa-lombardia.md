# ARPA Lombardia: l'aria al suolo

ARPA Lombardia è l'agenzia regionale per la protezione dell'ambiente. Le sue centraline misurano ogni ora l'aria che si respira. Per ogni sito il progetto cerca la centralina più vicina che misura l'NO₂ (biossido di azoto).

## In breve

- **Chi lo pubblica**: ARPA Lombardia, sul portale Open Data Regione Lombardia.
- **Indirizzo**: [stazioni](https://www.dati.lombardia.it/d/ib47-atvt) e [misure orarie dal 2018](https://www.dati.lombardia.it/d/g2hp-ar79).
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento.
- **Licenza**: CC0 1.0.
- **Quanto spesso cambia**: le misure arrivano ogni giorno; qui si usa la media di un anno intero.
- **Letto il**: a ogni calcolo; la data è nel riepilogo.

## A che cosa serve qui

Dice com'è l'aria della zona. **Non dice quanto emette il data center**: in quella misura ci sono traffico, riscaldamento e industrie. Per esempio a Ferrera Erbognone la centralina sta a 1,9 km dal sito, vicino a una raffineria e a una centrale elettrica: nel 2025 la media è di 14,4 µg/m³.

## Come si ottiene

Esegui la pipeline con la rete: legge da sola stazioni e medie, in due richieste. Con un file di OpenStreetMap già salvato non usa la rete e il campo manca.

## Come lo usa il progetto

Il modulo è [pipeline/air_stations.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/air_stations.py).

- Prende solo le stazioni attive che misurano l'NO₂.
- Associa a ogni sito la più vicina, se sta entro {{c:AIR_STATIONS.max_km|0}} km.
- Calcola la media solo con le ore che ARPA segna come valide, e la pubblica solo se sono almeno il {{c:AIR_STATIONS.min_valid|%}} dell'anno.

Il risultato è nel campo `air_station` del sito.

## Se manca

Il calcolo prosegue e la stima non cambia. Nel riepilogo `air_stations.performed` vale `false`.

## Limiti

- Per ora si legge solo la rete lombarda: le altre regioni pubblicano in modi diversi.
- Una centralina a qualche chilometro può stare accanto a una strada trafficata, e il sito no.
