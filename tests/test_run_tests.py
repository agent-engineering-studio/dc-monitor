"""Suite in parti parallele (issue #206): stesso esito di pytest, e nessun successo se qualcosa non è partito."""
import pytest

from scripts import run_tests

FILES = {
    "test_a.py": "def test_ok(): pass\ndef test_ok2(): pass\n",
    "test_b.py": "import pytest\n@pytest.mark.skip(reason='serve il disco')\ndef test_no(): pass\n",
    "test_vuoto.py": "X = 1\n",
}


def project(tmp_path, **more):
    (tmp_path / "tests").mkdir()
    for name, text in {**FILES, **more}.items():
        (tmp_path / "tests" / name).write_text(text)
    return tmp_path


def test_every_file_is_in_one_block_and_the_database_in_one_only(tmp_path):
    files = [tmp_path / f"test_{i}.py" for i in range(9)]
    for i, f in enumerate(files):
        f.write_text("from tests.test_store import DB\n" if i in (2, 7) else "x" * 50 * i)
    blocks = run_tests.split(files, 4)
    assert sorted(f for b in blocks for f in b) == files and len(blocks) == 4
    assert [b for b in blocks if files[2] in b] == [b for b in blocks if files[7] in b]


def test_the_tests_that_use_postgis_are_kept_together():
    files = sorted((run_tests.ROOT / "tests").glob("test_*.py"))
    using = {f for f in files if "test_store" in f.read_text() and f.name != "test_run_tests.py"}
    assert len(using) >= 3 and any(using <= set(b) for b in run_tests.split(files, 24))


def test_passed_and_skipped_with_their_reason(tmp_path):
    r = run_tests.run(project(tmp_path), 2)
    assert (r.ok, len(r.passed), list(r.skipped.values())) == (True, 2, ["serve il disco"])


@pytest.mark.parametrize("text", ["def test_ko(): assert 1 == 2\n", "import modulo_che_non_esiste\n", "import os\nos._exit(0)\n"])
def test_a_failure_or_a_crash_is_never_a_success(tmp_path, text):
    r = run_tests.run(project(tmp_path, **{"test_c.py": text}), 2)
    assert not r.ok


def test_no_tests_is_not_a_success(tmp_path):
    assert not run_tests.run(tmp_path, 2).ok
