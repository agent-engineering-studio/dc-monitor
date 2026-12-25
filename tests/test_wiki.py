"""Wiki del sito (issue #110): segnaposto, schemi, pagine uguali nelle due lingue."""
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
    (0.1, "%", "it", "10%"),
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
    "{{s:non.esiste}}", "{{s:total_mtco2_y}}", "{{s:max_site_factor}}", "{{x:sites}}", "{{svg:../index}}", "{{sites}}",
])
def test_a_hole_that_cannot_be_filled_stops_the_build(hole):
    with pytest.raises(wiki.WikiError):
        wiki.filler(bp.ROOT / "pages" / "data", DOCS, "it")(f"prima {hole} dopo")


def test_filler_reads_snapshot_config_and_site():
    fill = wiki.filler(bp.ROOT / "pages" / "data", DOCS, "it")
    assert fill("{{ c:DECLARED.range | % }} {{c:ONSITE_MAX_DISTANCE_M|0}}") == "10% 300"
    assert re.fullmatch(r"\d+ siti, \d,\d\d Mt", fill("{{s:sites}} siti, {{s:total_mtco2_y.central|2}} Mt"))
    assert fill("{{sito:w945724439.kind}}") == "campus"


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
    return re.findall(r"^#+", text, re.M), sorted(re.findall(r"\{\{[^}]+\}\}", text))


@pytest.mark.parametrize("page", PAGES)
def test_every_page_has_its_english_twin(page):
    """Stessi livelli di titolo e stessi segnaposto: una modifica in una sola lingua si vede qui."""
    assert (DOCS / "en" / page).is_file()
    assert _shape(page) == _shape(f"en/{page}")


def test_every_page_is_in_the_menu():
    import tomllib
    nav = tomllib.loads((bp.ROOT / "zensical.toml").read_text(encoding="utf-8"))["project"]["nav"]
    listed = re.findall(r"'([^']+\.md)'", str(nav))
    expected = set(PAGES) | {f"en/{p}" for p in PAGES} | set(bp.DOCS.values())
    assert set(listed) == expected
    assert len(listed) == len(set(listed))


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
