"""Pagina «Dati aperti» (issue #66): due lingue allineate, fonti ufficiali, nessuna origine esterna, nessuna
affermazione che il satellite misuri o confermi le emissioni."""
import re
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
PAGES = {"it": WEB / "dati-aperti.html", "en": WEB / "open-data.html"}


def html(lang):
    return PAGES[lang].read_text(encoding="utf-8")


def test_both_languages_have_the_same_structure_and_link_each_other():
    it, en = html("it"), html("en")
    for tag in ("h2", "h3", "li", "a "):
        assert it.count("<" + tag) == en.count("<" + tag), tag
    assert 'href="open-data.html"' in it and 'href="dati-aperti.html"' in en


@pytest.mark.parametrize("lang", ["it", "en"])
def test_laws_link_to_official_texts(lang):
    s = html(lang)
    for celex in ("32023L1791", "32024R1364", "32001R1049"):
        assert f"eur-lex.europa.eu/legal-content/{lang.upper()}/TXT/?uri=CELEX:{celex}" in s, celex
    assert "normattiva.it/uri-res/N2Ls?urn:nir:stato:decreto.legge:2024-09-16;131~art16" in s
    assert "decreto.legislativo:2013-03-14;33~art5" in s
    assert "mase.gov.it" in s and "isprambiente.it" in s


@pytest.mark.parametrize("lang", ["it", "en"])
def test_no_external_scripts_or_styles(lang):
    s = html(lang)
    assert re.findall(r'<script[^>]+src="([^"]+)"', s) == ["dati-aperti.js"]
    assert re.findall(r'<link[^>]+rel="stylesheet"[^>]+href="([^"]+)"', s) == ["style.css"]
    # ogni link esterno si apre in una nuova scheda senza passare il riferimento alla pagina
    for a in re.findall(r'<a [^>]*href="https://[^"]+"[^>]*>', s):
        assert 'rel="noopener"' in a, a


@pytest.mark.parametrize("lang", ["it", "en"])
def test_never_says_the_satellite_measures_or_confirms(lang):
    text = re.sub(r"<[^>]+>", " ", html(lang)).lower()
    negations = ("non ", "nessun") if lang == "it" else ("not ", "no ", "never", "cannot")
    for m in re.finditer(r"conferm|misur|confirm|measur", text):
        before = text[max(0, m.start() - 60):m.start()]
        # «misurato al contatore» / «metered» descrive il dato chiesto agli operatori, non il satellite
        if "contatore" in text[m.start():m.start() + 30]:
            continue
        assert any(n in before for n in negations), text[max(0, m.start() - 60):m.end() + 30]


def test_osm_guide_uses_the_tags_the_pipeline_reads():
    from pipeline import osm
    s = html("it")
    for key in osm.DC_KEYS:
        assert f"<code>{key}=" in s
    assert "<code>building:levels</code>" in s and "<code>power=generator</code>" in s


def test_gaps_page_and_methodology_link_the_page():
    assert 'data-i18n-href="links.openDataHref"' in (WEB / "lacune.html").read_text(encoding="utf-8")
    assert 'href="dati-aperti.html"' in (WEB / "metodologia.html").read_text(encoding="utf-8")
    assert 'href="open-data.html"' in (WEB / "methodology.html").read_text(encoding="utf-8")
