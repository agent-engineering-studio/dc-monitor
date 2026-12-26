"""Registro open data (issue #113): per ogni regione i dati già noti e un file che un ente può completare e pubblicare.

Funzioni pure sui dati già pubblicati, chiamate da `pipeline/publish.py`: i file entrano nell'istantanea e si aggiornano con
la mappa. Colonne, significati e fonti sono quelli del file Excel (`workbook.py`), senza medie ENTSO-E.

- `sites.csv`, `sites.geojson`, `sources.csv`, `missing.csv`: dati nostri, ODbL 1.0 perché derivano da OpenStreetMap;
- `template.csv`: una riga per sito; sono già scritte solo le colonne che servono a riconoscerlo, il resto è vuoto.
  Ciò che sappiamo da altre fonti sta in `sites.csv`: qui l'ente lo ripubblicherebbe come dato suo;
- `fields.csv`: che cosa vuol dire ogni colonna; `catalog.ttl`: la descrizione per i cataloghi, profilo DCAT-AP_IT.
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

from . import export, workbook

# Paesi con il registro: istruzioni, licenze e profilo del catalogo sono quelli italiani, un altro paese ha bisogno dei suoi.
COUNTRIES = ("IT",)
FILES = ("README.md", "sites.csv", "sites.geojson", "sources.csv", "missing.csv", "template.csv", "fields.csv", "catalog.ttl")
SITE = "https://agentengineering.it/dc-monitor/"
BASE = SITE + "mappa/opendata/"
MEDIA = {"CSV": "text/csv", "GEOJSON": "application/geo+json"}

# Colonne del file da completare: codice, unità o formato, significato in italiano e in inglese. Le prime cinque sono
# già scritte. Le voci sono quelle della scheda nel modello Word (scripts/request_template.py).
TEMPLATE = [
    ("site_id", "", "Codice del sito su OpenStreetMap: n, w o r e il numero. Non cambiarlo: collega le righe negli anni.",
     "Site code on OpenStreetMap: n, w or r and the number. Do not change it: it links the rows across years."),
    ("osm_url", "", "Pagina del sito su OpenStreetMap, per riconoscerlo.", "Page of the site on OpenStreetMap, to recognise it."),
    ("municipality_code", "", "Codice del Comune: in Italia quello ISTAT, sei cifre.",
     "Municipality code: in Italy the ISTAT one, six digits."),
    ("municipality", "", "Comune.", "Municipality."),
    ("name", "", "Nome del data center. Da controllare.", "Name of the data center. To be checked."),
    ("operator", "", "Chi gestisce il data center.", "Who runs the data center."),
    ("address", "", "Via e numero civico.", "Street and number."),
    ("reference_year", "AAAA", "Anno a cui si riferiscono i dati della riga.", "Year the data in the row refer to."),
    ("installed_it_power_kw", "kW", "Potenza installata dei computer, non quella dell'intero edificio.",
     "Installed power of the computers, not of the whole building."),
    ("electricity_kwh", "kWh", "Elettricità consumata nell'anno da tutto il data center.",
     "Electricity used in the year by the whole data center."),
    ("pue", "", "Energia totale divisa per energia dei computer: da 1 in su.", "Total energy divided by computer energy: 1 or more."),
    ("water_m3", "m³", "Acqua consumata nell'anno.", "Water used in the year."),
    ("generators_thermal_mw", "MW", "Potenza termica totale dei generatori a combustione, compresi quelli di emergenza.",
     "Total thermal power of the combustion generators, emergency ones included."),
    ("generators_fuel", "", "Combustibile dei generatori, per esempio gasolio.", "Fuel of the generators, for example diesel."),
    ("generators_hours", "ore", "Ore di funzionamento dei generatori nell'anno.", "Running hours of the generators in the year."),
    ("floor_area_m2", "m²", "Superficie dell'edificio.", "Floor area of the building."),
    ("opening_date", "AAAA-MM-GG", "Data di entrata in funzione.", "Date of entry into operation."),
    ("source", "", "Documento o indirizzo internet da cui vengono i dati della riga.",
     "Document or web address the data in the row come from."),
]

# Il codice del sito ha lo stesso nome in tutti i file, così si possono unire.
SITE_COLUMNS = ["site_id" if c[0] == "id" else c[0] for c in workbook.COLUMNS]

_SITE = {"site_id": ("Codice del sito, lo stesso di sites.csv.", "Site code, the same as in sites.csv."),
         "name": ("Nome del data center.", "Name of the data center.")}
# Colonne dei due elenchi, nell'ordine delle righe di workbook.source_rows e missing_rows, con il loro significato.
LISTS = {
    "sources.csv": {
        **_SITE,
        "datum": ("Il dato a cui si riferisce la fonte.", "The figure the source refers to."),
        "value": ("Il valore scritto nella fonte.", "The value written in the source."),
        "quote": ("La frase della fonte, alla lettera.", "The sentence in the source, word for word."),
        "source_title": ("Titolo della fonte.", "Title of the source."),
        "source_url": ("Indirizzo della fonte.", "Address of the source."),
        "published_date": ("Data di pubblicazione della fonte.", "Date the source was published."),
        "read_at": ("Data in cui l'abbiamo letta.", "Date we read it."),
        "note": ("Limiti e precisazioni.", "Limits and remarks.")},
    "missing.csv": {
        **_SITE,
        "datum": ("Il dato che manca.", "The missing figure."),
        "search_state": ("A che punto è la ricerca del dato.", "Where the search for the figure stands."),
        "ask": ("A chi chiederlo.", "Whom to ask."),
        "search_note": ("Dove si è cercato e che cosa si è trovato.", "Where we looked and what we found."),
        "search_url": ("Indirizzo della pagina letta.", "Address of the page we read."),
        "checked_at": ("Data della ricerca.", "Date of the search.")},
}


def _csv(head: list[str], rows: list[list]) -> bytes:
    """CSV in UTF-8, virgola come separatore e punto decimale; vuoto vuol dire «non noto»."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(head)
    for row in rows:
        w.writerow(["" if x is None else export.safe_cell(x) for x in row])
    return out.getvalue().encode("utf-8")


