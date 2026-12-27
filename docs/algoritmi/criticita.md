# Le criticità

La scheda di ogni sito elenca le sue **criticità**, e l'elenco dei siti si può filtrare per ciascuna. Non è una classifica di chi inquina di più: è un elenco di posti dove manca un dato o dove conviene guardare meglio.

## I cinque segnali

Sono in ordine di priorità: la scheda li elenca tutti così. Sulla mappa, con «Aria della zona», il colore dipende da uno solo: «aria già carica».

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

## Come colmare ciascun segnale

La pagina [Cosa manca](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=it) dice chi ha i dati. La guida [Contribuire](../contribuire.md) spiega come correggere la mappa e segnalare una fonte.

<a id="gap-sottostimato"></a>

### Sottostimato

Un data center alimentato dalla rete non produce NO₂ sul posto; gruppi elettrogeni e cogenerazione sì, e la stima non li conta. Per quel sito è quindi probabilmente troppo bassa, ma il segnale non dice di quanto.

- **Che cosa manca:** potenza termica, combustibile e ore di funzionamento degli impianti.
- **Chi lo ha:** l'autorità che autorizza le emissioni in aria ([D.Lgs 152/2006, art. 269](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2006-04-03;152~art269)). Per gli impianti da 1 a 50 MW termici ([direttiva (UE) 2015/2193](https://eur-lex.europa.eu/legal-content/IT/TXT/?uri=CELEX:32015L2193)) la legge prevede un registro pubblico ([D.Lgs 152/2006, art. 273-bis](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2006-04-03;152~art273bis)).
- **Che cosa puoi fare:** chiedere il registro, o disegnare i generatori che vedi.

<a id="gap-smentito"></a>

### Smentito

Può essere un errore della mappa, un progetto non ancora costruito o un edificio disegnato nel posto sbagliato. Il sito non riceve potenza nella stima.

- **Che cosa manca:** sapere se il sito esiste, è in costruzione o è solo un progetto.
- **Chi lo ha:** il Comune, con i titoli edilizi. Per i progetti più grandi, lo Stato o la Regione con la valutazione ambientale.
- **Che cosa puoi fare:** se conosci il posto, correggere OpenStreetMap.

<a id="gap-combustione"></a>

### Combustione senza verifica

Di solito manca la data di apertura: senza, non c'è un prima e un dopo da confrontare. Oppure il sito è aperto da troppo poco.

- **Che cosa manca:** la data di entrata in funzione e i dati dei generatori.
- **Chi lo ha:** il gestore, che deve già pubblicare la data se il sito ha almeno 500 kW di potenza IT, salvo le eccezioni qui sotto ([D.L. 131/2024, art. 16](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legge:2024-09-16;131~art16)). Per i generatori, l'autorità che li autorizza.
- **Che cosa puoi fare:** segnalare un documento pubblico con la data di apertura.

<a id="gap-aria"></a>

### Aria già carica

Riguarda la zona: traffico, industria e riscaldamento pesano molto di più. Conta perché un generatore che si accende lì si aggiunge a un'aria con meno margine.

- **Che cosa manca:** l'NO₂ al suolo, che il satellite non vede da solo, e quanto ne viene da ciascuna fonte.
- **Chi lo ha:** l'agenzia ambientale regionale o provinciale, con le centraline ([D.Lgs 229/2026](https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legislativo:2026-11-11;229), in vigore dal 29 dicembre 2026). Le fonti stanno negli inventari di ISPRA e delle Regioni.
- **Che cosa puoi fare:** confrontare la scheda con la centralina più vicina.

<a id="gap-cieco"></a>

### Punto cieco

È la lacuna più facile da colmare.

- **Che cosa manca:** il contorno dell'edificio e la potenza IT installata.
- **Chi lo ha:** il contorno si vede dalle immagini aeree. Potenza e superficie le deve pubblicare il gestore, da 500 kW in su, con le stesse eccezioni.
- **Che cosa puoi fare:** disegnare l'edificio su OpenStreetMap. Al calcolo successivo il satellite lo controlla, se è abbastanza grande.

L'obbligo di pubblicazione dei gestori viene dalla [direttiva (UE) 2023/1791](https://eur-lex.europa.eu/legal-content/IT/TXT/?uri=CELEX:32023L1791). Restano esclusi i dati coperti da segreto commerciale e i centri per la difesa e la protezione civile. Secondo le [indicazioni del Ministero](https://mase.gov.it/sites/default/files/Archivio_Energia/Efficienza_Energetica/faq_datacenter.pdf), i dati vanno sul sito del gestore.

I segnali non cambiano la stima. Norme lette il 23 e il 25 dicembre 2026.

## Nel codice

Funzioni `signals`, `air_mean` e `assess` in [criticality.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/criticality.py); soglie in `CRITICALITY`, in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py).

## Limiti

- L'assenza di segnali non è un certificato: vuol dire che nessuna di queste cinque condizioni è risultata vera con i dati disponibili.
- Pochi generatori sono disegnati su OpenStreetMap. La combustione può esserci e non risultare.
- Senza credenziali Copernicus il segnale dell'aria manca.
