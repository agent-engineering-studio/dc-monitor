"""Sito GitHub Pages (issue #69): percorsi dei file statici, documenti copiati, mappa costruita dall'API."""
import json
import re
import unicodedata
from pathlib import Path

import pytest

from scripts import build_pages as bp

FIXTURES = Path(__file__).parent / "fixtures"
WEB = Path(__file__).parent.parent / "web"


@pytest.mark.parametrize(("url", "ext", "expected"), [
    ("/api/countries/IT/summary", None, "api/countries/IT/summary.json"),
    ("/api/countries", None, "api/countries.json"),
    ("/api/countries/IT/report?lang=en", None, "api/countries/IT/report.en.json"),
    ("/api/countries/IT/no2/2026-11.png", None, "api/countries/IT/no2/2026-11.png"),
    ("/api/countries/IT/download", ".zip", "api/countries/IT/download.zip"),
    ("/api/sites/w945724439/history", None, "api/sites/w945724439/history.json"),
])
def test_static_path(url, ext, expected):
    assert bp.static_path(url, ext) == expected


def test_static_path_matches_page_helper():
    """La regola sta anche in web/api.js: le due versioni devono restare uguali."""
    js = (WEB / "api.js").read_text(encoding="utf-8")
    assert 'last.includes(".") ? "" : ".json"' in js
    assert '"." + lang' in js
    assert 'replace(/^\\//, "")' in js


def test_static_head_marks_page_and_sets_policy():
    html = bp.static_head('<head>\n  <meta charset="utf-8">\n</head>')
    assert '<meta name="dc-monitor-static"' in html
    assert "default-src 'self'" in html and "connect-src 'self'" in html
    assert "frame-ancestors" not in html                       # in un <meta> non vale
    with pytest.raises(ValueError):
        bp.static_head("<head></head>")


@pytest.mark.parametrize(("text", "source", "dest", "expected"), [
    ("[EN](README.en.md)", "README.md", "readme.md", "[EN](en/readme.md)"),
    ("[IT](README.md)", "README.en.md", "en/readme.md", "[IT](../readme.md)"),
    ("[m](MANIFESTO.md#gli-impegni)", "README.md", "readme.md", "[m](manifesto.md#gli-impegni)"),
    ("[f](pipeline/config.py)", "README.md", "readme.md",
     "[f](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py)"),
    ("![m](docs/immagini/m.jpg)", "README.en.md", "en/readme.md", "![m](../immagini/m.jpg)"),
    ("[r](https://example.org/x.md) [a](#sopra)", "README.md", "readme.md", "[r](https://example.org/x.md) [a](#sopra)"),
])
def test_rewrite_links(text, source, dest, expected):
    assert bp.rewrite_links(text, source, dest) == expected


def headings(text):
    """Ancore dei titoli come le scrive Zensical: senza accenti né punteggiatura."""
    plain = (unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode() for t in re.findall(r"^#+ (.+)$", text, re.M))
    return {re.sub(r"[-\s]+", "-", re.sub(r"[^\w\s-]", "", t).strip().lower()) for t in plain}


def test_the_readme_stays_short_and_shows_the_site():
    """Issue #110: testo, schermate e pulsante; i dettagli stanno nelle pagine di riferimento."""
    for name in ("README.md", "README.en.md"):
        text = (bp.ROOT / name).read_text(encoding="utf-8")
        assert len(text.splitlines()) < 100 and "https://agentengineering.it/dc-monitor/" in text
        images = re.findall(r"!\[[^\]]+\]\(([^)]+)\)", text)
        for path in re.findall(r"https://agentengineering\.it/dc-monitor/([^)?#]+)", text):
            page = f"web/{path.removeprefix('mappa/')}" if path.startswith("mappa/") else f"docs/{path.rstrip('/')}.md"
            assert (bp.ROOT / page).is_file(), (name, path)                 # una pagina rinominata si vede qui
        assert len(images) == 4 and all((bp.ROOT / i).is_file() for i in images)


