# La verifica dal satellite

Il satellite non vede la CO₂ di un data center: quella esce dalle centrali elettriche, altrove. Può però rispondere a due domande più semplici. C'è davvero un edificio? L'aria attorno è cambiata da quando ha aperto?

## Come si decide lo stato

{{svg:verifica}}

Le domande si fanno in quest'ordine, e la prima risposta «sì» decide. Oggi i siti sono: coerenti {{s:verification.by_status.coerente}}, sottostimati {{s:verification.by_status.sottostimato}}, smentiti {{s:verification.by_status.smentito}}, non verificabili {{s:verification.by_status.non verificabile}}. Sulla mappa si leggono «edificio visto», «NO₂ in aumento», «edificio non visto» e «non controllabile».

- **Coerente** vuol dire «nessuna contraddizione trovata». Non dice che il valore stimato sia giusto. Per averlo basta il controllo dell'edificio: per la maggior parte dei siti il confronto dell'aria non è possibile.
- **Smentito** azzera la stima, e la potenza del sito si divide fra gli altri.
- **Sottostimato** lascia la stima com'è e avvisa che può mancare una parte.

## Prima domanda: edificio o vegetazione?

Sentinel-2 fotografa il suolo a colori e nell'infrarosso. Le piante riflettono molto l'infrarosso e poco il rosso. L'indice NDVI misura questa differenza:

    NDVI = (infrarosso − rosso) / (infrarosso + rosso)

1. Per ogni mese si calcola la media dentro il contorno del sito, senza nubi, ombre e neve. Un mese conta solo se almeno il {{s:verification.rules.s2_min_valid_fraction|%}} dei pixel è pulito.
2. Si fa la media degli ultimi {{s:verification.rules.recent_months}} mesi, un anno intero, per non scambiare un campo appena arato per un edificio.
3. Da {{s:verification.rules.ndvi_vegetated|2}} in su è terreno vegetato. Fino a {{s:verification.rules.ndvi_built|2}} è costruito o suolo nudo. In mezzo non si decide. Se è mappato solo il terreno, il verde non basta a smentire: può essere il prato attorno agli edifici.

L'ultimo mese con vegetazione dice anche **quando** sono iniziati i lavori.

Il controllo non si fa per i punti, per le impronte sotto {{s:verification.rules.min_footprint_m2|0}} m² e con meno di {{s:verification.rules.min_months}} mesi utili.

## Seconda domanda: l'aria è cambiata?

Il biossido di azoto (NO₂) nasce dalle combustioni. Un data center alimentato dalla rete non ne produce quasi; uno con turbine o generatori sempre accesi sì. Sentinel-5P osserva l'NO₂ ogni giorno, ma i suoi pixel sono larghi alcuni chilometri.

1. Per ogni mese si divide il valore sul sito per quello dei dintorni, un riquadro di circa un grado di lato. Così il traffico della città vicina e la stagione pesano molto meno.
2. Si confronta la media di quel rapporto nei {{s:verification.rules.no2_before_months}} mesi prima dell'apertura con quella dei {{s:verification.rules.no2_after_months}} mesi dopo, saltando i primi {{s:verification.rules.no2_after_gap_months}} di avviamento.
3. Se il rapporto dopo l'apertura è almeno {{s:verification.rules.no2_increase|2}} volte quello di prima, il sito è segnalato.

L'apertura è la data documentata, se c'è. Altrimenti è l'inizio dei lavori visto da Sentinel-2.

Il confronto si fa solo da {{s:verification.rules.no2_min_it_mw}} MW stimati in su, con almeno {{s:verification.rules.min_months}} mesi utili prima e dopo. Un mese vale con almeno {{s:verification.rules.no2_min_days}} giorni osservati. Per questo i siti controllati sono pochi.

## Quanto sono affidabili le soglie

Sono state provate il 23 dicembre 2026 su siti dalla storia nota e su dodici luoghi che non sono data center.

- **Edificio:** 13 siti noti su 14 danno l'esito atteso. Nel quattordicesimo l'edificio è riconosciuto, ma non la data dei lavori: il terreno era già senza vegetazione. Nessuno dei quattro campi è risultato costruito. Parcheggi e capannoni invece risultano quasi tutti costruiti: il satellite vede la superficie, non che cosa c'è dentro.
- **NO₂:** su 9 siti il rapporto è cambiato fra −8% e +3%, senza superare la soglia. Per nessuno di loro risultano documentati generatori sempre accesi. Che il controllo riesca a vedere una combustione vera **non è ancora provato**.

## Nel codice

Regole in [verify.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/verify.py), classe `Rules` e funzioni `building_check`, `no2_check` e `status`. Richieste in [sentinel2.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/sentinel2.py) e [s5p.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/s5p.py). La prova delle soglie si ripete con `python -m scripts.calibrate_rules`.

## Limiti

- Un cantiere, un piazzale e un edificio finito si somigliano.
- Un pixel di Sentinel-5P comprende strade, case e industrie.
- «Non verificabile» è frequente, e non è un giudizio sul sito.
