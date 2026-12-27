"""Gestore, apertura e potenze da fonti citate (issue #126): si aggiungono ai dati, non cambiano mai la stima."""
import csv
import io
import json
from pathlib import Path

import pytest

from pipeline import cited, declared

ROOT = Path(__file__).resolve().parent.parent
HEAD = ("osm_id,name,field,value,precision,source_kind,source_url,source_title,published_date,quote,read_at,"
        "quote_rechecked,note,site_link\n")
FACTS = HEAD + ("w1,A,operator,Eni,,x,https://e.org/a,T,2013-10-29,frase,2026-12-25,,,certo\n"
                "w1,A,in_service,2013-10,esatta,x,https://e.org/a,T,2013-10-29,frase,2026-12-23,,,certo\n"
                "w2,B,operator,Forse,,x,https://e.org/b,T,,frase,2026-12-24,,,probabile\n"
                "w3,C,operator,Http,,x,http://e.org/c,T,,frase,2026-12-24,,,certo\n"
                "w4,D,operator,Nulla,,x,https://e.org/d,T,,,2026-12-24,,,certo\n"
                "w5,E,operator,Ignoto,,x,https://e.org/d,T,,frase,2026-12-24,,,\n")
DHEAD = ",".join(declared.COLUMNS) + "\n"
TARGET = "w1,48,it,obiettivo,edificio,,,2022-08-08,https://e.org/p,P,frase,2026-12-24,,inferiore,,,,\n"
INSTALLED = "w1,48,it,installata,edificio,,2025-12-31,2026-01-10,https://e.org/p,P,frase,2026-12-24,,puntuale,,,,\n"


def feat(i, **p):
    return {"type": "Feature", "properties": {"id": i, "kind": "building", "name": "", "operator": "", "tco2_y": 7,
                                              "declared": None, **p}}


def test_only_rows_with_https_source_quote_and_a_known_link_are_shown():
    got = cited.facts(FACTS)
    assert set(got) == {"w1", "w2"} and got["w1"]["operator"]["value"] == "Eni"
    assert got["w1"]["in_service"]["precision"] == "esatta" and got["w2"]["operator"]["site_link"] == "probabile"


def test_attach_leaves_osm_name_and_operator_alone():
    feats = [feat("w1", operator="OSM"), feat("w9")]
    assert cited.attach(feats, FACTS) == {"sites": 1, "operator": 1, "in_service": 1, "read_at": "2026-12-25"}
    assert feats[0]["properties"]["operator"] == "OSM" and feats[1]["properties"]["cited"] is None


def write(folder, feats):
    base = {"generated_at": "x", "sources": [{"name": "OSM", "url": "u"}]}
    for name, body in (("sites_IT.geojson", {**base, "features": feats}), ("analysis_IT.json", {**base, "total": 1}),
                       ("summary_IT.json", {**base, "sites": len(feats), "declared_power": {"sites_used": 0, "it_mw": 0}})):
        (folder / name).write_text(json.dumps(body), encoding="utf-8")


def read(folder, name):
    return json.loads((folder / name).read_text(encoding="utf-8"))


