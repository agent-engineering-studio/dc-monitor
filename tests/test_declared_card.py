"""Testi della scheda per una potenza dichiarata (issue #103, caso E): esegue web/declared.js con Node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "web"
NOVIGLIO = {"status": "excluded", "reason": "obiettivo_di_progetto", "value_type": "obiettivo", "cap": False,
            "cap_reason": "minimo_annunciato", "bound_kind": "inferiore", "it_mw": 48}
ENI = {"status": "excluded", "reason": "potenza_a_regime", "value_type": "a_regime", "cap": True, "cap_reason": None,
       "bound_kind": "superiore", "it_mw": 30}
FREE = {"capped_at_mw": None, "range_limit_mw": None}


def old(d):
    """Lo stesso dato in un'istantanea pubblicata prima della #103: tutto era un tetto, senza semantica."""
    return {k: v for k, v in d.items() if k not in ("bound_kind", "cap_reason")} | {"cap": True}


CASES = [
    ("noviglio", NOVIGLIO, FREE, "declared.target", None, "declared.atLeast",
     ["declaredReason.obiettivo_di_progetto", "declaredCap.minimo_annunciato"]),
    ("eni", ENI, {"capped_at_mw": 30, "range_limit_mw": 30}, "declared.cap", "calib.capped", "declared.upTo", ["declared.capNote"]),
    ("solo la forbice", ENI, {"capped_at_mw": None, "range_limit_mw": 30}, "declared.cap", "calib.rangeLimited",
     "declared.upTo", ["declared.capNote"]),
    ("massimo sopra la stima", ENI, FREE, "declared.capLoose", None, "declared.upTo", ["declared.capNote"]),
    # istantanea vecchia: mai «massimo», e mai «non usato» accanto a una stima fermata
    ("noviglio vecchio", old(NOVIGLIO), {"capped_at_mw": 48}, "declared.oldCap", "calib.cappedOld", "declared.plain", []),
    ("eni vecchio", old(ENI), {"capped_at_mw": 30}, "declared.oldCap", "calib.cappedOld", "declared.plain", []),
    ("installata", {**ENI, "status": "used", "reason": None, "value_type": "installata", "cap": False, "bound_kind": "puntuale"},
     None, "declared.used", None, "declared.plain", []),
    ("una fase", {**ENI, "cap": False, "cap_reason": "perimetro_diverso"}, FREE, "declared.excluded", None, "declared.upTo",
     ["declaredReason.potenza_a_regime", "declaredCap.perimetro_diverso"]),
]


def test_card_texts():
    node = shutil.which("node")
    if not node:
        pytest.skip("serve Node")
    script = ("import(process.argv[1]).then((m) => console.log(JSON.stringify("
              "JSON.parse(process.argv[2]).map(([d, c]) => m.declaredView(d, c)))))")
    r = subprocess.run([node, "-e", script, (WEB / "declared.js").as_uri(), json.dumps([c[1:3] for c in CASES])],  # noqa: S603
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    texts = [json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("it", "en")]
    for (name, d, _, title, limit, value, notes), v in zip(CASES, json.loads(r.stdout), strict=True):
        assert (v["title"], (v["limit"] or {}).get("key"), v["value"], v["notes"]) == (title, limit, value, notes), name
        assert v["installedUnknown"] is (d["status"] != "used"), name
        for key in filter(None, (title, limit, value, *notes)):
            assert all(key in t for t in texts), key
