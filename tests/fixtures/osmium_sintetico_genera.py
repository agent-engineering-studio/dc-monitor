"""Genera il file OSM sintetico da cui sono state prodotte le uscite osmium dei test (issue #2).

Contiene gli stessi casi del fixture Overpass di tests/test_pipeline.py: campus con due edifici,
punto dentro un edificio, punto isolato, campus senza edifici, multipoligono con cortile e anello
esterno spezzato in due way, way aperta, edificio non pertinente e un generatore a gas.

Uscite registrate con osmium 1.19.1 il 16 dicembre 2026:

    python tests/fixtures/osmium_sintetico_genera.py sintetico.osm
    osmium sort sintetico.osm -o sintetico.osm.pbf
    osmium tags-filter sintetico.osm.pbf nwr/telecom=data_center,data_centre \\
        nwr/building=data_center,data_centre nwr/industrial=data_center,data_centre -o dc.osm.pbf
    osmium export dc.osm.pbf --geometry-types=point,polygon -a type,id -o osmium_sintetico.geojson
    osmium export dc.osm.pbf --geometry-types=point,polygon --add-unique-id=type_id -f geojson > osmium_sintetico_type_id.geojson
"""
import math
import sys

LAT0, LON0 = 45.5, 9.2
M_LAT = 1 / 111194.93
M_LON = M_LAT / math.cos(math.radians(LAT0))
STAMP = 'version="1" timestamp="2026-12-10T00:00:00Z"'

nodes: list[tuple[int, float, float, dict]] = []
ways: list[tuple[int, list[int], dict]] = []
relations: list[tuple[int, list[tuple[int, str]], dict]] = []


def node(x: float, y: float, tags: dict | None = None) -> int:
    i = 101 + len(nodes)
    nodes.append((i, LAT0 + y * M_LAT, LON0 + x * M_LON, tags or {}))
    return i


def square(x: float, y: float, side: float) -> list[int]:
    ids = [node(x, y), node(x + side, y), node(x + side, y + side), node(x, y + side)]
    return [*ids, ids[0]]


def tags_xml(tags: dict) -> str:
    return "".join(f'<tag k="{k}" v="{v}"/>' for k, v in tags.items())


def build() -> str:
    ways.append((1, square(0, 0, 500), {"landuse": "industrial", "industrial": "data_centre", "name": "Campus A"}))
    ways.append((2, square(50, 50, 100), {"building": "data_center", "telecom": "data_center", "name": "A1", "operator": "Op"}))
    ways.append((3, square(300, 300, 100), {"building": "data_center", "building:levels": "2", "name": "A2"}))
    node(100, 100, {"telecom": "data_center", "name": "A1 dup"})
    node(3000, 3000, {"telecom": "data_center", "name": "Sala server"})
    ways.append((6, square(2000, 0, 300), {"landuse": "industrial", "industrial": "data_centre", "name": "Campus B"}))
    outer = square(5000, 0, 200)
    ways.append((71, outer[:3], {}))
    ways.append((72, outer[2:], {}))
    ways.append((73, square(5050, 50, 100), {}))
    relations.append((7, [(71, "outer"), (72, "outer"), (73, "inner")],
                      {"type": "multipolygon", "building": "data_center", "name": "C"}))
    ways.append((8, square(7000, 0, 100)[:-1], {"building": "data_center"}))
    ways.append((9, square(8000, 0, 100), {"building": "warehouse"}))
    node(2100, 100, {"power": "generator", "generator:source": "gas", "generator:output:electricity": "2 MW"})

    out = ['<?xml version="1.0"?><osm version="0.6" generator="dc-monitor test">']
    out += [f'<node id="{i}" {STAMP} lat="{lat:.7f}" lon="{lon:.7f}">{tags_xml(t)}</node>' for i, lat, lon, t in nodes]
    out += [f'<way id="{i}" {STAMP}>' + "".join(f'<nd ref="{r}"/>' for r in refs) + tags_xml(t) + "</way>" for i, refs, t in ways]
    out += [f'<relation id="{i}" {STAMP}>' + "".join(f'<member type="way" ref="{r}" role="{role}"/>' for r, role in members)
            + tags_xml(t) + "</relation>" for i, members, t in relations]
    out.append("</osm>")
    return "\n".join(out)


if __name__ == "__main__":
    with open(sys.argv[1] if len(sys.argv) > 1 else "sintetico.osm", "w", encoding="utf-8") as f:
        f.write(build())
