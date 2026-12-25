# Le fonti dei dati

dc-monitor usa solo dati che si possono citare, e per ognuno dichiara licenza e data di lettura. Qui trovi a che cosa serve ciascuno. Ogni scheda spiega dove si prende, se serve registrarsi e che cosa succede se manca.

## Per fare la stima

- **[OpenStreetMap](openstreetmap.md):** dove sono i data center e quanto sono grandi. Nessuna chiave. Senza, il calcolo non parte.
- **[Ember](ember.md):** quanta CO₂ produce la rete elettrica per ogni kWh. Nessuna chiave.
- **[ISPRA](ispra.md):** come quel valore cambia fra le regioni italiane. Nessuna chiave: il file è già nel progetto.
- **[Potenza nazionale](potenza-nazionale.md):** la potenza totale dei data center italiani, che fissa la somma delle stime. Nessuna chiave: il valore è già nel progetto.
- **[Potenze dichiarate](potenze-dichiarate.md):** che cosa hanno detto gli operatori sui loro siti. Nessuna chiave: file già nel progetto.
- **[Confini e zone](confini.md):** in quale regione e in quale zona di mercato cade ogni sito. Nessuna chiave: file già nel progetto.

## Per controllarla

- **[Copernicus](copernicus.md):** le osservazioni dei satelliti Sentinel-2 e Sentinel-5P. Serve una **chiave gratuita**. Senza, la stima si fa lo stesso ma nessun sito viene verificato.
- **[Siti noti](siti-noti.md):** elenchi con cui si misura che cosa manca in OpenStreetMap e si tarano le soglie della verifica. Nessuna chiave.

## Per dare contesto

- **[ENTSO-E](entsoe.md):** le medie dell'intensità per zona di mercato. Non entrano nella stima. Quelle pubblicate sono già nel progetto; per ricalcolarle serve una **chiave gratuita**.
- **[Consumi dichiarati e ricerche fatte](dati-citati.md):** i consumi che i gestori hanno già pubblicato, e dove abbiamo cercato gli altri. Nessuna chiave: file già nel progetto.
- **[ARPA Lombardia](arpa-lombardia.md):** l'aria misurata al suolo dalla centralina più vicina. Nessuna chiave.
- **[Sfondo della mappa](sfondo-mappa.md):** strade, coste e nomi sotto i cerchi. Nessuna chiave.

## Come si combinano

    potenza di un sito = superficie × densità di potenza × calibrazione
                         (OpenStreetMap)  (ipotesi)        (potenza nazionale)

    CO₂ di un sito     = potenza × ore × carico × PUE × intensità della rete
                                         (ipotesi)      (Ember × ISPRA della regione)

Le ipotesi sono scelte dichiarate, non misure: densità di potenza {{s:assumptions.density_kw_m2.low}}, {{s:assumptions.density_kw_m2.central}} e {{s:assumptions.density_kw_m2.high}} kW per m² (basso, centrale, alto), fattore di carico {{s:assumptions.load_factor.low}}, {{s:assumptions.load_factor.central}} e {{s:assumptions.load_factor.high}}, PUE {{s:assumptions.pue.low}}, {{s:assumptions.pue.central}} e {{s:assumptions.pue.high}}. Il PUE è il rapporto fra tutta l'energia del sito e quella dei soli computer: dice quanto pesano raffreddamento e impianti.

## Date e licenze

I dati pubblicati oggi sono stati calcolati il {{s:generated_at|data}}, con OpenStreetMap del {{s:osm_timestamp|data}} e osservazioni Copernicus fino a {{s:verification.last_month|mese}}. Le attribuzioni richieste da ogni fonte sono nella [licenza dei dati](../licenza-dati.md).
