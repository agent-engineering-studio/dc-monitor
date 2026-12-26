"""Wiki del sito (issue #110): segnaposto, schemi, pagine uguali nelle due lingue."""
import json
import re
import xml.etree.ElementTree as ET

import pytest

from scripts import build_pages as bp
from scripts import wiki

DOCS = bp.ROOT / "docs"
PAGES = sorted(p.relative_to(DOCS).as_posix() for p in DOCS.rglob("*.md") if not p.relative_to(DOCS).parts[0] == "en")


@pytest.mark.parametrize(("value", "fmt", "lang", "expected"), [
    (1234.567, "1", "it", "1.234,6"), (1234.567, "1", "en", "1,234.6"),
    (609.0, None, "it", "609"), (0.5, None, "it", "0,5"), (72, None, "en", "72"),
    (0.1, "%", "it", "10%"), (1250.5, "cmd", "it", "1250.5"), (609.0, "cmd", "en", "609"),
    ("2026-12-24T19:07:09Z", "data", "it", "24 dicembre 2026"), ("2026-12-24", "data", "en", "24 December 2026"),
    ("2026-11", "mese", "it", "novembre 2026"), ("coerente", None, "it", "coerente"),
])
def test_show(value, fmt, lang, expected):
    assert wiki.show(value, fmt, lang) == expected


@pytest.mark.parametrize(("value", "fmt"), [("ciao", "2"), ("ciao", "data"), ("2026-11", "data"), (3, "x")])
def test_show_refuses_a_wrong_format(value, fmt):
    with pytest.raises(wiki.WikiError):
        wiki.show(value, fmt, "it")


@pytest.mark.parametrize("hole", [
    "{{c:NON_ESISTE}}", "{{es:non.esiste}}", "{{s:total_mtco2_y}}", "{{s:sites|x}}", "{{x:sites}}", "{{svg:../index}}", "{{sites}}",
])
def test_a_hole_that_cannot_be_filled_stops_the_build(hole):
    with pytest.raises(wiki.WikiError):
        wiki.filler(bp.ROOT / "pages" / "data", DOCS, "it")(f"prima {hole} dopo")


def test_filler_reads_snapshot_config_and_site():
    fill = wiki.filler(bp.ROOT / "pages" / "data", DOCS, "it")
    assert fill("{{ c:DECLARED.range | % }} {{c:ONSITE_MAX_DISTANCE_M|0}}") == "10% 300"
    assert re.fullmatch(r"\d+ siti, \d,\d\d Mt", fill("{{s:sites}} siti, {{s:total_mtco2_y.central|2}} Mt"))
    assert fill("{{es:noviglio.kind}}") == "campus"
    assert fill("{{c:ANALYSIS.campus_coverage_bounds.1|%}} {{a:concentration.top}}") == "50% 10"


FIXED = bp.ROOT / "tests" / "fixtures" / "wiki"


@pytest.mark.parametrize("lang", ["it", "en"])
def test_every_hole_names_something_that_exists(lang):
    """Su un'istantanea fissa e completa ogni segnaposto si riempie: un errore di battitura si vede qui."""
    fill = wiki.filler(FIXED, DOCS, lang, strict=True)
    for page in PAGES:
        assert "{{" not in fill((DOCS / ("en/" if lang == "en" else "") / page).read_text(encoding="utf-8"))


def test_a_poorer_snapshot_does_not_stop_the_site(tmp_path):
    """Verifica non eseguita, da pacchetto o senza livello NO2, zone non pubblicate: la costruzione va avanti."""
    s = json.loads((FIXED / "summary_IT.json").read_text(encoding="utf-8"))
    s |= {"verification": {"performed": False}, "no2_layer": {"performed": False}, "carbon_intensity_zones": None}
    (tmp_path / "summary_IT.json").write_text(json.dumps(s), encoding="utf-8")
    bp.build_docs(tmp_path / "docs", data=tmp_path)
    page = (tmp_path / "docs" / "dati" / "copernicus.md").read_text(encoding="utf-8")
    assert wiki.ABSENT["it"] in page and "{{" not in page
    with pytest.raises(wiki.WikiError):
        wiki.filler(tmp_path, DOCS, "it", strict=True)("{{s:verification.last_month}}")


@pytest.mark.parametrize(("page", "expected"), [
    ("dati/ember.md", "**Italiano** · [English](../en/dati/ember.md)"),
    ("en/dati/ember.md", "[Italiano](../../dati/ember.md) · **English**"),
    ("come-funziona.md", "**Italiano** · [English](en/come-funziona.md)"),
])
def test_language_link(page, expected):
    text = wiki.language_link("# Titolo\n\nTesto.\n", page)
    assert text == f"# Titolo\n\n{expected}\n\nTesto.\n"
    assert wiki.language_link(text, page) == text                # non si ripete


def _shape(page: str) -> tuple:
    text = (DOCS / page).read_text(encoding="utf-8")
    holes = re.findall(r"\{\{[^}]+\}\}", text)
    ranges = [h for h in holes if re.search(r"\.(low|central|high)\b", h)]    # basso e alto non si scambiano fra le lingue
    return re.findall(r"^#+", text, re.M), sorted(holes), ranges


@pytest.mark.parametrize("page", PAGES)
def test_every_page_has_its_english_twin(page):
    """Stessi livelli di titolo e stessi segnaposto: una modifica in una sola lingua si vede qui."""
    assert (DOCS / "en" / page).is_file()
    assert _shape(page) == _shape(f"en/{page}")


