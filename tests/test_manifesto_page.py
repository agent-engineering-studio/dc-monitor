"""Pagina Manifesto e rimandi dai vecchi indirizzi (issue #128): due lingue allineate, un solo testo, nessuno script."""
import json
import re
import shutil
import subprocess
from html import unescape
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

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
    assert not hits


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
    assert "declaredCounts(scope(), s)" in html("app.js") and "declaredCounts(feats, s)" in html("cosa-manca.js")


# ---------- testo generale da condividere (issue #178) ----------

def part(lang, name):
    return re.search(rf'<section id="{name}">(.*?)</section>', html(PAGES[lang]), re.S).group(1)


@pytest.mark.parametrize("lang", ["it", "en"])
def test_every_duty_links_its_law_and_requests_stay_apart(lang):
    law, asks = part(lang, "law"), part(lang, "who") + part(lang, "ask")
    for item in re.findall(r"<li>(.*?)</li>", law):
        assert 'href="https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:' in item, item
    assert "27 dicembre 2026" in law or "27 December 2026" in law
    assert "normattiva" not in asks and not re.search("chiediamo|we ask", law, re.I)


@pytest.mark.parametrize("lang", ["it", "en"])
def test_regions_are_examples_for_the_others(lang):
    s = part(lang, "examples")
    assert all("https://" in x for x in re.findall(r"<li>(.*?)</li>", s))
    assert ("Chiediamo alle altre Regioni di fare lo stesso" if lang == "it" else "We ask the other Regions to do the same") in s
    assert ("30 novembre 2026" if lang == "it" else "30 November 2026") in s        # modifiche non lette: si dice


@pytest.mark.parametrize("lang", ["it", "en"])
def test_share_buttons_carry_one_text(lang):
    """X, Facebook, LinkedIn e mail (issue #182): collegamenti semplici, un solo testo, entro il limite di X."""
    address, share = WIKI + "mappa/" + PAGES[lang], part(lang, "share")
    text = re.search(r'<meta property="og:description" content="([^"]+)">', html(PAGES[lang])).group(1)
    links = [urlsplit(unescape(u)) for u in re.findall(r'<a class="button" href="([^"]+)"', share)]
    assert [x.netloc or x.scheme for x in links] == ["x.com", "www.facebook.com", "www.linkedin.com", "mailto"]
    x, facebook, linkedin, mail = ({k: v[0] for k, v in parse_qs(u.query).items()} for u in links)
    assert x == {"text": text, "url": address} and facebook == {"u": address}
    assert linkedin["text"] == f"{text} {address}" and mail["body"].split() == [*text.split(), address] and mail["subject"]
    assert len(text) + 1 + 23 <= 280 and not re.search(r"CO₂|tonn", text)          # per X ogni indirizzo vale 23 caratteri
    assert "<script" not in html(PAGES[lang]) and "<blockquote" not in share and "creativecommons.org/licenses/by/4.0/" in share


@pytest.mark.parametrize("lang", ["it", "en"])
def test_a_shared_link_has_title_text_and_image(lang):
    meta = dict(re.findall(r'<meta property="(og:[\w:]+)" content="([^"]+)">', html(PAGES[lang])))
    assert meta["og:url"] == WIKI + "mappa/" + PAGES[lang] and meta["og:title"] and meta["og:description"]
    assert meta["og:image"] == WIKI + f"mappa/img/manifesto-{lang}.jpg" and (WEB / "img" / f"manifesto-{lang}.jpg").is_file()