def template_rows(feats: list[dict]) -> list[list]:
    empty = [""] * (len(TEMPLATE) - 5)
    out = []
    for f in feats:
        p = f["properties"]
        town = (p.get("place") or {}).get("municipality") or {}
        out.append([p["id"], p["osm_url"], town.get("code"), town.get("name"), p["name"], *empty])
    return sorted(out, key=lambda r: (r[3] or "", r[0]))


def field_rows() -> list[list]:
    known = [["sites.csv", *r] for r in zip(SITE_COLUMNS, *list(zip(*workbook.field_rows("it"), strict=True))[2:], strict=True)]
    # nel file Excel le fonti stanno in un foglio, qui in un altro file
    known = [[x.replace("nel foglio delle fonti", "in sources.csv").replace("in the sources sheet", "in sources.csv") for x in r]
             for r in known]
    return known + [[file, col, "", *text] for file, cols in LISTS.items() for col, text in cols.items()] \
        + [["template.csv", *c] for c in TEMPLATE]


def without_estimate(f: dict) -> dict:
    """Un sito fuori dalla stima ha zero nei dati della mappa, che ne spiega il motivo: qui il valore resta vuoto, come nel CSV."""
    if not workbook.no_estimate(f["properties"]):
        return f
    empty = {"low": None, "central": None, "high": None}
    return {**f, "properties": {**f["properties"], "it_mw": empty, "mwh_y": empty, "tco2_y": empty, "confidence": None}}


