# Contribuire

Non serve programmare. Il modo più utile è disegnare un data center su OpenStreetMap: entra qui al calcolo successivo e resta a disposizione di chiunque.

## Aggiungere un data center su OpenStreetMap

Servono un account gratuito e una decina di minuti.

1. [Crea un account](https://www.openstreetmap.org/user/new) su openstreetmap.org.
2. Cerca il luogo e premi **Modifica**: si apre l'editor nel browser. La prima volta propone una breve guida.
3. Se l'edificio è già disegnato, selezionalo. Altrimenti disegna il contorno del tetto sulle immagini aeree dell'editor.
4. Aggiungi l'etichetta. Per un edificio: `building=data_center`. Per il perimetro di un campus: `landuse=industrial` e `industrial=data_centre`. In entrambi i casi va bene anche `telecom=data_center`.
5. Aggiungi `building:levels`, cioè il numero di piani, e `name` e `operator` se li conosci. La stima moltiplica la superficie per i piani.
6. Se vedi un gruppo elettrogeno, disegnalo con `power=generator` e `generator:source`, per esempio `diesel` o `gas`.
7. Salva e scrivi che cosa hai fatto, per esempio «Aggiunto data center da immagini aeree».

Due regole: non copiare da Google Maps o da altre mappe protette, e non inventare. Il nome del gestore si scrive solo se è sul posto o in un documento pubblico. Le regole complete sono nel [wiki di OpenStreetMap](https://wiki.openstreetmap.org/wiki/Tag:telecom%3Ddata_center).

## Completare un sito già sulla mappa

La pagina [Cosa manca](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=it) elenca che cosa manca su OpenStreetMap per ogni sito, con il collegamento all'editor. Se il sito è solo un punto e l'edificio è già disegnato, controlla che sia davvero quello, sposta le etichette sull'edificio e togli il punto. Le voci completate spariscono con l'aggiornamento del mese dopo.

## Correggere un errore

- **Il posto non è un data center?** Togli l'etichetta su OpenStreetMap.
- **È ancora un cantiere?** Usa `building=construction` con `construction=data_center`.
- **L'errore è di questo sito?** [Segnalalo qui](https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml).

## Segnalare una fonte

Cerca un documento pubblico in cui il gestore dichiara la potenza IT installata, il consumo annuo o la data di apertura di un sito. Poi [segnalalo](https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml) con l'indirizzo e la frase esatta. Un dato entra nella stima solo dopo il controllo di una persona: le regole sono in [Potenze dichiarate](dati/potenze-dichiarate.md).

## Chiedere un dato

La pagina [Cosa manca](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=it) dice chi ha ogni dato e quale norma lo riguarda. Se chiedi un dato, racconta com'è andata: anche un rifiuto è un'informazione utile. Un ente che vuole pubblicare i propri dati può partire dal [registro open data](dati/registro.md).

La pagina non scrive alla Commissione europea. Si può farlo con il [regolamento (CE) 1049/2001](https://eur-lex.europa.eu/legal-content/IT/TXT/?uri=CELEX:32001R1049), senza spiegare il motivo. I dati dei singoli siti nella banca dati europea sono però riservati per il [regolamento delegato (UE) 2024/1364](https://eur-lex.europa.eu/legal-content/IT/TXT/?uri=CELEX:32024R1364): oggi sono pubblici solo i [totali per Stato](https://energy.ec.europa.eu/topics/energy-efficiency/energy-efficiency-targets-directive-and-rules/energy-efficiency-directive/energy-performance-data-centres_en).

Due richieste valgono per tutto il paese:

- **Alla Commissione europea:** pubblicare potenza e consumo per sito, o almeno per regione.
- **Al Ministero dell'ambiente:** raccogliere in un solo file nazionale i registri degli impianti di combustione.

Norme lette il 23 dicembre 2026.

## Com'è fatto un dato utile

- **Identità:** un codice stabile del sito, la posizione e il gestore.
- **Potenza IT installata:** in kW, con la data e il perimetro, cioè un edificio, una fase o tutto il campus.
- **Consumo annuo:** in kWh, letto al contatore, con il PUE.
- **Energia rinnovabile:** la quota e come è ottenuta.
- **Generatori:** potenza, combustibile e ore di funzionamento.
- **Formato:** un file CSV o JSON, con licenza aperta, a un indirizzo stabile, aggiornato ogni anno.

## Migliorare il codice

Il codice è aperto, con licenza MIT, [su GitHub](https://github.com/agent-engineering-studio/dc-monitor). Per provarlo parti dalla [guida](guida.md).