def test_every_page_is_in_the_menu():
    import tomllib
    nav = tomllib.loads((bp.ROOT / "zensical.toml").read_text(encoding="utf-8"))["project"]["nav"]
    listed = re.findall(r"'([^']+\.md)'", str(nav))
    expected = set(PAGES) | {f"en/{p}" for p in PAGES} | set(bp.DOCS.values()) - {"manifesto.md", "en/manifesto.md"}  # rimandi (#128)
    assert set(listed) == expected
    assert len(listed) == len(set(listed))


def _entries(text: str) -> dict[str, str]:
    """Campo -> testo della voce che lo spiega: `- `a`, `b`: …`. Un nome citato altrove non basta."""
    out = {}
    for line in text.splitlines():
        if m := re.match(r"- ((?:`\w+`(?:, )?)+): (.+)", line):
            out |= {k: m[2] for k in re.findall(r"`(\w+)`", m[1])}
    return out


def _unexplained(text: str, name: str, data: dict) -> set[str]:
    """Campi dei dati, anche dentro i blocchi, che la sezione del loro file non spiega."""
    def names(d):
        return {k.removesuffix("_en") for k in d}

    common = _entries(re.split(r"## (?:Regole comuni|Common rules)\n", text)[1].split("\n## ", 1)[0])
    section = text.split(f"`{name}`\n", 1)[1].split("\n## ", 1)[0]
    parts = re.split(r"(?m)^\*\*(.+)\*\*$", section)
    own = {}                                                     # blocchi con un elenco proprio: «**…: `declared`**»
    top = _entries(parts[0])
    for title, body in zip(parts[1::2], parts[2::2], strict=True):
        if m := re.search(r"`(\w+)`$", title):
            own[m[1]] = _entries(body)
        else:
            top |= _entries(body)
    rows = [f["properties"] for f in data["features"]] if "features" in data else [data]
    missing = set()

    def inside(path, block, entry):
        for k in names(block) - set(common):
            if f"`{k}`" not in entry:
                missing.add(f"{path}.{k}")

    skip = {"sources", "license", "assumptions", "dropped_duplicates", "onsite_generators", "sites_by_kind",
            "unattributed_by_reason", "not_in_service_it_mw", "limits"}                  # chiavi che sono valori, o spiegate altrove
    for row in rows:
        missing |= names(row) - set(top) - set(common) - set(own)
        for k, block in row.items():
            if not isinstance(block, dict) or k in skip or set(block) == {"low", "central", "high"}:
                continue
            if k in own:
                missing |= {f"{k}.{x}" for x in names(block) - set(own[k]) - set(common)}
                for x, inner in block.items():
                    if isinstance(inner, dict):
                        inside(f"{k}.{x}", inner, own[k].get(x, ""))
            elif "features" in data or name.startswith("summary"):
                inside(k, block, top.get(k, ""))
    return missing


@pytest.mark.parametrize("page", ["dati/file.md", "en/dati/file.md"])
@pytest.mark.parametrize("name", ["sites_IT.geojson", "summary_IT.json", "analysis_IT.json"])
def test_every_published_field_is_explained(page, name):
    """Un campo nuovo nei file pubblicati va spiegato nella pagina dei file, nella sezione del suo file."""
    text = (DOCS / page).read_text(encoding="utf-8")
    data = json.loads((bp.ROOT / "pages" / "data" / name).read_text(encoding="utf-8"))
    if "features" in data:                                       # compare solo quando un sito cambia
        data["features"][0]["properties"]["change"] = {"kind": "stato_cambiato", "status_before": "coerente"}
    assert _unexplained(text, name, data) == set()


def test_an_unexplained_field_is_found():
    text = (DOCS / "dati" / "file.md").read_text(encoding="utf-8")
    row = {"id": "w1", "nuovo_campo": 1, "verification": {"status": "coerente", "building": {"result": "x", "altro": 1}}}
    data = {"features": [{"properties": row}]}
    assert _unexplained(text, "sites_IT.geojson", data) == {"nuovo_campo", "verification.building.altro"}
    without = re.sub(r"(?m)^- `it_mw`: .+\n", "", text)          # il nome resta citato in altre voci
    assert _unexplained(without, "sites_IT.geojson", {"features": [{"properties": {"it_mw": {}}}]}) == {"it_mw"}


def test_pages_have_no_tables_and_no_foreign_images():
    for page in DOCS.rglob("*.md"):
        text = page.read_text(encoding="utf-8")
        assert not re.search(r"^\s*\|.*\|\s*$", text, re.M), page
        assert not re.search(r"!\[[^\]]*\]\(http|<(img|script|iframe)", text), page


@pytest.mark.parametrize("file", sorted((DOCS / "schemi").glob("*.svg")), ids=lambda p: p.stem)
@pytest.mark.parametrize("lang", ["it", "en"])
def test_diagrams_are_self_contained_and_translated(file, lang):
    source = file.read_text(encoding="utf-8")
    out = wiki.svg(source, lang)
    root = ET.fromstring(out)                                    # noqa: S314 - file del repository
    ns = "{http://www.w3.org/2000/svg}"
    assert root.get("role") == "img" and root.find(f"{ns}title") is not None
    assert "data-en" not in out and "\n\n" not in out
    assert "http" not in out.replace("http://www.w3.org/2000/svg", "")
    texts = [t for t in ET.fromstring(source).iter() if t.tag in (f"{ns}text", f"{ns}title", f"{ns}desc")]  # noqa: S314
    assert all(t.get("data-en") for t in texts)
