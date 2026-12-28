"""Tutti i test in parti parallele, con lo stesso esito di «python -m pytest -q» (issue #206).

    python scripts/run_tests.py            # --parts N per cambiare il numero di parti

I test saltati sono elencati con il motivo: non sono stati provati.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET  # noqa: S405 - legge solo i risultati scritti qui da pytest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS = max(1, min(6, (os.cpu_count() or 2) // 2))      # metà dei processori: il computer resta utilizzabile
# i test di PostGIS usano la stessa banca dati e la svuotano: devono stare in un blocco solo
BLOCKS = 4      # blocchi per parte: chi finisce prima ne prende un altro, perché la dimensione non dice la durata
SHARED = ("DC_MONITOR_TEST_DATABASE_URL", "test_store")


@dataclass
class Result:
    passed: dict = field(default_factory=dict)
    failed: dict = field(default_factory=dict)
    skipped: dict = field(default_factory=dict)
    output: str = ""        # uscita dei soli blocchi non riusciti
    ok: bool = True


def split(files, parts):
    """Divide i file in blocchi di dimensione simile, tenendo insieme quelli che usano la stessa banca dati."""
    texts = {f: f.read_text(encoding="utf-8") for f in files}
    shared = [f for f in files if any(s in texts[f] for s in SHARED)]
    groups = ([shared] if shared else []) + [[f] for f in files if f not in shared]
    out = [[] for _ in range(parts)]
    for group in sorted(groups, key=lambda g: (-sum(len(texts[f]) for f in g), g)):
        min(out, key=lambda part: sum(len(texts[f]) for f in part)).extend(group)
    return [sorted(p) for p in out if p]


def read_report(path, result):
    for case in ET.parse(path).getroot().iter("testcase"):  # noqa: S314 - file scritto qui da pytest
        name = f"{case.get('classname')}::{case.get('name')}"
        bad = [c for c in case if c.tag in ("failure", "error")]
        skip = case.find("skipped")
        if bad:
            result.failed[name] = bad[0].get("message", "")
        elif skip is not None:
            result.skipped[name] = skip.get("message", "")
        else:
            result.passed[name] = ""


def run(root=ROOT, parts=PARTS):
    files = sorted((Path(root) / "tests").rglob("test_*.py"))
    result = Result()
    if not files:
        return Result(output="nessun file di test trovato", ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        def one(item):
            i, part = item
            return subprocess.run(  # noqa: S603 - comando fisso, file trovati in tests/
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={tmp}/base{i}",
                 f"--junitxml={tmp}/{i}.xml", *(str(f.relative_to(root)) for f in part)],
                cwd=root, capture_output=True, text=True, check=False)
        groups = split(files, parts * BLOCKS)
        with ThreadPoolExecutor(parts) as pool:
            done = list(pool.map(one, enumerate(groups)))
        for i, proc in enumerate(done):
            report = Path(tmp) / f"{i}.xml"
            if report.exists():
                read_report(report, result)
            # 5 = nessun test nei file di questo blocco
            if proc.returncode not in (0, 5) or not report.exists():
                result.ok = False
                result.output += proc.stdout + proc.stderr
    result.ok = result.ok and not result.failed and bool(result.passed)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--parts", type=int, default=PARTS)
    parts = max(1, parser.parse_args().parts)
    start = time.monotonic()
    result = run(ROOT, parts)
    if not result.ok:
        print(result.output)
    for reason, n in Counter(result.skipped.values()).most_common():
        print(f"non provati: {n} ({reason})")
    for name in result.failed:
        print(f"FALLITO {name}")
    print(f"{len(result.passed)} passati, {len(result.failed)} falliti, {len(result.skipped)} saltati "
          f"in {time.monotonic() - start:.0f} s: {'riuscito' if result.ok else 'NON riuscito'}")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