def test_docs_keep_no_link_to_repository_files(tmp_path):
    pages = bp.build_docs(tmp_path / "docs")
    assert {"wiki.md", "en/wiki.md", "readme.md", "en/readme.md", "manifesto.md", "licenza-dati.md"} <= set(pages)
    for page in pages:
        text = (tmp_path / "docs" / page).read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            assert target.startswith(("http", "#")) or target.split("#")[0].endswith((".md", ".jpg", ".png", ".svg")), (page, target)
            if not target.startswith(("http", "#")):                     # pagina, titolo o immagine che non esiste
                file, _, anchor = target.partition("#")
                found = (tmp_path / "docs" / page).parent / file
                assert found.is_file(), (page, target)
                assert not anchor or anchor in headings(found.read_text(encoding="utf-8")), (page, target)


def test_docs_never_claim_that_satellites_confirm_emissions():
    for page in (Path(__file__).parent.parent / "docs").rglob("*.md"):
        text = page.read_text(encoding="utf-8").lower()
        assert not re.search(r"satellit\w* (conferma|misura) le emissioni|satellite (confirms|measures) the emissions", text)


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    from pipeline import carbon
    from pipeline import run as run_mod

    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    data = tmp_path / "data"
    run_mod.run("IT", 609, data, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json")
    return data


def test_map_is_built_from_api_responses(snapshot, tmp_path):
    out = tmp_path / "mappa"
    tiles = tmp_path / "t.pmtiles"
    tiles.write_bytes(b"PMTiles")
    (snapshot / "verification_IT.json").write_text("{}")         # presente in locale, mai pubblicato (#72)
    files = bp.build_map(snapshot, out, tiles)

    assert json.loads((out / "api/countries.json").read_text()) == ["IT"]
    assert json.loads((out / "api/config.json").read_text())["basemap"] == "pmtiles"
    assert json.loads((out / "api/status.json").read_text())["state"] == "pronto"
    summary = json.loads((out / "api/countries/IT/summary.json").read_text())
    assert summary == json.loads((snapshot / "summary_IT.json").read_text())
    assert (out / "api/countries/IT/download.zip").read_bytes()[:2] == b"PK"
    assert (out / "tiles/basemap.pmtiles").read_bytes() == b"PMTiles"
    assert "api/countries/IT/sites.json" in files
    # senza verifica, niente osservazioni né report: la pagina li tratta come assenti
    assert not (out / "api/countries/IT/sites").exists()
    assert not (out / "api/countries/IT/verification.json").exists()
    for page in ("index.html", "metodologia.html", "methodology.html", "report.html"):
        assert 'name="dc-monitor-static"' in (out / page).read_text(encoding="utf-8")
    assert 'name="dc-monitor-static"' not in (WEB / "index.html").read_text(encoding="utf-8")


def test_the_static_site_has_the_images_before_and_after(snapshot, tmp_path):
    """Issue #185: solo le coppie complete, allo stesso indirizzo che chiede la pagina."""
    path = snapshot / "sites_IT.geojson"
    d = json.loads(path.read_text(encoding="utf-8"))
    one, two = (f["properties"] for f in d["features"][:2])
    one["views"] = {"before": {"day": "2023-09-28"}, "after": {"day": "2026-09-27"}}
    two["views"] = {"before": {"day": "2023-09-28"}, "after": None}
    path.write_text(json.dumps(d), encoding="utf-8")
    (snapshot / "views").mkdir()
    for i, day in ((one["id"], "2023-09-28"), (one["id"], "2026-09-27"), (two["id"], "2023-09-28")):
        (snapshot / "views" / f"IT_{i}_{day}.png").write_bytes(b"\x89PNG")
    files = bp.build_map(snapshot, tmp_path / "mappa")
    base = f"api/countries/IT/sites/{one['id']}/views/"
    assert [f for f in files if "/views/" in f] == [base + "2023-09-28.png", base + "2026-09-27.png"]


def test_the_map_is_the_first_page(snapshot, tmp_path):
    """Issue #110: la radice è la mappa, che cerca i suoi file in mappa/; i vecchi indirizzi restano."""
    site = tmp_path / "site"
    bp.build_map(snapshot, site / "mappa")
    (site / "en" / "wiki").mkdir(parents=True)
    (site / "en" / "wiki" / "index.html").write_text('<!doctype html><html lang="it" class="no-js">', encoding="utf-8")
    bp.build_home(site)
    assert '<html lang="en" class' in (site / "en" / "wiki" / "index.html").read_text(encoding="utf-8")
    html = (site / "index.html").read_text(encoding="utf-8")
    assert html.index('<base href="mappa/">') < html.index("Content-Security-Policy") < html.index("<link")
    assert 'id="map"' in html and 'class="topnav"' in html
    assert (site / "mappa" / "index.html").is_file() and "<base" not in (site / "mappa" / "index.html").read_text(encoding="utf-8")
    assert "url=../?lang=en" in (site / "en" / "index.html").read_text(encoding="utf-8")
    assert not re.search(r'href="#[^"]', html)                 # con <base> un'ancora uscirebbe dalla pagina
    with pytest.raises(ValueError):
        bp.home_page((WEB / "index.html").read_text(encoding="utf-8"))


def test_documentation_links_of_the_map_point_to_pages_of_the_wiki():
    for lang in ("it", "en"):
        texts = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for key in ("docs.howHref", "docs.dataHref", "docs.allHref"):
            page = texts[key].removeprefix("https://agentengineering.it/dc-monitor/").rstrip("/")
            docs = bp.ROOT / "docs"
            assert (docs / f"{page}.md").is_file() or (docs / page / "index.md").is_file(), texts[key]
            assert page.startswith("en/") == (lang == "en")


def test_pages_ask_the_api_only_through_the_helper():
    """Una chiamata diretta a /api/... non funzionerebbe sul sito statico."""
    for js in WEB.glob("*.js"):
        text = js.read_text(encoding="utf-8")
        assert not re.search(r'fetch\("/api', text), js.name
        assert not re.search(r'\.href = "/api', text), js.name


def test_pages_workflow_builds_only_from_the_snapshot():
    path = bp.ROOT / ".github" / "workflows" / "pages.yml"
    if not path.is_file():                                   # l'immagine dei test non contiene .github
        pytest.skip("flusso non presente")
    flow = path.read_text(encoding="utf-8")
    assert "secrets." not in flow and "pipeline.run" not in flow and "schedule:" not in flow
    assert "--check pages/data\n" in flow and "||" not in flow and "continue-on-error" not in flow   # il controllo ferma
    assert flow.index("pipeline.publish") < flow.index("build_pages map --data pages/data")   # prima il controllo


def test_full_version_box_is_only_for_the_static_page_and_its_links_exist():
    """Issue #87: il riquadro parte nascosto, e i collegamenti alle istruzioni e alla guida puntano a cose che esistono."""
    root = WEB.parent
    assert re.search(r'<section id="full-version"[^>]* hidden>', (WEB / "index.html").read_text(encoding="utf-8"))
    assert '$("full-version").hidden = !isStatic' in (WEB / "app.js").read_text(encoding="utf-8")
    assert '$("report-wrap").hidden = !rep.public' in (WEB / "app.js").read_text(encoding="utf-8")   # mai una bozza
    for lang in ("it", "en"):
        texts = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        for key in ("full.runHref", "full.serverHref"):
            name, anchor = texts[key].removeprefix("https://agentengineering.it/dc-monitor/").split("/#")
            titles = re.findall(r"^## (.+)$", (root / "docs" / f"{name}.md").read_text(encoding="utf-8"), re.M)
            assert anchor in {t.lower().replace(" ", "-") for t in titles}, (key, anchor)
        # issue #90: la voce MCP porta alla guida pubblicata, nella lingua della pagina
        page = "guida" if lang == "it" else "en/guida"
        assert texts["full.mcpHref"] == f"https://agentengineering.it/dc-monitor/{page}/"
        assert (root / "docs" / f"{page}.md").is_file()
        assert "full.mcpSoon" not in texts
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'data-i18n-href="full.mcpHref"' in html and "full.mcpSoon" not in html
