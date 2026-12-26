"""Registro open data (issue #113): file per regione composti dai dati pubblicati, modello senza dati nostri, catalogo."""
import csv
import io
import json
import re
from pathlib import Path

from pipeline import opendata as od
from pipeline import publish as pub
from pipeline import workbook
from scripts import request_template, wiki

DATA = Path(__file__).resolve().parent.parent / "pages" / "data"


def load():
    return (json.loads((DATA / n).read_text(encoding="utf-8")) for n in ("sites_IT.geojson", "summary_IT.json"))


def rows(body):
    return list(csv.DictReader(io.StringIO(body.decode("utf-8"))))


def test_published_register_comes_from_the_published_data():
    sites, summary = load()
    files = od.register("IT", sites, summary)
    assert {n.rsplit("/", 1)[1] for n in files} == set(od.FILES)
    for name, body in files.items():
        assert (DATA / name).read_bytes() == body, f"{name}: ripetere pipeline.publish"
        assert pub.owned(name, "IT") and not pub.owned(name, "FR")
    assert od.register("FR", sites, summary) == {}
    codes = {n.split("/")[2] for n in files}
    total = sum(len(rows(b)) for n, b in files.items() if n.endswith("template.csv"))
    assert codes == set(workbook.areas(sites)) and total == len(sites["features"])          # nessun sito perso fra le regioni


def test_only_known_names_enter_the_register():
    for name in ("opendata/IT/IT-25/altro.csv", "opendata/IT/../sites.csv",
                 "opendata/IT/IT-25/x/sites.csv", "opendata/FR/FR-IDF/sites.csv"):
        assert not pub.owned(name, "IT")


def test_template_identifies_the_site_and_leaves_the_rest_empty():
    sites, summary = load()
    files = od.region_files("IT-25", sites, summary)
    known, template = rows(files["sites.csv"]), rows(files["template.csv"])
    assert template and {r["site_id"] for r in template} == {r["site_id"] for r in known}
    for r in template:
        assert r["osm_url"].startswith("https://www.openstreetmap.org/") and r["municipality"]
        assert not any(r[c[0]] for c in od.TEMPLATE[5:])          # nessun dato nostro, che l'ente ripubblicherebbe come suo


def test_no_zero_and_no_zone_means_in_the_files():
    sites, summary = load()
    files = od.region_files("IT-25", sites, summary)
    out = [r for r in rows(files["sites.csv"]) if r["site_id"] == "w945724439"]          # Noviglio, fuori dalla stima
    assert len(out) == 1 and out[0]["tco2_y_central"] == "" and float(out[0]["zone_no2"]) > 0
    features = {f["properties"]["id"]: f["properties"] for f in json.loads(files["sites.geojson"])["features"]}
    for r in rows(files["sites.csv"]):                    # stesso valore nei due file, vuoto compreso
        value = features[r["site_id"]]["tco2_y"]["central"]
        assert (r["tco2_y_central"] == "") == (value is None) and (value is None or float(r["tco2_y_central"]) == value)
    assert features["w945724439"]["it_mw"]["high"] is None and features["w945724439"]["confidence"] is None
    assert all(b"ci_zone" not in b and b"ENTSO-E" not in b for b in files.values())


def test_every_column_is_explained_and_matches_the_word_sheet():
    sites, summary = load()
    files = od.region_files("IT-25", sites, summary)
    fields = rows(files["fields.csv"])
    for name in ("sites.csv", "sources.csv", "missing.csv", "template.csv"):
        head = files[name].decode("utf-8").split("\n", 1)[0].split(",")
        assert [f["column"] for f in fields if f["file"] == name] == head
    assert all(f["meaning_it"] and f["meaning_en"] for f in fields)
    # una voce della scheda Word per ogni colonna, tranne l'indirizzo OSM e il codice del Comune, che si ricavano
    assert len(request_template.TEXTS["it"]["rows"]) == len(od.TEMPLATE) - 3
    units = {u for _, u in request_template.TEXTS["it"]["rows"]}
    assert {c[1] for c in od.TEMPLATE if c[1] in ("kW", "kWh", "m³", "MW", "m²", "AAAA", "AAAA-MM-GG")} <= units


def test_readme_has_no_placeholder_left_and_the_years_of_the_satellite_data():
    sites, summary = load()
    text = od.region_files("IT-25", sites, summary)["README.md"].decode("utf-8")
    assert not re.search(r"\{\w+\}", text)
    assert "Copernicus Sentinel modificati (2018-" in text and "modified Copernicus Sentinel data (2018-" in text
    summary["sources"] = [s for s in summary["sources"] if "Copernicus" not in s["attribution"]]
    assert "Copernicus" not in od.readme("X", "IT-25", 1, summary)


def test_catalog_has_the_mandatory_properties_and_says_estimated():
    sites, summary = load()
    ttl = od.region_files("IT-25", sites, summary)["catalog.ttl"].decode("utf-8")
    dataset = ttl.split("a dcatapit:Dataset", 1)[1].split(" .\n", 1)[0]
    for p in ("dct:identifier", "dct:title", "dct:description", "dct:modified", "dcat:theme", "dct:rightsHolder",
              "dct:accrualPeriodicity", "dcat:distribution"):
        assert p in dataset, p
    dists = ttl.split("a dcatapit:Distribution")[1:]
    assert len(dists) == 5 and all(p in d for d in dists for p in ("dct:format", "dcat:accessURL", "dct:license"))
    # ciò che CKAN legge per mostrare licenza, formato e parole chiave (prova del 26 dicembre 2026)
    assert 'dct:title "Open Data Commons Open Database License (ODbL)" ;' in ttl
    assert all(f'file-type/{f}> a dct:IMT ;\n    rdfs:label "{label}" .' in ttl for f, label in (("CSV", "CSV"), ("GEOJSON", "GeoJSON")))
    assert "dcat:keyword" in dataset and all("dcat:mediaType <https://www.iana.org/" in d for d in dists)
    assert "stimate, non misurate" in ttl and "estimated, not measured" in ttl
    for name in re.findall(r"dcat:accessURL <[^>]*/([^/>]+)>", ttl):
        assert name in od.FILES
    assert od._lit('a "b"\n') == '"a \\"b\\"\\n"'


def test_wiki_lists_every_region_with_its_files(tmp_path):
    codes = {p.name for p in (DATA / "opendata" / "IT").iterdir()}
    for lang in ("it", "en"):
        text = wiki.register_list(DATA, lang)
        assert set(re.findall(r"opendata/IT/([A-Z0-9-]+)/template.csv", text)) == codes
        assert len(text.splitlines()) == len(codes)
    assert wiki.register_list(tmp_path, "it") == wiki.ABSENT["it"]
