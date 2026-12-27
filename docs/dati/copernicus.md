# Copernicus: Sentinel-2 e Sentinel-5P

Copernicus è il programma dell'Unione europea di osservazione della Terra. Sentinel-2 fotografa il suolo, e ci dice se dove la mappa indica un data center c'è vegetazione. Sentinel-5P osserva il biossido di azoto (NO₂) nell'aria. Il satellite non vede le emissioni di un data center alimentato dalla rete: può smentire una stima o segnalarla come incompleta.

![Logo di Copernicus](../immagini/copernicus.png)

Il marchio Copernicus appartiene all'Unione europea e la Commissione europea gestisce il programma. Lo mostriamo per indicare da dove vengono i dati, secondo la [licenza d'uso dei marchi](https://eu-space.europa.eu/copyright-and-licences), letta il 27 dicembre 2026. dc-monitor è un progetto indipendente: l'Unione europea non lo ha approvato né certificato. La licenza MIT del codice e la ODbL dei dati non comprendono il logo.

## In breve

- **Chi lo pubblica**: Copernicus Data Space Ecosystem.
- **Indirizzo**: https://dataspace.copernicus.eu/
- **Registrazione**: serve un account, vedi [chiavi](chiavi.md).
- **Chiave**: identificativo e segreto di un client, nelle variabili `CDSE_CLIENT_ID` e `CDSE_CLIENT_SECRET`.
- **Costo**: la quota gratuita è di 10.000 unità di elaborazione e 10.000 richieste al mese, con 300 al minuto (letta il 22 dicembre 2026 su https://documentation.dataspace.copernicus.eu/Quotas.html). L'unità di elaborazione è la misura di consumo del servizio.
- **Licenza**: dati aperti e gratuiti, termini su https://dataspace.copernicus.eu/terms-and-conditions. Attribuzione: «Contains modified Copernicus Sentinel data [Year]».
- **Quanto spesso cambia**: arrivano osservazioni di continuo. Qui si usano serie mensili.
- **Letto il**: nelle fonti di ogni esecuzione. Nell'istantanea pubblicata l'ultimo mese osservato è {{s:verification.last_month|mese}}.

## A che cosa serve qui

- **Sentinel-2** legge l'NDVI, un indice di vegetazione, dentro il contorno preso da [OpenStreetMap](openstreetmap.md). Sopra {{s:verification.rules.ndvi_vegetated|2}} è terreno vegetato e la stima del sito si azzera, salvo che sia mappato solo il terreno: lì il verde non prova nulla. Sotto {{s:verification.rules.ndvi_built|2}} è costruito o suolo nudo.
- **Sentinel-5P** confronta l'NO₂ sul sito con quello dei dintorni, prima e dopo l'apertura. Un aumento segnala una possibile combustione in loco. Vale solo da {{s:verification.rules.no2_min_it_mw|0}} MW stimati.

Gli stati sono coerente, sottostimato, smentito e non verificabile. Nell'istantanea: {{s:verification.by_status.coerente|0}} coerenti, {{s:verification.by_status.non verificabile|0}} non verificabili, {{s:verification.by_status.sottostimato|0}} sottostimati, {{s:verification.by_status.smentito|0}} smentiti. Vedi [come funziona](../come-funziona.md). Sulla mappa si leggono «edificio visto», «NO₂ in aumento», «edificio non visto» e «non controllabile».

## Come si ottiene

1. Registrati e crea il client OAuth (un accesso per programmi), con i passi di [chiavi](chiavi.md).
2. Metti le due variabili nell'ambiente.
3. Esegui la verifica, con il livello NO₂ della mappa:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}} --verify --verify-from 2018-07-01 --verify-to AAAA-MM-01 --no2-layer

4. Escono `observations_IT.json` (grafici), `verification_IT.json` (pacchetto dei risultati), `no2_IT.json` e un'immagine PNG per mese in `no2/`.

**Senza credenziali** si può usare un pacchetto scritto da chi le ha, con `--verify` e `--verification-bundle`, oppure con `DC_MONITOR_VERIFICATION_URL` (solo indirizzi https). Il progetto oggi non pubblica alcun pacchetto: va chiesto a chi esegue la verifica.

    python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}} --verify --verification-bundle verification_IT.json

## Come lo usa il progetto

I moduli sono [sentinel2.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/sentinel2.py), [s5p.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/s5p.py), [verify.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/verify.py), [no2_layer.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/no2_layer.py) e [verification_bundle.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/verification_bundle.py).

- **Statistical API** (restituisce numeri): NDVI mensile di Sentinel-2, senza nubi, ombre e neve. NO₂ giornaliero di Sentinel-5P, con qualità minima 75, da cui si calcola la media del mese.
- **Process API** (restituisce immagini): un PNG al mese sul paese, e due immagini Sentinel-2 per i siti con lavori visti dal satellite. Il browser non parla mai con Copernicus.
- **Unità di elaborazione**: la verifica pubblicata ha fatto {{s:verification.cdse_usage.requests|0}} richieste e speso {{s:verification.cdse_usage.processing_units|0}} unità. Il livello NO₂ ne ha spese {{s:no2_layer.cdse_usage.processing_units|0}}.
- **Registro dei mesi**: si conserva quali mesi sono già stati chiesti, su file o in PostGIS. Si chiedono solo quelli mancanti, e si rileggono i recenti (finestra di {{c:VERIFY_UPDATE.refresh_months|0}} mesi) se letti in un mese precedente.
- **Pacchetto**: porta osservazioni, non verdetti. Ha un'impronta SHA-256 che rileva un file rovinato, non una falsificazione.
- **Aria**: la media di NO₂ attorno al sito dà il colore ai cerchi della mappa quando si sceglie «Aria della zona», e si legge nella scheda di ogni sito.

## Se manca

- Senza `--verify` la stima si fa lo stesso, senza stati di verifica.
- Con `--verify`, senza credenziali né pacchetto, il comando si ferma con un errore. L'esecuzione mensile pianificata invece salta la verifica e lo scrive nel registro.
- Se Sentinel-2 non risponde per un sito, il controllo dell'edificio risulta non verificabile, con il motivo. Se non risponde Sentinel-5P, manca il confronto dell'aria: il sito può restare «coerente» per il solo edificio, e la scheda lo dice.
- Con il solo pacchetto il segnale «aria già carica» manca.
- Senza credenziali non si scrivono immagini NO₂.

## Limiti

- L'NDVI non distingue un data center da un capannone o da un cantiere.
- Un pixel NO₂ copre circa 3,5 × 5,5 km: comprende traffico e industrie.
- La soglia NO₂ è un'ipotesi: nessun caso di combustione in loco l'ha messa alla prova.