def readme(name: str, code: str, n: int, summary: dict) -> str:
    text = (Path(__file__).parent / "opendata_readme.txt").read_text(encoding="utf-8")
    # l'attribuzione Copernicus porta gli anni dei dati: si legge dal riepilogo; senza verifica satellitare non c'è
    years = next((m[0] for s in summary["sources"] if (m := re.search(r"\d{4}(-\d{4})?", s["attribution"]))
                  and "Copernicus" in s["attribution"]), None)
    values = {"copernicus": f" Contengono dati Copernicus Sentinel modificati ({years})." if years else "",
              "copernicus_en": f" They contain modified Copernicus Sentinel data ({years})." if years else "",
              "name": name, "date": summary["generated_at"][:10], "n": str(n), "url": f"{BASE}{summary['country']}/{code}/",
              "site": SITE}
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def _lit(text: str, lang: str = "") -> str:
    """Testo Turtle: JSON usa le stesse sequenze di escape di una stringa Turtle fra virgolette doppie."""
    return json.dumps(text, ensure_ascii=False) + (f"@{lang}" if lang else "")


def catalog(name: str, code: str, summary: dict) -> str:
    """Catalogo con un dataset, nel profilo DCAT-AP_IT. Le proprietà obbligatorie sono quelle delle linee guida su docs.italia.it;
    i codici di licenza vengono dai vocabolari controllati italiani, temi, frequenza e formati da quelli europei.

    Etichetta del formato, tipo di file e titolo della licenza servono a CKAN (provato con 2.11 e ckanext-dcat 2.4.6): senza,
    mostra l'indirizzo al posto di «CSV» e lascia vuota la licenza. Il titolo è quello del suo elenco, da non tradurre."""
    url, date = f"{BASE}{summary['country']}/{code}/", summary["generated_at"][:10]
    dataset, eu = f"{url}#dataset", "http://publications.europa.eu/resource/authority/"
    files = [("sites.csv", "CSV", "Siti con le stime e i dati noti", "Sites with the estimates and the known data"),
             ("sites.geojson", "GEOJSON", "Gli stessi siti, per la cartografia", "The same sites, for mapping"),
             ("sources.csv", "CSV", "Fonte di ogni valore citato", "Source of each cited value"),
             ("missing.csv", "CSV", "Dati che mancano a ogni sito", "Data missing for each site"),
             ("fields.csv", "CSV", "Significato delle colonne", "Meaning of the columns")]
    dist = "\n".join(f"""
<{url}{f}#distribution> a dcatapit:Distribution, dcat:Distribution ;
    dct:title {_lit(it, "it")}, {_lit(en, "en")} ;
    dct:description {_lit(it + ".", "it")}, {_lit(en + ".", "en")} ;
    dct:format <{eu}file-type/{fmt}> ;
    dcat:mediaType <https://www.iana.org/assignments/media-types/{MEDIA[fmt]}> ;
    dct:license <https://w3id.org/italia/controlled-vocabulary/licences/A310_ODBL> ;
    dcat:accessURL <{url}{f}> ;
    dcat:downloadURL <{url}{f}> .""" for f, fmt, it, en in files)
    formats = "\n".join(f"""
<{eu}file-type/{fmt}> a dct:IMT ;
    rdfs:label "{label}" .""" for fmt, label in (("CSV", "CSV"), ("GEOJSON", "GeoJSON")))
    return f"""@prefix dcat: <http://www.w3.org/ns/dcat#> .
@prefix dcatapit: <http://dati.gov.it/onto/dcatapit#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix foaf: <http://xmlns.com/foaf/0.1/> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

<{url}#catalog> a dcatapit:Catalog, dcat:Catalog ;
    dct:title {_lit(f"dc-monitor, registro open data: {name}", "it")}, {_lit(f"dc-monitor, open data register: {name}", "en")} ;
    dct:description {_lit("Dati aperti sui data center: ciò che è noto e ciò che manca.", "it")}, {
        _lit("Open data on data centers: what is known and what is missing.", "en")} ;
    dct:publisher <{SITE}#agent> ;
    dct:modified "{date}"^^xsd:date ;
    foaf:homepage <{SITE}> ;
    dcat:dataset <{dataset}> .

<{dataset}> a dcatapit:Dataset, dcat:Dataset ;
    dct:identifier {_lit(f"dc-monitor:{code}")} ;
    dct:title {_lit(f"Data center: {name}", "it")}, {_lit(f"Data centers: {name}", "en")} ;
    dct:description {_lit("Data center mappati su OpenStreetMap, con potenza, consumi ed emissioni di CO₂ stimati e la loro forbice, "
                          "i dati dichiarati con la fonte e i dati che mancano. Le emissioni sono stimate, non misurate.", "it")}, {
        _lit("Data centers mapped on OpenStreetMap, with estimated power, energy use and CO₂ emissions and their range, the declared "
             "data with their source and the missing data. Emissions are estimated, not measured.", "en")} ;
    dct:modified "{date}"^^xsd:date ;
    dcat:keyword "data center"@it, "energia"@it, "emissioni"@it, "ambiente"@it ;
    dcat:theme <{eu}data-theme/ENVI>, <{eu}data-theme/ENER> ;
    dct:rightsHolder <{SITE}#agent> ;
    dct:publisher <{SITE}#agent> ;
    dct:accrualPeriodicity <{eu}frequency/MONTHLY> ;
    dcat:landingPage <{SITE}dati/registro/> ;
    dcat:distribution {", ".join(f"<{url}{f[0]}#distribution>" for f in files)} .

<{SITE}#agent> a dcatapit:Agent, foaf:Agent ;
    dct:identifier "dc-monitor" ;
    foaf:name "dc-monitor" .

<https://w3id.org/italia/controlled-vocabulary/licences/A310_ODBL> a dcatapit:LicenseDocument, dct:LicenseDocument ;
    dct:type <https://w3id.org/italia/controlled-vocabulary/licences/A3_ShareAlike> ;
    dct:title "Open Data Commons Open Database License (ODbL)" ;
    foaf:name "Open Data Commons Open Database License 1.0 (ODbL)" .
{formats}
{dist}
"""


