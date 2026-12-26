"""Modello Word della richiesta (issue #113): i file pubblicati vengono dallo script e le due lingue si corrispondono."""
import json
import re
import zipfile
from pathlib import Path
from xml.dom import minidom

from scripts import request_template as rt

WEB = Path(__file__).resolve().parent.parent / "web"


def read(path):
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n).decode("utf-8") for n in z.namelist()}


def test_published_files_come_from_the_script(tmp_path):
    for lang, t in rt.TEXTS.items():
        got = read(rt.OUT / t["file"])
        assert got == read(rt.write(lang, tmp_path)), "python -m scripts.request_template"
        for xml in got.values():
            minidom.parseString(xml)  # noqa: S318  (file scritto da noi)


def test_languages_have_the_same_structure():
    it, en = rt.TEXTS["it"], rt.TEXTS["en"]
    assert it.keys() == en.keys()
    for k in it:
        assert type(it[k]) is type(en[k]) and (isinstance(it[k], str) or len(it[k]) == len(en[k])), k
    assert sum(rt.WIDTHS) == 11906 - 2 * 1134


def test_parts_to_complete_are_highlighted_and_never_filled():
    xml = rt.runs("A: [ente] & altri")
    assert xml.count("highlight") == 1 and "[ente]" in xml and "&amp;" in xml
    for t in rt.TEXTS.values():
        flat = json.dumps(t, ensure_ascii=False)
        assert not re.search(r"[\w.]+@[\w.]+", flat)          # nessun recapito nel modello
        assert all(len(r) == 2 for r in t["rows"])


def test_gaps_page_links_the_template_in_both_languages():
    html = (WEB / "lacune.html").read_text(encoding="utf-8")
    assert 'data-i18n-href="gaps.templateHref"' in html and "download" in html
    for lang, t in rt.TEXTS.items():
        words = json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
        assert words["gaps.templateHref"] == "templates/" + t["file"] and (WEB / words["gaps.templateHref"]).is_file()