def test_update_adds_cited_data_and_nothing_else_changes(tmp_path):
    write(tmp_path, [feat("w1"), feat("w9")])
    cited.update_files("IT", tmp_path, FACTS, DHEAD + TARGET)
    first = {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")}
    sites, summary, analysis = (read(tmp_path, n) for n in ("sites_IT.geojson", "summary_IT.json", "analysis_IT.json"))
    p = sites["features"][0]["properties"]
    assert p.pop("cited")["operator"]["value"] == "Eni" and p.pop("declared")["reason"] == "obiettivo_di_progetto"
    assert p == {k: v for k, v in feat("w1")["properties"].items() if k != "declared"}
    assert summary["generated_at"] == sites["generated_at"] == analysis["generated_at"] == "x" and analysis["total"] == 1
    assert summary["declared_power"]["rows"] == 1 and summary["declared_power"]["sites_used"] == 0
    assert len(sites["sources"]) == 3 and sites["sources"] == summary["sources"] == analysis["sources"]
    # ripetere il comando non aggiunge fonti né cambia nulla
    cited.update_files("IT", tmp_path, FACTS, DHEAD + TARGET)
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")} == first


def test_a_power_that_would_change_the_estimate_stops_and_writes_nothing(tmp_path):
    write(tmp_path, [feat("w1")])
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")}
    with pytest.raises(SystemExit, match="w1 cambiano la stima"):
        cited.update_files("IT", tmp_path, FACTS, DHEAD + INSTALLED)
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")} == before


def test_only_the_known_real_rows_weigh_on_the_estimate():
    """Le righe del repository sull'istantanea pubblicata: pesano solo il massimo di Eni e le potenze installate di
    CINECA e Aruba (IT1, IT2 e il Data Center A di Roma)."""
    sites = json.loads((ROOT / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))
    kinds = {f["properties"]["id"]: f["properties"]["kind"] for f in sites["features"]}
    rows = declared.parse(cited.DECLARED_FILE.read_text(encoding="utf-8"))
    per_site, unmatched = declared.attach(kinds, rows, cited.DECLARED["reference_date"], cited.DECLARED["max_age_days"])
    # TIM Acilia è una relazione: entra nell'istantanea solo con il calcolo successivo alla correzione della #192
    assert {r["osm_id"] for r in unmatched} <= {"r7129758"}
    assert {i for i, d in per_site.items() if d["status"] == "used" or d["cap"]} == {
        "w1361440709", "n10648561696", "w182828550", "w45840658", "w1269297686"}
    # il campo che lega fonte e sito è scritto per ogni gestore e ogni apertura, e il sito è pubblicato
    text = cited.FACTS_FILE.read_text(encoding="utf-8")
    for r in csv.DictReader(io.StringIO("\n".join(x for x in text.splitlines() if not x.startswith("#")))):
        if r["field"] in cited.FIELDS:
            assert r["site_link"] in cited.LINKS and r["osm_id"] in kinds, r


def test_two_operators_in_one_building_are_both_kept():
    text = FACTS + "w1,A,operator,Altro,,x,https://e.org/z,T,,frase,2026-12-25,,,certo\n"
    op = cited.facts(text)["w1"]["operator"]
    assert op["value"] == "Eni" and [o["value"] for o in op["others"]] == ["Altro"]


def test_a_source_no_longer_used_leaves_the_list(tmp_path):
    write(tmp_path, [feat("w1")])
    cited.update_files("IT", tmp_path, FACTS, DHEAD + TARGET)
    cited.update_files("IT", tmp_path, HEAD, DHEAD)
    sites = read(tmp_path, "sites_IT.geojson")
    assert sites["sources"] == [{"name": "OSM", "url": "u"}] and sites["features"][0]["properties"]["cited"] is None


def test_a_zone_counts_only_its_own_sites():
    from pipeline import zone
    sites = json.loads((ROOT / "pages" / "data" / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    summary = json.loads((ROOT / "pages" / "data" / "summary_IT.json").read_text(encoding="utf-8"))
    summary["cited"] = cited.attach(sites, cited.FACTS_FILE.read_text(encoding="utf-8"))
    inside = zone.summary(summary, sites, zone.Zone("IT", (9.8, 44.0, 11.5, 45.0)))["cited"]      # Emilia, con Bologna
    assert 0 < inside["sites"] < summary["cited"]["sites"] and inside["operator"] == 1


def test_a_consumption_that_would_change_the_estimate_stops_too(tmp_path):
    write(tmp_path, [feat("w1")])
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")}
    energy = ",".join(declared.ENERGY_COLUMNS) + "\nw1,2025,1000,1.4,edificio,https://e.org/c,T,frase,2026-12-25,verificato,n,n\n"
    with pytest.raises(SystemExit, match="w1 cambiano la stima"):
        cited.update_files("IT", tmp_path, FACTS, DHEAD + TARGET, energy)
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*IT*")} == before
    # se i dati usano già quel consumo, il comando prosegue
    write(tmp_path, [feat("w1", declared_energy={"status": "used", "energy_mwh": 1000.0, "pue": 1.4})])
    assert cited.update_files("IT", tmp_path, FACTS, DHEAD + TARGET, energy)["sites"] == 1
