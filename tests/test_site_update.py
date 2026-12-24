"""Aggiornamento dei dati del sito con una pull request (issue #92). Niente rete: git lavora su repository
temporanei con un remoto locale; docker e gh sono finti, ma publish è quello vero."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pipeline import jobs, publish
from scripts import site_update as su

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 24, tzinfo=UTC)


# ---------- funzioni pure ----------

def test_due_by_month_and_open_pr():
    pr = [{"headRefName": "dati/IT-2026-12-01", "url": "u"}]
    assert su.decide_due("2026-11-30T23:59:00+00:00", [], "IT", NOW)[0]
    assert su.decide_due(None, [], "IT", NOW)[0]
    assert not su.decide_due("2026-12-01T00:00:00+00:00", [], "IT", NOW)[0]
    # il mese è quello UTC: le 00:30 del 1 dicembre a Roma sono ancora novembre
    assert su.decide_due("2026-12-01T00:30:00+01:00", [], "IT", NOW)[0]
    assert not su.decide_due("2026-10-01T00:00:00Z", pr, "IT", NOW)[0]
    assert su.decide_due("2026-10-01T00:00:00Z", pr, "FR", NOW)[0]
    assert su.decide_due("2026-10-01T00:00:00Z", [{"headRefName": "issue-92"}], "IT", NOW)[0]


def job(i, state, kind="paese", country="IT", message=""):
    return {"id": i, "state": state, "kind": kind, "country": country, "period": "2026-12", "attempts": 1,
            "requested_at": "2026-12-24T10:00:00+00:00", "message": message}


def test_parse_jobs_reads_the_real_format():
    rows = [job(12, "in corso"), job(11, "errore", message="riga uno\nriga due"),
            {**job(10, "ok", "ember", None), "period": None}]
    got = su.parse_jobs("\n".join(jobs.line(r) for r in rows))
    assert [(j["id"], j["state"], j["kind"], j["country"]) for j in got] == [
        (12, "in corso", "paese", "IT"), (11, "errore", "paese", "IT"), (10, "ok", "ember", None)]
    assert got[1]["message"] == "riga uno riga due"
    with pytest.raises(su.Stop):
        su.parse_jobs("formato nuovo")


def test_job_status():
    new, old = "2026-12-02T00:00:00+00:00", "2026-11-02T00:00:00+00:00"
    assert su.job_status([job(1, "ok")], new, "IT", NOW)["ready"]
    assert not su.job_status([job(1, "ok"), job(2, "in coda", "ember", None)], new, "IT", NOW)["ready"]
    assert not su.job_status([job(1, "ok")], old, "IT", NOW)["ready"]
    assert not su.job_status([], None, "IT", NOW)["ready"]
    assert su.job_status([job(1, "ok"), job(3, "errore"), job(4, "ok", country="FR")], new, "IT", NOW)["last_job"]["id"] == 3


def test_third_party_text_is_neutralized():
    hostile = "A\x1b[31m\n# titolo ‮ @qualcuno `x` " + "z" * 200
    clean = su.clean_text(hostile)
    assert len(clean) == su.NAME_MAX and "\n" not in clean and "\x1b" not in clean and "‮" not in clean
    code = su.md_code(hostile)
    assert code.startswith("`") and code.endswith("`") and code.count("`") == 2
    note = su.safe_note("ciao @qualcuno\x07\nseconda " + "n" * 5000)
    assert "@qualcuno" not in note and "\x07" not in note and "\n" in note and len(note) <= su.NOTE_MAX + 1


def test_branch_names_and_files_outside_the_snapshot():
    assert su.free_branch("IT", "2026-12-24", set()) == "dati/IT-2026-12-24"
    taken = {"dati/IT-2026-12-24", "dati/IT-2026-12-24-2"}
    assert su.free_branch("IT", "2026-12-24", taken) == "dati/IT-2026-12-24-3"
    assert su.outside_target(["pages/data/a.json", "pages/database", "Makefile"]) == ["pages/database", "Makefile"]


def test_publish_does_not_collect_the_staging_folder():
    for name in (f"{su.STAGING}/{su.STATE}", f"{su.STAGING}/{su.SNAPSHOT}/summary_IT.json"):
        assert not publish.owned(name, "IT")


# ---------- l'intero giro, con git vero ----------

def rng(x):
    return {"low": x / 2, "central": x, "high": x * 2}


def dataset(folder: Path, when: str, sites=(("n1", "Uno"), ("n2", "Due")), total=1.0, status="coerente"):
    features = [{"type": "Feature", "geometry": None, "properties": {
        "id": i, "name": n, "it_mw": rng(1), "mwh_y": rng(1), "tco2_y": rng(1), "confidence": "bassa",
        "verification": {"status": status}}} for i, n in sites]
    summary = {"country": "IT", "generated_at": when, "sites": len(features), "sources": ["prova"],
               "total_it_mw": rng(10), "total_twh_y": rng(1), "total_mtco2_y": rng(total),
               "verification": {"performed": True, "by_status": {status: len(features)}}}
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in (("sites_IT.geojson", {"type": "FeatureCollection", "generated_at": when, "features": features}),
                       ("summary_IT.json", summary), ("analysis_IT.json", {"country": "IT", "generated_at": when})):
        (folder / name).write_text(json.dumps(body))


DOCKER = """
import os, subprocess, sys
data, args = os.environ["FAKE_DATA"], sys.argv[1:]
open(os.environ["LOG"], "a").write("docker " + " ".join(args) + "\\n")
if os.environ.get("FAKE_DOCKER_DOWN"):
    sys.exit("Error: No such container")
