# Manifesto di dc-monitor

**Italiano** · [English](MANIFESTO.en.md)

**Rendere leggibile il costo elettrico dei data center: che cosa sappiamo, che cosa stimiamo e che cosa non possiamo ancora dire.**

dc-monitor è un progetto open source. Parte dall’Italia per costruire una mappa dei data center e stimare le emissioni associate all’elettricità che consumano, in base all’intensità della rete locale (*Scope 2 location-based*). La domanda di partenza è semplice: chi legge un numero può risalire alla fonte, capire che cosa rappresenta e rifare il calcolo?

## Gli impegni del progetto

1. **Distinguere potenza e consumo.** Per ogni dato indichiamo se riguarda la potenza IT installata, la capacità futura di un progetto o l’energia consumata in un periodo. Un edificio e il campus che lo contiene non si sommano; una potenza annunciata non è un consumo.
2. **Chiamare le stime con il loro nome.** Distinguiamo ciò che è misurato e dichiarato da ciò che è ricavato con un modello. Fonti, date, unità e ipotesi devono essere consultabili. Dove le ipotesi cambiano il risultato, mostriamo scenari e intervalli di sensibilità. Un dato mancante non diventa zero.
3. **Dire chi è rappresentato nei totali.** Negli aggregati per paese e anno indichiamo perimetro, numero di siti coperti, copertura disponibile e lacune. Il totale dei siti che hanno dichiarato i dati non è, da solo, il totale nazionale. Uno scenario annualizzato non è il consumo registrato in quell’anno.
4. **Usare il satellite per fare domande.** Un’immagine può far emergere un’incongruenza nella mappa; un’anomalia di NO₂ merita un approfondimento. Nessuna delle due misura le emissioni da elettricità né attribuisce l’anomalia a un operatore.
5. **Tenere il calcolo riproducibile e il giudizio umano.** Il motore di stima è deterministico. L’AI può proporre fonti o segnalare anomalie; una persona verifica prima che una proposta entri nei dati. Documentiamo anche le correzioni.
6. **Rendere i risultati riusabili.** L’obiettivo è pubblicare dati aggregati scaricabili, versionati e accompagnati da metodologia e attribuzione, nei limiti consentiti dalle licenze e dalla riservatezza.

## Il primo traguardo: Italia

Collaudare la pipeline con dati reali e pubblicare un primo rapporto riproducibile: una mappa, aggregati scaricabili, fonti, ipotesi e limiti di copertura. Il rapporto deve permettere di distinguere a colpo d’occhio misure, stime e informazioni mancanti. Fino al collaudo, i risultati del prototipo restano scenari esplorativi.

La [roadmap di progetto](https://github.com/agent-engineering-studio/dc-monitor/issues/15) tiene traccia del lavoro necessario per arrivarci.
