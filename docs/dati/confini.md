# Confini delle regioni e zone di mercato

Per sapere in quale regione sta un data center servono i confini. Per sapere in quale zona del mercato elettrico sta quella regione serve un secondo elenco. Sono due dati piccoli, già dentro il progetto.

## In breve

- **Chi lo pubblica**: Natural Earth per i confini. Il GME (Gestore dei Mercati Energetici) per le zone, con i codici di zona di ENTSO-E.
- **Indirizzo**: https://www.naturalearthdata.com/ e https://gme.mercatoelettrico.org/portals/0/Documents/it-IT/20231018_ME_Zone.pdf
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento.
- **Licenza**: Natural Earth è di pubblico dominio («Made with Natural Earth», attribuzione facoltativa). Per il documento del GME non abbiamo trovato una licenza indicata.
- **Quanto spesso cambia**: di rado. Il progetto usa Natural Earth versione 5.1.2 e il documento GME del 18 ottobre 2023.
- **Letto il**: confini il 16 dicembre 2026, zone il 23 dicembre 2026.

## A che cosa serve qui

- **Confini**: assegnano a ogni sito una regione. Da qui viene il fattore regionale di [ISPRA](ispra.md) e la somma delle stime per regione. Servono anche a ritagliare il riquadro delle immagini NO₂ di [Copernicus](copernicus.md).
- **Zone**: collegano ogni regione a una delle sette zone italiane, per mostrare la media di zona di [ENTSO-E](entsoe.md).

La posizione dei siti viene da [OpenStreetMap](openstreetmap.md). Il calcolo è spiegato in [come funziona](../come-funziona.md).

## Come si ottiene

1. I due file sono già nel repository: [pipeline/boundaries/regions_IT.geojson](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/boundaries/regions_IT.geojson) e [data_reference/zones_IT.csv](https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/zones_IT.csv). Per usarli non serve fare nulla.
2. Per rigenerare i confini, scarica il file «Admin 1» alla scala 1:10 milioni da https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_10m_admin_1_states_provinces.geojson
3. Estrai il paese:

        python -m pipeline.boundaries.genera ne_10m_admin_1_states_provinces.geojson IT

4. Le zone si aggiornano a mano: apri il documento del GME e l'elenco dei codici su https://transparencyplatform.zendesk.com/hc/en-us/articles/15885757676308, poi modifica il CSV.

## Come lo usa il progetto

I moduli sono [boundaries/genera.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/boundaries/genera.py), [analysis.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/analysis.py) e [zonal.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/zonal.py).

- Per la Francia il file `regions_FR.geojson` contiene 101 dipartimenti, raccolti in 18 regioni. Il comando corregge i codici che in Natural Earth non sono quelli ISO, come quelli della Corsica e dei territori d'oltremare.
- Per l'Italia il file contiene 110 province di Natural Earth, raccolte in 20 regioni con il codice internazionale (per esempio `IT-25`). Il nome della regione viene dalla libreria `pycountry`.
- Le coordinate sono arrotondate a 4 decimali, circa 10 metri.
- Un sito è nella regione se il punto centrale cade dentro il suo contorno.
- Il file delle zone ha quattro campi: `region_code`, `region`, `zone` ed `eic`, il codice della zona.
- Le zone sono: NORD, CNOR, CSUD, SUD, CALA, SICI e SARD. Toscana e Marche sono in CNOR; Lazio, Abruzzo, Campania e Umbria in CSUD; Molise, Puglia e Basilicata in SUD; le regioni del nord in NORD.
- Il documento del GME non elenca le regioni di CALA, SICI e SARD: l'abbinamento a Calabria, Sicilia e Sardegna è dedotto dal nome.

## Se manca

- Senza il file dei confini di un paese non c'è intensità regionale: tutti i siti usano la media nazionale, e non ci sono medie di zona. Negli aggregati i siti risultano non attribuiti a una regione. Il riquadro NO₂ si ricava dai siti.
- Un sito sulla costa o su un confine può cadere fuori da ogni regione: resta alla media nazionale.
- Se manca `zones_IT.csv` mentre c'è il file delle medie di zona, l'esecuzione per l'Italia si ferma con un errore.
- Oggi nel repository ci sono i confini di Italia e Francia.

## Limiti

- Alla scala 1:10 milioni costa e confini sono approssimati di alcune centinaia di metri.
- Un sito vicino a un confine può finire nella regione accanto.
- Le zone di mercato possono essere ridefinite: il file fotografa il documento del 2023.
