"""Pagina Manifesto e rimandi dai vecchi indirizzi (issue #128): due lingue allineate, un solo testo, conteggi dai dati."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WEB, DOCS = ROOT / "web", ROOT / "docs"
PAGES = {"it": "manifesto.html", "en": "manifesto-en.html"}
MOVED = {"dati-aperti.html": "it", "open-data.html": "en"}
SIGNALS = ("sottostimato", "smentito", "combustione", "aria", "cieco")
WIKI = "https://agentengineering.it/dc-monitor/"


def html(name):
    return (WEB / name).read_text(encoding="utf-8")


def test_both_languages_have_the_same_structure_and_link_each_other():
    it, en = html(PAGES["it"]), html(PAGES["en"])
    for tag in ("section", "h2", "li", "a ", "p"):
        assert it.count("<" + tag) == en.count("<" + tag), tag
    assert f'href="{PAGES["en"]}"' in it and f'href="{PAGES["it"]}"' in en


@pytest.mark.parametrize("lang", ["it", "en"])
def test_the_satellite_never_measures_or_confirms(lang):
    text = re.sub(r"<[^>]+>", " ", html(PAGES[lang])).lower()
    hits = re.findall(r"[^.]*(?:conferm|misur|confirm|measur)[^.]*", text)
    assert len(hits) == 1 and ("non misura" if lang == "it" else "does not measure") in hits[0]


@pytest.mark.parametrize("lang", ["it", "en"])
def test_menu_leads_to_the_manifesto(lang):
    texts = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    assert texts["links.manifestoHref"] == PAGES[lang]
    for page in ("index.html", "cosa-manca.html"):
        assert 'data-i18n-href="links.manifestoHref"' in html(page)
    assert "mappa/" + PAGES[lang] in (ROOT / ("MANIFESTO.md" if lang == "it" else "MANIFESTO.en.md")).read_text(encoding="utf-8")


@pytest.mark.parametrize("lang", ["it", "en"])
def test_links_to_the_wiki_name_real_pages(lang):
    texts = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
    links = [texts["links.contributeHref"], texts["legend.critHref"]]
    for name in (PAGES[lang], *(m for m, x in MOVED.items() if x == lang), "metodologia.html" if lang == "it" else "methodology.html"):
        links += re.findall(rf'(?:href|data-signals)="({WIKI}[^"]+)"', html(name))
    for url in links:
        assert (DOCS / (url.removeprefix(WIKI).rstrip("/") + ".md")).is_file(), url
        assert url.startswith(WIKI + "en/") == (lang == "en"), url


@pytest.mark.skipif(not shutil.which("node"), reason="serve Node")
@pytest.mark.parametrize(("anchor", "to"), [
    ("", "M"), ("#criticita", "S"), *((f"#gap-{s}", f"S#gap-{s}") for s in SIGNALS), ("#gap-altro", "M"), ("#x", "M"),
])
def test_old_addresses_lead_to_the_right_page(anchor, to):
    js = ("const document={documentElement:{dataset:{manifesto:'M',signals:'S'}}};"
          f"const location={{hash:{json.dumps(anchor)},replace:(u)=>console.log(u)}};" + html("dati-aperti.js"))
    r = subprocess.run([shutil.which("node"), "-e", js], capture_output=True, text=True, check=True)  # noqa: S603 — comando fisso
    assert r.stdout.strip() == to


@pytest.mark.parametrize(("name", "lang"), MOVED.items())
def test_old_pages_work_without_scripts(name, lang):
    s = html(name)
    assert f'data-manifesto="{PAGES[lang]}"' in s and f'<a href="{PAGES[lang]}">' in s and "algoritmi/criticita/" in s


@pytest.mark.parametrize("folder", [DOCS, DOCS / "en"])
def test_every_signal_has_its_anchor(folder):
    """La scheda di un sito porta a queste ancore: legend.critHref + #gap-<codice>."""
    assert '"#gap-" + x.code' in html("app.js") and 't("legend.critHref")' in html("app.js")
    page = (folder / "algoritmi" / "criticita.md").read_text(encoding="utf-8")
    assert re.findall(r'<a id="gap-(\w+)"></a>', page) == list(SIGNALS)


@pytest.mark.parametrize("folder", [DOCS, DOCS / "en"])
def test_osm_guide_uses_the_tags_the_pipeline_reads(folder):
    from pipeline import osm
    s = (folder / "contribuire.md").read_text(encoding="utf-8")
    for key in osm.DC_KEYS:
        assert f"`{key}=" in s
    assert "`building:levels`" in s and "`power=generator`" in s


@pytest.mark.skipif(not shutil.which("node"), reason="serve Node")
def test_counts_come_from_the_published_data():
    """Sull'istantanea vera: gli stessi siti che la stima usa davvero, contati qui in Python."""
    data = ROOT / "pages" / "data"
    feats = json.loads((data / "sites_IT.geojson").read_text(encoding="utf-8"))["features"]
    js = (f'import {{ declaredCounts }} from {json.dumps((WEB / "gaps.js").as_uri())}; import fs from "node:fs";'
          f'const r = (f) => JSON.parse(fs.readFileSync({json.dumps(str(data))} + "/" + f));'
          'console.log(JSON.stringify([declaredCounts(r("sites_IT.geojson").features, r("summary_IT.json")), declaredCounts([], {})]))')
    r = subprocess.run([shutil.which("node"), "--input-type=module", "-e", js],  # noqa: S603 — comando fisso
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    used = {k: sum((f["properties"].get(b) or {}).get("status") == "used" for f in feats)
            for k, b in (("power", "declared"), ("energy", "declared_energy"))}
    assert json.loads(r.stdout) == [{**used, "total": len(feats)}, {"power": 0, "energy": 0, "total": 0}]
    assert '["power", "energy"].map' in html("manifesto.js") and "f.format(n[k])" in html("manifesto.js")
