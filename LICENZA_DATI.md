# Licenza dei dati

**Italiano** · [English](LICENZA_DATI.en.md)

Il codice di dc-monitor è rilasciato sotto licenza MIT (file `LICENSE`). I dati che il progetto produce hanno una licenza diversa, perché derivano da fonti con licenze proprie.

## Dati prodotti

I file dei siti (`sites_XX.geojson`, il CSV e il pacchetto scaricabile) sono una base di dati derivata da OpenStreetMap. La Open Database License richiede che una base di dati derivata e resa pubblica sia rilasciata con la stessa licenza: questi file sono quindi pubblicati sotto **ODbL 1.0** (https://opendatacommons.org/licenses/odbl/1-0/). Si possono usare, modificare e ridistribuire, anche a fini commerciali, citando la fonte e mantenendo la licenza.

Fanno eccezione le medie per zona di mercato (`ci_zone` nei siti, `carbon_intensity_zones` nel riepilogo): derivano da dati ENTSO-E e Terna, non sono sotto ODbL e non stanno nel pacchetto ZIP.

Il riepilogo nazionale (`summary_XX.json`) è pubblicato con la stessa licenza, per semplicità e perché contiene conteggi derivati da OpenStreetMap.

Le mappe e le immagini prodotte dal sito sono opere prodotte ai sensi della ODbL: richiedono l'attribuzione «© OpenStreetMap contributors», sempre visibile sulla mappa.

## Fonti e attribuzioni richieste

- OpenStreetMap, ODbL 1.0: «© OpenStreetMap contributors», con link a https://www.openstreetmap.org/copyright.
- Ember, Yearly Electricity Data, letto dal dataset energia di Our World in Data, CC BY 4.0: citazione di Ember e di Our World in Data.
- Osservatorio Data Center del Politecnico di Milano: un solo valore, il totale nazionale di potenza IT, citato con la fonte.
- Elenco di riferimento per la copertura di OSM: Wikidata, CC0 1.0. PeeringDB non è usato: i suoi termini vietano di ripubblicarne i dati senza permesso.
- Confini delle regioni per gli aggregati dell'analisi: Natural Earth, Admin 1 1:10m, versione 5.1.2, pubblico dominio; attribuzione facoltativa «Made with Natural Earth».
- ARPA Lombardia, stazioni e misure orarie di qualità dell'aria (NO2), dal portale Open Data Regione Lombardia: CC0 1.0.
- Potenze, consumi, gestori e date di apertura dichiarati: singoli dati citati con la loro fonte, indicata sito per sito.
- Copernicus Sentinel-2 e Sentinel-5P, solo quando è eseguita la verifica satellitare: «Contiene dati Copernicus Sentinel modificati [anni]».
- Copernicus Land Monitoring Service, copertura del suolo 2020 e altezza degli edifici 2021 (Urban Atlas), solo quando è eseguita la verifica satellitare: accesso completo, aperto e gratuito, con attribuzione. «Unione europea, Copernicus Land Monitoring Service [anno], Agenzia europea dell'ambiente; elaborato da dc-monitor».
- Sfondo della mappa: tile vettoriali Protomaps derivati da OpenStreetMap (ODbL 1.0), estratti dalla build del 12 dicembre 2026; attribuzione «Protomaps © OpenStreetMap contributors».
- MapLibre GL JS, pmtiles e @protomaps/basemaps: BSD a tre clausole. Font Noto Sans: SIL Open Font License. Icone dello sfondo: derivate da tangrams/icons, MIT. Licenze e versioni in `web/vendor/*/LICENSE*` e `web/vendor/*/VERSIONE`.

Ogni esecuzione della pipeline scrive nel riepilogo e nel file dei siti le fonti effettivamente usate, con licenza e data di lettura. Il pacchetto scaricabile contiene un file `LICENZA.txt` con le stesse informazioni.

## Avvertenza

Queste valutazioni sono state scritte per il progetto e non sono un parere legale: prima di una pubblicazione con ampia diffusione vanno fatte verificare da chi ha competenza in materia.