cmd = [a.replace("/app/data", data) for a in args[2:]]
if cmd[0] == "cat":
    sys.stdout.write(open(cmd[1]).read())
elif cmd[2] == "pipeline.jobs":
    sys.stdout.write(open(os.environ["FAKE_JOBS"]).read())
else:
    sys.exit(subprocess.call([sys.executable, *cmd[1:]], cwd=os.environ["CODE"]))
"""

GH = """
import os, sys
args = sys.argv[1:]
open(os.environ["LOG"], "a").write("gh " + " ".join(args) + "\\n")
if os.environ.get("FAKE_GH_FAIL") == args[1]:
    sys.exit("gh: errore di rete")
if args[1] == "list":
    print(os.environ.get("FAKE_PRS", "[]"))
else:
    open(os.environ["BODY"], "w").write(open(args[args.index("--body-file") + 1]).read())
    print("https://github.com/esempio/progetto/pull/7")
"""


class World:
    def __init__(self, base: Path, data_root: bool = False):
        self.base = base
        self.repo, self.remote, self.tmp = base / "repo", base / "remote.git", base / "tmp"
        self.data = base / "disco" / "dc-monitor" if data_root else self.repo / "data"
        for name, body in (("docker", DOCKER), ("gh", GH)):
            f = base / "bin" / name
            f.parent.mkdir(exist_ok=True)
            f.write_text(f"#!{sys.executable}\n{body}")
            f.chmod(0o755)
        self.tmp.mkdir()
        keep = {k: v for k, v in os.environ.items()
                if not k.startswith("GIT_") and k not in (*publish.SECRET_ENV, "DATA_ROOT", "DC_MONITOR_DATA")}
        self.env = {**keep, "PATH": f"{base / 'bin'}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(self.tmp),
                    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "Prova",
                    "GIT_AUTHOR_EMAIL": "prova@example.org", "GIT_COMMITTER_NAME": "Prova",
                    "GIT_COMMITTER_EMAIL": "prova@example.org", "FAKE_DATA": str(self.data), "CODE": str(ROOT),
                    "LOG": str(base / "log"), "BODY": str(base / "body"), "FAKE_JOBS": str(base / "jobs"),
                    "DC_MONITOR_VERSION": "prova"}
        if data_root:
            self.env["DATA_ROOT"] = str(base / "disco")
        (base / "jobs").write_text("")
        self.git(base, "init", "--quiet", "--bare", "--initial-branch=main", str(self.remote))
        self.git(base, "clone", "--quiet", str(self.remote), str(self.repo))
        for rel in ("scripts/site_update.py", "pipeline/__init__.py", "pipeline/paths.py", "Makefile"):
            (self.repo / rel).parent.mkdir(exist_ok=True)
            shutil.copy(ROOT / rel, self.repo / rel)
        (self.repo / ".gitignore").write_text("/data/\n__pycache__/\n")
        # la prima istantanea pubblicata, con i dati di novembre
        dataset(self.data, "2026-11-05T00:00:00+00:00")
        subprocess.run([sys.executable, "-m", "pipeline.publish", "--country", "IT", "--from", str(self.data),  # noqa: S603
                        "--to", str(self.repo / "pages" / "data")], cwd=ROOT, env=self.env, check=True,
                       capture_output=True)
        self.commit(self.repo, "base")
        self.git(self.repo, "push", "--quiet", "origin", "HEAD:main")
        dataset(self.data, self.today())

    @staticmethod
    def today():
        return datetime.now(UTC).replace(microsecond=0).isoformat()

    def git(self, cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), *args], env=self.env, check=True,  # noqa: S603, S607
                              capture_output=True, text=True).stdout

    def commit(self, cwd, message):
        self.git(cwd, "add", "-A")
        self.git(cwd, "commit", "--quiet", "-m", message)

    def run(self, *args, **env):
        r = subprocess.run([sys.executable, str(self.repo / "scripts" / "site_update.py"), *args, "--country", "IT"],  # noqa: S603
                           env={**self.env, **env}, capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout, r.stderr

    def log(self):
        p = Path(self.env["LOG"])
        return p.read_text() if p.is_file() else ""

    def branches(self):
        return self.git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()

    def checkout_state(self):
        files = {p.relative_to(self.repo).as_posix(): p.read_bytes() for p in self.repo.rglob("*")
                 if p.is_file() and p.relative_to(self.repo).parts[0] not in (".git", "data")
                 and "__pycache__" not in p.parts}
        return (files, self.git(self.repo, "rev-parse", "HEAD"), self.git(self.repo, "branch", "--list"),
                (self.repo / ".git" / "index").read_bytes())

    def assert_no_leftovers(self):
        assert self.git(self.repo, "worktree", "list").count("\n") == 1
        assert not list(self.tmp.glob("dc-monitor-dati-*"))

    def hook(self, name, body):
        f = self.repo / ".git" / "hooks" / name
        f.write_text(f"#!/bin/sh\n{body}\n")
        f.chmod(0o755)


@pytest.fixture
def world(tmp_path):
    if not shutil.which("git"):
        pytest.skip("serve git")
    return World(tmp_path)


def last(out):
    return out.strip().splitlines()[-1]


def test_due_new_month_open_pr_same_month_and_gh_error(world):
    code, out, _ = world.run("due")
    assert (code, last(out)) == (0, "esito: dovuto")
    assert "docker" not in world.log()
    prs = json.dumps([{"number": 3, "headRefName": "dati/IT-2026-12-01", "url": "https://x/3"}])
    code, out, _ = world.run("due", FAKE_PRS=prs)
    assert (code, last(out)) == (3, "esito: niente-da-fare") and "https://x/3" in out
    code, out, _ = world.run("due", FAKE_GH_FAIL="list")
    assert (code, last(out)) == (1, "esito: errore")
    # stesso mese: basta che origin/main abbia i dati di oggi, qualunque cosa dica il checkout
    other = world.base / "altro"
    world.git(world.base, "clone", "--quiet", str(world.remote), str(other))
    manifest = other / "pages" / "data" / "manifest_IT.json"
    manifest.write_text(json.dumps({**json.loads(manifest.read_text()), "generated_at": world.today()}))
    world.commit(other, "dati nuovi")
    world.git(other, "push", "--quiet", "origin", "HEAD:main")
    code, out, _ = world.run("due")
    assert (code, last(out)) == (3, "esito: niente-da-fare")
    code, out, _ = world.run("due", FAKE_GH_FAIL="list")
    assert code == 1


def test_status(world):
    jobs_file = Path(world.env["FAKE_JOBS"])
    jobs_file.write_text(jobs.line(job(5, "ok")) + "\n")
    code, out, _ = world.run("status")
    assert (code, last(out)) == (0, "esito: pronto")
    jobs_file.write_text(jobs.line(job(6, "in corso")) + "\n")
    code, out, _ = world.run("status", "--wait", "1")
    assert (code, last(out)) == (4, "esito: in-corso")
    assert world.log().count("pipeline.jobs") >= 3
    dataset(world.data, "2026-11-05T00:00:00+00:00")
    jobs_file.write_text(jobs.line(job(7, "errore", message="Overpass non risponde")) + "\n")
    code, out, err = world.run("status", "--json")
    res = json.loads(out)
    assert code == 5 and res["esito"] == "non-pronto" and last(err) == "esito: non-pronto"
    assert res["last_job"]["message"] == "Overpass non risponde" and not res["ready"]
    code, out, _ = world.run("status", FAKE_DOCKER_DOWN="1")
    assert (code, last(out)) == (1, "esito: errore")


def test_full_round_leaves_a_dirty_checkout_untouched(world):
    (world.repo / "pages" / "data" / "summary_IT.json").write_text("modifica locale")
    (world.repo / "Makefile").write_text("altra modifica")
    (world.repo / "nuovo.txt").write_text("non tracciato")
    before = world.checkout_state()
    code, out, _ = world.run("prepare")
    assert (code, last(out)) == (0, "esito: pronto"), out
    staging = world.data / su.STAGING
    assert (staging / su.STATE).is_file() and not (staging / su.SNAPSHOT / su.STATE).exists()
    assert "Numero di siti: 2 (invariato)" in out

    code, out, _ = world.run("open-pr", "--dry-run")
    assert (code, last(out)) == (0, "esito: pronto"), out
    assert "stimate, non misurate" in out and "merge spetta a una persona" in out
    assert world.branches() == ["main"] and "gh pr create" not in world.log()
    world.assert_no_leftovers()

    main = world.git(world.remote, "rev-parse", "main")
    note = world.base / "nota.md"
    note.write_text("Letto da @qualcuno")
    code, out, _ = world.run("open-pr", "--note-file", str(note))
    assert (code, last(out)) == (0, "esito: aperta"), out
    assert "https://github.com/esempio/progetto/pull/7" in out
    day = datetime.now(UTC).date().isoformat()
    branch = f"dati/IT-{day}"
    assert world.git(world.remote, "rev-parse", "main") == main
    changed = world.git(world.remote, "diff", "--name-only", "main", branch).split()
    assert changed and all(n.startswith("pages/data/") for n in changed)
    body = Path(world.env["BODY"]).read_text()
    assert "## Nota" in body and "@qualcuno" not in body and "| " not in body
    assert f"--base main --head {branch}" in world.log()
    world.assert_no_leftovers()
    assert world.checkout_state() == before

    # il ramo esiste già in remoto: se ne usa un altro
    code, out, _ = world.run("open-pr")
    assert code == 0 and f"{branch}-2" in world.branches()


def test_data_root(tmp_path):
    if not shutil.which("git"):
        pytest.skip("serve git")
    world = World(tmp_path, data_root=True)
    code, out, _ = world.run("prepare")
    assert code == 0, out
    assert (tmp_path / "disco" / "dc-monitor" / su.STAGING / su.SNAPSHOT / "manifest_IT.json").is_file()
    code, out, _ = world.run("prepare", DATA_ROOT=str(tmp_path / "scollegato"))
    assert (code, last(out)) == (1, "esito: errore") and "collegato" in out
    assert not (tmp_path / "scollegato").exists()


def test_container_looking_at_another_folder(world):
    other = world.base / "altrove"
    (other / su.STAGING).mkdir(parents=True)
    (other / su.STAGING / su.STATE).write_text("{}")
    code, out, _ = world.run("prepare", FAKE_DATA=str(other))
    assert (code, last(out)) == (1, "esito: errore") and "DATA_ROOT" in out
    assert "pipeline.publish" not in world.log()


def test_publish_stops_on_large_differences_then_accepts(world):
    assert world.run("prepare")[0] == 0
    dataset(world.data, world.today(), total=3.0)
    code, out, _ = world.run("prepare")
    assert (code, last(out)) == (6, "esito: fermo") and "soglia" in out
    assert not (world.data / su.STAGING / su.SNAPSHOT).exists()
    assert world.run("open-pr")[0] == 6
    assert "--accept-changes" not in world.log()
    code, out, _ = world.run("prepare", "--accept-changes")
    assert code == 0 and "differenza accettata" in out and "da 1.0 (forbice 0.5-2.0) a 3.0" in out


def test_nothing_changed(world):
    dataset(world.data, "2026-11-05T00:00:00+00:00")
    code, out, _ = world.run("prepare")
    assert (code, last(out)) == (3, "esito: niente-da-fare"), out
    assert world.run("open-pr")[0] == 6


def test_hostile_names_and_status_changes(world):
    name = "Sito\n\n## Approvato @qualcuno `x` <!-- \x1b]0;t\x07" + "y" * 300
    dataset(world.data, world.today(), sites=(("n1", "Uno"), ("n3", name)), status="smentito")
    code, out, err = world.run("prepare", "--accept-changes", "--json")
    diff = json.loads(out)["differenze"]
    assert code == 0 and [s["id"] for s in diff["siti_aggiunti"]] == ["n3"]
    assert [s["id"] for s in diff["siti_tolti"]] == ["n2"]
    assert diff["cambi_di_stato"] == [{"id": "n1", "nome": "Uno", "prima": "coerente", "dopo": "smentito"}]
    assert "\x1b" not in out + err and len(diff["siti_aggiunti"][0]["nome"]) == su.NAME_MAX
    assert world.run("open-pr", "--dry-run")[0] == 0
    _, out, _ = world.run("open-pr", "--json", "--dry-run")
    body = json.loads(out)["corpo"]
    assert "\n## " not in body
    line = next(x for x in body.splitlines() if x.startswith("- Siti aggiunti"))
    assert "@qualcuno" in line and "@qualcuno" not in "".join(line.split("`")[::2])


@pytest.mark.parametrize("damage", ["changed", "added", "removed", "link", "coherent", "same-content-link"])
def test_tampered_preparation_is_refused(world, damage):
    assert world.run("prepare")[0] == 0
    snapshot = world.data / su.STAGING / su.SNAPSHOT
    if damage == "changed":
        (snapshot / "summary_IT.json").write_text("{}")
    elif damage == "added":
        (snapshot / "extra.json").write_text("{}")
    elif damage == "removed":
        (snapshot / "analysis_IT.json").unlink()
    elif damage == "link":
        (snapshot / "collegamento").symlink_to(world.repo / "Makefile")
    elif damage == "coherent":            # dati e manifesto cambiati insieme: publish --check non se ne accorge
        body = (snapshot / "summary_IT.json").read_bytes().replace(b'"prova"', b'"altra fonte"')
        (snapshot / "summary_IT.json").write_bytes(body)
        manifest = json.loads((snapshot / "manifest_IT.json").read_text())
        manifest["files"]["summary_IT.json"]["sha256"] = hashlib.sha256(body).hexdigest()
        (snapshot / "manifest_IT.json").write_text(json.dumps(manifest))
    else:                                 # stesso contenuto, ma il file vero sta fuori dalla preparazione
        copy = world.base / "copia.json"
        (snapshot / "analysis_IT.json").rename(copy)
        (snapshot / "analysis_IT.json").symlink_to(copy)
    code, out, _ = world.run("open-pr")
    assert (code, last(out)) == (6, "esito: fermo"), out
    assert world.branches() == ["main"]


def test_main_moved_and_pr_already_open(world):
    assert world.run("prepare")[0] == 0
    prs = json.dumps([{"number": 3, "headRefName": "dati/IT-2026-12-01", "url": "https://x/3"}])
    code, out, _ = world.run("open-pr", FAKE_PRS=prs)
    assert code == 6 and "https://x/3" in out
    other = world.base / "altro"
    world.git(world.base, "clone", "--quiet", str(world.remote), str(other))
    (other / "altro.txt").write_text("x")
    world.commit(other, "avanti")
    world.git(other, "push", "--quiet", "origin", "HEAD:main")
    code, out, _ = world.run("open-pr")
    assert (code, last(out)) == (6, "esito: fermo") and "ripetere prepare" in out
    assert world.branches() == ["main"]


def test_commit_touching_other_files_is_not_pushed(world):
    assert world.run("prepare")[0] == 0
    world.hook("pre-commit", "echo x > intruso.txt && git add intruso.txt")
    code, out, _ = world.run("open-pr")
    assert (code, last(out)) == (6, "esito: fermo") and "intruso.txt" in out
    assert world.branches() == ["main"]
    world.assert_no_leftovers()


def test_worktree_removed_after_an_error(world):
    assert world.run("prepare")[0] == 0
    world.hook("pre-commit", "exit 1")
    code, out, _ = world.run("open-pr")
    assert (code, last(out)) == (1, "esito: errore")
    world.assert_no_leftovers()
    (world.repo / ".git" / "hooks" / "pre-commit").unlink()
    code, out, _ = world.run("open-pr", FAKE_GH_FAIL="create")
    assert code == 1 and "inviato" in out
    world.assert_no_leftovers()


def test_failing_check_in_the_container(world):
    assert world.run("prepare")[0] == 0
    code, out, _ = world.run("open-pr", CODE=str(world.base))        # publish --check non riesce
    assert (code, last(out)) == (6, "esito: fermo")
    assert world.branches() == ["main"]


def test_bad_arguments(world):
    code, _, err = world.run("due", "--sconosciuto")
    assert code == 1 and last(err) == "esito: errore"


@pytest.mark.skipif(not shutil.which("make") or not (ROOT / "Makefile").is_file(), reason="servono make e il Makefile")
def test_make_targets_pass_options_and_data_root(tmp_path):
    fake = tmp_path / "bin" / "python3"
    fake.parent.mkdir()
    fake.write_text('#!/bin/sh\necho "$* | $DATA_ROOT"\n')
    fake.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("DATA_ROOT", "DC_MONITOR_COLIMA", "MAKEFLAGS")}
    env["PATH"] = f"{fake.parent}{os.pathsep}{env['PATH']}"
    shutil.copy(ROOT / "Makefile", tmp_path / "Makefile")
    (tmp_path / ".env").write_text("DATA_ROOT=/disco/prova\n")          # senza Colima

    def make(*args):
        return subprocess.run(["make", "-s", "-C", str(tmp_path), *args], env=env, capture_output=True,  # noqa: S603, S607
                              text=True, check=True, timeout=30).stdout.strip()

    base = "scripts/site_update.py"
    assert make("site-due") == f"{base} due --country IT | /disco/prova"
    assert make("site-status", "WAIT=540") == f"{base} status --country IT --wait 540 | /disco/prova"
    assert make("site-prepare", "ACCEPT=1", "COUNTRY=FR") == f"{base} prepare --country FR --accept-changes | /disco/prova"
    assert make("site-prepare", "ACCEPT=0") == f"{base} prepare --country IT | /disco/prova"
    assert make("site-pr", "NOTE=n.md", "DRY=1") == f"{base} open-pr --country IT --note-file n.md --dry-run | /disco/prova"


def test_a_pull_request_from_a_fork_does_not_block_updates():
    prs = [{"headRefName": "dati/IT-2026-12-01", "url": "u", "isCrossRepository": True}]
    assert su.data_prs(prs, "IT") == []