def region_files(code: str, collection: dict, summary: dict) -> dict[str, bytes]:
    """I file della regione. KeyError se nessun sito sta lì."""
    name = workbook.areas(collection)[code]
    collection, summary = export._without_zones(collection, summary)
    feats = sorted((f for f in collection["features"] if (workbook.area_of(f["properties"]) or {}).get("code") == code),
                   key=lambda f: f["properties"]["id"])
    texts = {"README.md": readme(name, code, len(feats), summary), "catalog.ttl": catalog(name, code, summary),
             "sites.geojson": json.dumps({**collection, "features": [without_estimate(f) for f in feats]},
                                         ensure_ascii=False, separators=(",", ":"))}
    return {
        **{k: v.encode("utf-8") for k, v in texts.items()},
        "sites.csv": _csv(SITE_COLUMNS, workbook.site_rows(feats, "it")),
        "sources.csv": _csv(list(LISTS["sources.csv"]), workbook.source_rows(feats, "it")),
        "missing.csv": _csv(list(LISTS["missing.csv"]), workbook.missing_rows(feats, summary, "it")),
        "template.csv": _csv([c[0] for c in TEMPLATE], template_rows(feats)),
        "fields.csv": _csv(["file", "column", "unit", "meaning_it", "meaning_en"], field_rows()),
    }


def register(country: str, collection: dict, summary: dict) -> dict[str, bytes]:
    """Percorso nell'istantanea e contenuto, per ogni regione con almeno un sito."""
    if country not in COUNTRIES:
        return {}
    return {f"opendata/{country}/{code}/{f}": body for code in workbook.areas(collection)
            for f, body in region_files(code, collection, summary).items()}
