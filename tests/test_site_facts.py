"""Frasi della scheda (issue #113): esegue web/facts.js con Node e controlla che ogni chiave abbia un testo."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
IT, EN = (json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("it", "en"))


def check(building, air):
    return {"building": {"result": building}, "no2": {"result": air}}


FULL = {"kind": "building", "operator": "X", "onsite_generation": {"by_class": {"combustione": 1}}, "declared": {"status": "used"}}
CASES = [
    ({**FULL, "verification": check("compatibile", "nessuna_anomalia")},
     ["say.building.compatibile", "say.air.nessuna_anomalia", "say.notProof"], ["say.unknown.energy"]),
    # un punto senza gestore, con una potenza dichiarata che non è usata nella stima
    ({"kind": "point", "operator": None, "onsite_generation": None, "declared": {"status": "excluded"},
      "verification": check("non_verificabile", "non_verificabile")},
     ["say.building.non_verificabile", "say.air.non_verificabile", "say.notProof"],
     ["say.unknown.power", "say.unknown.energy", "say.unknown.size", "say.unknown.operator", "say.unknown.generators"]),
    ({**FULL, "verification": check("non_costruito", "anomalia")},
     ["say.building.non_costruito", "say.air.anomalia", "say.notProof"], ["say.unknown.energy"]),
    # accanto c'è solo una centrale di rete: dei generatori del sito non si sa nulla
    ({**FULL, "onsite_generation": {"by_class": {}, "nearby_grid_plants": [{}]}, "verification": None},
     ["say.notRun"], ["say.unknown.energy", "say.unknown.generators"]),
    ({**FULL, "verification": None}, ["say.notRun"], ["say.unknown.energy"]),
]


def test_card_sentences():
    node = shutil.which("node")
    if not node:
        pytest.skip("serve Node")
    script = ("import(process.argv[1]).then((m) => console.log(JSON.stringify("
              "JSON.parse(process.argv[2]).map((p) => m.siteFacts(p, 'IT')).concat([m.siteFacts({}, 'GB')]))))")
    r = subprocess.run([node, "-e", script, (WEB / "facts.js").as_uri(), json.dumps([c[0] for c in CASES])],  # noqa: S603
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    *site, abroad = json.loads(r.stdout)
    assert abroad["who"] == "say.whoElsewhere" and "say.whoElsewhere" in IT      # fuori dall'UE l'obbligo non vale
    for got, (_, seen, unknown) in zip(site, CASES, strict=True):
        assert got == {"seen": seen, "unknown": unknown, "who": "say.who"}
        assert set(seen + unknown) <= set(IT) & set(EN)


def test_every_check_result_has_a_sentence_and_none_confirms_the_estimate():
    src = (WEB.parent / "pipeline" / "verify.py").read_text(encoding="utf-8")
    for prefix, values in (("say.building.", ("compatibile", "non_costruito", "non_verificabile")),
                           ("say.air.", ("nessuna_anomalia", "anomalia", "non_verificabile"))):
        for v in values:
            assert f'"{v}"' in src and prefix + v in IT and prefix + v in EN
    # NDVI basso vuol dire costruito o suolo nudo: la frase non può promettere un edificio finito
    assert "cantiere" in IT["say.building.compatibile"] and "construction site" in EN["say.building.compatibile"]
    assert "non conferma la stima" in IT["say.notProof"] and "does not confirm the estimate" in EN["say.notProof"]


def test_total_says_estimate_and_that_nothing_is_measured():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    top = html[:html.index('<details id="more"')]
    assert 'data-i18n="headline.estimate"' in top and 'id="mt-range"' in top and 'id="mt-measured"' in top
    assert re.search(r"Nessun sito.*0 su \{n\}", IT["headline.measured"])
