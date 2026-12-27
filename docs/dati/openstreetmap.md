# OpenStreetMap

OpenStreetMap è una mappa del mondo scritta da volontari e libera da usare. Qui ci dice dove sono i data center e quanto sono grandi. È la base di tutto, ed è incompleta: un data center che nessuno ha disegnato non compare.

## In breve

- **Chi lo pubblica**: i contributori di OpenStreetMap. Il progetto legge i dati con Overpass, un servizio che risponde a interrogazioni sulla mappa.
- **Indirizzo**: https://www.openstreetmap.org/copyright (licenza) e https://overpass-api.de/api/interpreter (primo server interrogato).
- **Registrazione**: non serve per leggere. Serve un account per correggere la mappa.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento. I server Overpass pubblici sono pensati per un uso leggero.
- **Licenza**: ODbL 1.0, con attribuzione «© OpenStreetMap contributors».
- **Quanto spesso cambia**: la mappa viene modificata di continuo. Il worker e l'esecuzione pianificata la rileggono una volta al mese.
- **Letto il**: {{s:osm_timestamp|data}} (data dei dati OpenStreetMap dell'istantanea pubblicata).

## A che cosa serve qui

Dalla forma di ogni sito il progetto ricava una potenza IT stimata, cioè la potenza dei computer. Poi la ripartisce sul [totale nazionale](potenza-nazionale.md) e la moltiplica per l'intensità della rete ([Ember](ember.md), corretta con [ISPRA](ispra.md)). Il risultato è una stima delle emissioni, non una misura. Il contorno del sito serve anche al controllo [Copernicus](copernicus.md). Il passaggio completo è in [come funziona](../come-funziona.md).

Nell'istantanea pubblicata i siti dell'Italia sono {{s:sites|0}}: {{s:sites_by_kind.building|0}} edifici, {{s:sites_by_kind.campus|0}} campus e {{s:sites_by_kind.point|0}} punti.

## Come si ottiene

1. Installa il progetto, come spiega la [guida](../guida.md). Non serve alcuna chiave.
2. Esegui la lettura e la stima:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

3. La pipeline interroga Overpass e scrive `sites_IT.geojson`, `summary_IT.json` e `analysis_IT.json` nella cartella dei dati.

In alternativa si parte da un estratto del paese:

1. Scarica il file da Geofabrik, per esempio https://download.geofabrik.de/europe/italy-latest.osm.pbf.
2. Filtra i data center con il programma osmium:

        osmium tags-filter italy-latest.osm.pbf nwr/telecom=data_center,data_centre nwr/building=data_center,data_centre nwr/industrial=data_center,data_centre -o dc_IT.osm.pbf
        osmium export dc_IT.osm.pbf --geometry-types=point,polygon -a type,id -o dc_IT.geojson

3. Passa il file alla pipeline, con la data dell'estratto in `--osm-date`:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}} --osm-geojson dc_IT.geojson --osm-date AAAA-MM-GG

## Come lo usa il progetto

Il modulo è [pipeline/osm.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/osm.py).

- **Tag letti**: `telecom`, `building` e `industrial` uguali a `data_center` o `data_centre`. Del sito legge anche `name`, `operator` (o `owner`) e `building:levels`, i piani.
- **Geometrie**: un nodo è un punto. Un poligono con il tag `building` è un edificio, senza è un campus. L'area si calcola dal contorno, i fori si sottraggono. Una linea non chiusa si scarta.
- **Doppi conteggi**: un punto dentro un poligono si elimina. Un campus con edifici data center mappati lascia il posto agli edifici. Un edificio dentro un altro si elimina. Nell'istantanea pubblicata i punti eliminati sono {{s:dropped_duplicates.point_in_polygon|0}}.
- **Generatori e impianti**: la stessa interrogazione legge `power=generator` e `power=plant` entro {{c:ONSITE_MAX_DISTANCE_M|0}} m dai data center. Un impianto con almeno {{c:GRID_PLANT_MIN_MW|0}} MW dichiarati è annotato come centrale di rete accanto, non come generazione in loco.
- **Età dei dati**: una risposta con dati più vecchi di {{c:OVERPASS_MAX_AGE_DAYS|0}} giorni si rifiuta e si passa a un altro server. Se la data manca, si accetta con un avviso.
- **Risposte rifiutate**: Overpass può rispondere con successo anche quando fallisce. Il modulo controlla il contenuto, riprova e usa due server di riserva.

## Che cosa si scrive

Il worker può aggiungere il tag `operator` dove manca e il progetto ha un solo gestore citato con legame certo. Non sovrascrive tag, non tocca geometrie, non riscrive un oggetto già scritto. È **spento** finché mancano il token e la discussione con la comunità che il [codice di condotta sulle modifiche automatiche](https://wiki.openstreetmap.org/wiki/Automated_Edits_code_of_conduct) chiede prima di cominciare.

Per accenderlo, nel file `.env`: `DC_MONITOR_OSM_CLIENT_ID` e `DC_MONITOR_OSM_CLIENT_SECRET` dell'applicazione OAuth 2 registrata su openstreetmap.org, poi `make run` o `make mac-start`. Se il token manca, il comando mostra un indirizzo da aprire con l'account del bot, chiede il codice e scrive `DC_MONITOR_OSM_TOKEN` nel file `.env`; agli avvii successivi non chiede più nulla. `make osm-login` rifà l'autorizzazione. Per ultimo si aggiunge `DC_MONITOR_OSM_DISCUSSION`. `python -m pipeline.osm_bot --country IT` elenca che cosa cambierebbe.

## Se manca

Se nessun server Overpass risponde con dati validi, l'esecuzione si ferma con un errore e non scrive i siti nuovi. Resta ciò che c'era prima. Se Overpass risponde ma non trova data center, compare un avviso e la mappa del paese è vuota. Un identificativo OSM assente in un estratto lascia il sito senza collegamento alla mappa.

## Limiti

- La copertura è disomogenea. Con la calibrazione, la potenza dei siti mancanti finisce su quelli presenti. La pagina sui [siti noti](siti-noti.md) spiega come si cerca di saperlo.
- Un sito segnato come punto non ha dimensione: riceve una potenza ipotizzata.
- I generatori in OpenStreetMap sono pochi. La loro assenza non prova che non ci siano.
- L'estratto osmium filtrato come sopra non contiene generatori e impianti.
- La via Geofabrik è stata provata solo su un file sintetico, non su un estratto reale.
