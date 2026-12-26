# ENTSO-E: intensità per zona di mercato

ENTSO-E è l'associazione dei gestori europei delle reti elettriche. Sulla sua piattaforma di trasparenza, Terna pubblica quanta elettricità si produce, fonte per fonte, in ogni zona di mercato italiana. Il progetto ne ricava la CO₂ (anidride carbonica) per kilowattora di ogni zona.

## In breve

- **Chi lo pubblica**: ENTSO-E Transparency Platform, con i dati di Terna.
- **Indirizzo**: https://transparency.entsoe.eu (programmi: https://web-api.tp.entsoe.eu/api)
- **Registrazione**: serve un account, e va chiesto a parte l'accesso per programmi. Vedi [chiavi](chiavi.md).
- **Chiave**: un token personale, nella variabile `ENTSOE_API_TOKEN`.
- **Costo**: nessun pagamento.
- **Licenza**: le condizioni d'uso consentono l'uso «for any purpose whatsoever» citando la fonte, ma chiedono il consenso del titolare se i suoi diritti sono a rischio. La produzione per fonte non è fra i dati riutilizzabili con licenza CC BY 4.0. Note: https://transparencyplatform.zendesk.com/hc/en-us/articles/40921911218961
- **Quanto spesso cambia**: la piattaforma riceve dati di continuo. Le medie pubblicate dal progetto sono annuali, oggi del {{s:carbon_intensity_zones.year|cmd}}.
- **Letto il**: 23 dicembre 2026.

## A che cosa serve qui

È un'informazione in più accanto alla stima. La scheda di ogni sito mostra l'intensità media della sua zona. La stima resta quella regionale di [Ember](ember.md) e [ISPRA](ispra.md).

Medie annue {{s:carbon_intensity_zones.year|cmd}} pubblicate, in g di CO₂ per kWh:

- NORD: {{s:carbon_intensity_zones.zones.NORD.mean_g_kwh|1}}
- CNOR (centro-nord): {{s:carbon_intensity_zones.zones.CNOR.mean_g_kwh|1}}
- CSUD (centro-sud): {{s:carbon_intensity_zones.zones.CSUD.mean_g_kwh|1}}
- SUD: {{s:carbon_intensity_zones.zones.SUD.mean_g_kwh|1}}
- CALA (Calabria): {{s:carbon_intensity_zones.zones.CALA.mean_g_kwh|1}}
- SICI (Sicilia): {{s:carbon_intensity_zones.zones.SICI.mean_g_kwh|1}}
- SARD (Sardegna): {{s:carbon_intensity_zones.zones.SARD.mean_g_kwh|1}}

Sono calcoli del progetto con i fattori per fonte di ISPRA. L'abbinamento fra regioni e zone è in [confini](confini.md).

**Che cosa è pubblico.** La media annua e le medie mensili di ogni zona. **Che cosa no.** Le serie orarie e i dati di produzione. Le medie non entrano nello ZIP con licenza ODbL.

## Come si ottiene

1. Per le medie già pubblicate non serve nulla: sono in [data_reference/zonal_IT_2025.json](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/zonal_IT_2025.json), e la pipeline le legge senza token.
2. Per ricalcolarle, ottieni il token con i passi di [chiavi](chiavi.md) e mettilo nell'ambiente.
3. Riscrivi il file di riferimento:

        python -m pipeline.zonal --year 2025

4. Per la **modalità personale**, imposta anche `DC_MONITOR_PERSONAL_DATA=1` ed esegui la pipeline per l'Italia. Il risultato, con i valori orari, va in `personal/zonal_IT.json`, nella cartella dei dati.

## Come lo usa il progetto

Il modulo è [pipeline/zonal.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/zonal.py).

- Legge il documento A75, produzione effettiva per tipo: una richiesta per zona, per un anno.
- Conta la produzione, non i consumi: il pompaggio è escluso.
- Ora per ora, moltiplica ogni fonte per il suo fattore e divide per la produzione totale. Idroelettrico, solare, eolico, geotermico, nucleare e accumuli contano zero emissioni dirette.
- La media annua è la media semplice delle ore, come per un consumo costante.
- **Curva A03**: il servizio non ripete un valore uguale al precedente. Il modulo lo ricostruisce, fino al punto successivo. Fino al 24 dicembre 2026 non lo faceva, e alcune medie pubblicate erano sbagliate.
- La modalità personale è per uso proprio. Non parte con `DC_MONITOR_PUBLIC_INSTANCE=1` o dentro GitHub Actions. Con la prima variabile l'applicazione non serve i dati personali.
- Una volta all'anno il worker, in modalità personale, scrive le medie come proposta. Le porta nel file di riferimento una persona.

## Se manca

- Senza token e senza modalità personale la stima è identica.
- Se manca il file delle medie, il riepilogo scrive che non sono pubblicate e le schede non le mostrano.
- Nella modalità personale, una zona che non si legge finisce fra gli errori; le altre restano.
- Con `python -m pipeline.zonal`, se anche una sola zona fallisce il file di riferimento non si scrive.

## Che cosa chiediamo

A Terna: pubblicare la produzione per fonte e per zona con una licenza aperta. A ENTSO-E: aggiungere la produzione per fonte ai dati riutilizzabili liberamente. Così chiunque potrebbe rifare il calcolo ora per ora.

## Limiti

- È l'intensità di ciò che la zona **produce**, non di ciò che consuma: scambi fra zone e import non contano.
- Il fattore dei rifiuti è prudente e sovrastima.
- Le note legali di Terna autorizzano la riproduzione solo per uso personale e non commerciale. Il sito è non commerciale ma pubblico: il maintainer pubblica solo aggregati, e li toglierà se Terna lo chiederà.
- La modalità personale può essere visibile a chi raggiunge il tuo computer dalla rete: non usarla su un server aperto.
