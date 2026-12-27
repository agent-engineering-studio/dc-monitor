"""Aggiornamento dei dati del sito con una pull request (issue #92). Niente rete: git lavora su repository
temporanei con un remoto locale; docker e gh sono finti, ma publish è quello vero."""
import hashlib
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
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
    return {"id": i, "state": state, "kind": kind, "country": country, "period": "2026-12", "attempts": 0 if state == "in coda" else 1,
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
elif cmd[2:4] == ["pipeline.jobs", "add"]:
    pass
elif cmd[2] == "pipeline.jobs":
    sys.stdout.write(open(os.environ["FAKE_JOBS"]).read())
else:
    sys.exit(subprocess.call([sys.executable, "-S", *cmd[1:]], cwd=os.environ["CODE"]))
"""

GH = """
import os, sys
args = sys.argv[1:]
open(os.environ["LOG"], "a").write("gh " + " ".join(args) + "\\n")
made = os.environ["BODY"] + ".creata"
if os.environ.get("FAKE_GH_FAIL") == args[1]:
    if os.environ.get("FAKE_GH_CREATED"):
        open(made, "w").write(args[args.index("--head") + 1])
    sys.exit("gh: errore di rete")
if args[1] == "list" and os.path.exists(made):
    print('[{"number": 9, "headRefName": "%s", "url": "https://x/pull/9"}]' % open(made).read())
elif args[1] == "list":
    print(os.environ.get("FAKE_PRS", "[]"))
else:
    open(os.environ["BODY"], "w").write(open(args[args.index("--body-file") + 1]).read())
    print("https://github.com/esempio/progetto/pull/7")
"""


class World:
    def paths(self, base: Path, data_root: bool):
        self.base = base
        self.repo, self.remote, self.tmp = base / "repo", base / "remote.git", base / "tmp"
        self.data = base / "disco" / "dc-monitor" if data_root else self.repo / "data"

    def copy(self, base: Path) -> "World":
        shutil.copytree(self.base, base, symlinks=True, dirs_exist_ok=True)
        new = World.__new__(World)
        new.paths(base, False)
        new.env = {k: v.replace(str(self.base), str(base)) for k, v in self.env.items()}
        new.git(new.repo, "remote", "set-url", "origin", str(new.remote))
        return new

    def __init__(self, base: Path, data_root: bool = False):
        self.paths(base, data_root)
        for name, body in (("docker", DOCKER), ("gh", GH)):
            f = base / "bin" / name
            f.parent.mkdir(exist_ok=True)
            f.write_text(f"#!{sys.executable} -S\n{body}")    # -S: avvio più rapido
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
        r = subprocess.run([sys.executable, "-S", str(self.repo / "scripts" / "site_update.py"), *args, "--country", "IT"],  # noqa: S603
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


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    """Repository, remoto e prima istantanea si costruiscono una volta sola; ogni prova ne usa una copia."""
    if not shutil.which("git"):
        pytest.skip("serve git")
    return World(tmp_path_factory.mktemp("modello"))


@pytest.fixture
def world(template, tmp_path):
    return template.copy(tmp_path)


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
    code, out, _ = world.run("status")
    assert (code, last(out)) == (4, "esito: in-corso")
    dataset(world.data, "2026-11-05T00:00:00+00:00")
    jobs_file.write_text(jobs.line(job(7, "errore", message="Overpass non risponde")) + "\n")
    code, out, err = world.run("status", "--json")
    res = json.loads(out)
    assert code == 5 and res["esito"] == "non-pronto" and last(err) == "esito: non-pronto"
    assert res["last_job"]["message"] == "Overpass non risponde" and not res["ready"]
    code, out, _ = world.run("status", FAKE_DOCKER_DOWN="1")
    assert (code, last(out)) == (1, "esito: errore")


@pytest.mark.parametrize("last_state, date, same_code, action", [
    ("ok", "2026-12-26", True, "niente"),
    ("parziale", "2026-12-26", True, "niente"),
    ("ok", "2026-12-26", False, "calcolo"),
    ("errore", "2026-12-26", True, "calcolo"),
    ("ok", None, True, "calcolo"),
    ("in corso", "2026-12-26", False, "attesa"),
    (None, "2026-11-05", False, "attesa"),        # il mese nuovo lo accoda il worker
    (None, None, False, "attesa"),
])
def test_decide_refresh(last_state, date, same_code, action):
    now = datetime(2026, 12, 26, 12, tzinfo=UTC)
    listed = [{**su.parse_jobs(jobs.line(job(5, last_state)))[0], "period": "2026-12"}] if last_state else []
    status = su.job_status(listed, date and f"{date}T00:00:00+00:00", "IT", now)
    assert su.decide_refresh(status, "IT", same_code)[0] == action


def test_refresh_queues_once_until_the_code_changes(world):
    Path(world.env["FAKE_JOBS"]).write_text(jobs.line(job(5, "ok")) + "\n")
    added = "pipeline.jobs add --kind paese --country IT"
    code, out, _ = world.run("refresh")                       # non si sa con quale codice sono fatti i dati
    assert (code, last(out)) == (0, "esito: calcolo") and world.log().count(added) == 1
    code, out, _ = world.run("refresh")
    assert (code, last(out)) == (0, "esito: pronto") and world.log().count(added) == 1
    (world.repo / "pipeline" / "mcp_server.py").write_text("# non cambia i numeri")
    assert last(world.run("refresh")[1]) == "esito: pronto"
    (world.repo / "data_reference").mkdir(exist_ok=True)
    (world.repo / "data_reference" / "declared_power.csv").write_text("nuova fonte")
    assert last(world.run("refresh")[1]) == "esito: calcolo" and world.log().count(added) == 2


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
    assert diff["cambi_di_stato"] == [{"id": "n1", "nome": "Uno", "affidabilita": "bassa", "prima": "coerente",
                                       "dopo": "smentito"}]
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
    assert make("refresh", "COUNTRY=FR") == f"{base} refresh --country FR | /disco/prova"
    assert make("site-status", "WAIT=540") == f"{base} status --country IT --wait 540 | /disco/prova"
    assert make("site-prepare", "ACCEPT=1", "COUNTRY=FR") == f"{base} prepare --country FR --accept-changes | /disco/prova"
    assert make("site-prepare", "REPORT=0") == f"{base} prepare --country IT --no-report | /disco/prova"
    assert make("site-prepare", "ACCEPT=0", "REPORT=1") == f"{base} prepare --country IT | /disco/prova"
    assert make("site-pr", "NOTE=n.md", "DRY=1") == f"{base} open-pr --country IT --note-file n.md --dry-run | /disco/prova"


def test_a_pull_request_from_a_fork_does_not_block_updates():
    prs = [{"headRefName": "dati/IT-2026-12-01", "url": "u", "isCrossRepository": True}]
    assert su.data_prs(prs, "IT") == []


# ---------- correzioni dopo la revisione ----------

def queued(i, attempts, message="", kind="paese", country="IT"):
    return {**job(i, "in coda", kind, country, message), "attempts": attempts}


NEW, OLD = "2026-12-02T00:00:00+00:00", "2026-11-02T00:00:00+00:00"


def test_a_job_waiting_for_a_retry_is_not_active():
    failed = su.job_status([queued(12, 1, "ConnectError: Overpass")], NEW, "IT", NOW)
    assert not failed["active"] and not failed["ready"] and failed["waiting_retry"][0]["id"] == 12
    others = su.job_status([queued(13, 2, "errore", "ember", None), queued(14, 1, "errore", country="FR")], NEW, "IT", NOW)
    assert others["ready"] and not others["active"] and len(others["waiting_retry"]) == 2
    for j in (queued(1, 0), queued(2, 1, jobs.ORPHAN_QUEUED), queued(3, 0, jobs.RELEASED)):
        assert su.job_status([j], NEW, "IT", NOW)["active"] and not su.job_status([j], NEW, "IT", NOW)["waiting_retry"]


def test_status_explains_the_retry(world):
    jobs_file = Path(world.env["FAKE_JOBS"])
    jobs_file.write_text("\n".join(jobs.line(j) for j in (queued(7, 2, "errore", "ember", None),
                                                          queued(6, 1, "Overpass non risponde"))) + "\n")
    code, out, _ = world.run("status")
    assert (code, last(out)) == (5, "esito: non-pronto"), out
    assert "il lavoro 6 è fallito e aspetta un nuovo tentativo: Overpass non risponde" in out
    assert "in attesa di un nuovo tentativo: 7 ember" in out and "lavori attivi: nessuno" in out


def test_status_shows_period_and_date_of_the_last_job(world):
    row = {**job(3, "errore"), "period": "2026-11", "requested_at": "2026-11-03T10:00:00+00:00"}
    Path(world.env["FAKE_JOBS"]).write_text(jobs.line(row) + "\n")
    _, out, _ = world.run("status")
    assert "ultimo lavoro paese IT: 3, errore (periodo 2026-11, chiesto 2026-11-03T10:00)" in out
    assert "lavoro paese di questo mese: no" in out


def test_job_of_this_month():
    def month(**kw):
        return su.job_status([{**job(1, "ok"), **kw}], NEW, "IT", NOW)["job_this_month"]

    assert month(period="2026-12", requested_at="2026-11-30T23:00")
    assert not month(period="2026-11", requested_at="2026-12-01T00:00")
    assert month(period=None, requested_at="2026-12-01T00:00")
    assert not month(period=None, requested_at="2026-11-01T00:00")
    assert not month(state="annullato") and not month(country="FR")


def test_wait_ends_when_the_jobs_finish(monkeypatch, tmp_path):
    clock, replies = [0.0], [[job(1, "in corso")], [job(1, "in corso")], [job(1, "ok")]]
    monkeypatch.setattr(su, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(su, "list_jobs", lambda: replies.pop(0))
    monkeypatch.setattr(su, "summary_date", lambda *_: datetime.now(UTC).isoformat())
    monkeypatch.setattr(su.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(su.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    args = su.parser().parse_args(["status", "--country", "IT", "--wait", "540"])
    assert su.cmd_status(args, lambda _: None)[0] == "pronto" and clock[0] == 2 * su.POLL and not replies
    # tempo finito con il lavoro ancora in corso
    replies[:] = [[job(1, "in corso")]] * 3
    clock[0], args.wait = 0.0, 15
    assert su.cmd_status(args, lambda _: None)[0] == "in-corso" and clock[0] == 15


def test_git_variables_of_the_caller_are_ignored(world):
    assert world.run("prepare")[0] == 0
    before = world.checkout_state()
    code, out, _ = world.run("open-pr", GIT_DIR=str(world.repo / ".git"), GIT_WORK_TREE=str(world.repo),
                             GIT_INDEX_FILE=str(world.repo / ".git" / "index"))
    assert (code, last(out)) == (0, "esito: aperta"), out
    assert world.checkout_state() == before


@pytest.mark.parametrize("hook", ["printf '\\n' >> pages/data/summary_IT.json", "echo x > pages/data/in-piu.json"])
def test_hook_changing_the_data_stops_everything(world, hook):
    assert world.run("prepare")[0] == 0
    world.hook("pre-commit", hook + " && git add pages/data")
    code, out, _ = world.run("open-pr")
    assert (code, last(out)) == (6, "esito: fermo"), out
    assert world.branches() == ["main"]
    world.assert_no_leftovers()


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP])
def test_signal_removes_the_temporary_worktree(world, sig):
    assert world.run("prepare")[0] == 0
    mark = world.base / "nel-gancio"
    world.hook("pre-commit", f"touch '{mark}'; sleep 3")
    p = subprocess.Popen([sys.executable, "-S", str(world.repo / "scripts" / "site_update.py"), "open-pr", "--country", "IT"],  # noqa: S603
                         env=world.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for _ in range(300):
        if mark.exists():
            break
        time.sleep(0.02)
    p.send_signal(sig)
    out, _ = p.communicate(timeout=30)
    assert (p.returncode, last(out)) == (1, "esito: errore"), out
    world.assert_no_leftovers()


@pytest.mark.parametrize("command", ["prepare", "open-pr"])
def test_one_preparation_at_a_time(world, command):
    fcntl = pytest.importorskip("fcntl")
    assert world.run("prepare")[0] == 0
    lock = world.data / su.LOCK
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        code, out, _ = world.run(command)
    assert (code, last(out)) == (1, "esito: errore") and "in corso" in out
    assert (world.data / su.STAGING / su.SNAPSHOT / "summary_IT.json").is_file()   # non toccata
    assert not publish.owned(su.LOCK, "IT") and world.run(command, *(["--dry-run"] if command == "open-pr" else []))[0] == 0


def test_open_pr_checks_that_the_container_sees_the_same_folder(world):
    assert world.run("prepare")[0] == 0
    other = world.base / "altrove"
    shutil.copytree(world.data, other)
    (other / su.STAGING / su.STATE).write_text("{}")
    code, out, _ = world.run("open-pr", FAKE_DATA=str(other))
    assert (code, last(out)) == (1, "esito: errore") and "DATA_ROOT" in out
    assert "--check" not in world.log() and world.branches() == ["main"]


def test_pr_created_despite_the_error(world):
    assert world.run("prepare")[0] == 0
    code, out, _ = world.run("open-pr", FAKE_GH_FAIL="create", FAKE_GH_CREATED="1")
    assert (code, last(out)) == (0, "esito: aperta") and "pull/9" in out


def test_failed_pr_can_be_completed_and_the_branch_is_reused(world):
    assert world.run("prepare")[0] == 0
    code, out, _ = world.run("open-pr", FAKE_GH_FAIL="create")
    assert (code, last(out)) == (1, "esito: errore")
    branch = next(b for b in world.branches() if b != "main")
    command = shlex.split(next(x for x in out.splitlines() if x.startswith("gh pr create")))
    assert command[command.index("--head") + 1] == branch
    body = Path(command[command.index("--body-file") + 1])
    assert "stimate, non misurate" in body.read_text()
    tip = world.git(world.remote, "rev-parse", branch)
    # un'altra data di commit: il nuovo commit ha un altro SHA, ma stesso albero e stesso genitore
    code, out, _ = world.run("open-pr", GIT_COMMITTER_DATE="2030-01-01T00:00:00Z")
    assert (code, last(out)) == (0, "esito: aperta"), out
    assert world.branches() == ["dati/" + branch.split("/", 1)[1], "main"] and world.git(world.remote, "rev-parse", branch) == tip


def test_a_branch_with_other_content_is_not_reused(world):
    assert world.run("prepare")[0] == 0
    assert world.run("open-pr", FAKE_GH_FAIL="create")[0] == 1
    dataset(world.data, world.today(), total=1.01)
    assert world.run("prepare")[0] == 0
    assert world.run("open-pr")[0] == 0
    first = next(b for b in world.branches() if b != "main")
    assert world.branches() == sorted([first, f"{first}-2", "main"])     # il ramo c'è già: se ne usa un altro


def test_listed_sites_carry_their_confidence_and_totals_are_estimates(world):
    dataset(world.data, world.today(), sites=(("n1", "Uno"), ("n3", "Tre")), status="smentito")
    code, out, _ = world.run("prepare", "--accept-changes")
    assert code == 0 and "stime con forbice" in out
    assert "«Tre» («n3», affidabilità «bassa»)" in out and "«Due» («n2», affidabilità «bassa»)" in out
    assert "«Uno» («n1», affidabilità «bassa») da «coerente» a «smentito»" in out
    _, out, _ = world.run("open-pr", "--dry-run")
    assert "stime con forbice" in out and "affidabilità `bassa`" in out


def add_report(folder: Path, when: str, name="Uno"):
    """Bozza nelle due lingue, con un paragrafo scritto da un modello in quella italiana."""
    from pipeline import report
    for lang in report.LANGS:
        by = {"model": "modello-di-prova", "date": "2026-12-27"} if lang == "it" else None
        sections = [{"id": "sintesi", "title": "Sintesi" if lang == "it" else "Summary",
                     "fixed": [f"Primo sito: {name}.", "- 1 MW (0,5–2)"], "comment": {"text": f"Commento {lang}.", "by": by}}]
        rep = {"country": "IT", "lang": lang, "title": report.title("IT", lang), "data_generated_at": when, "sections": sections,
               "content_hash": report.content_hash(sections), "status": "bozza", "approval": None}
        (folder / report.file_name("IT", lang)).write_text(json.dumps(rep), encoding="utf-8")


def drafted(world, name="Uno"):
    add_report(world.data, json.loads((world.data / "summary_IT.json").read_text())["generated_at"], name)


def test_the_pull_request_shows_the_report_it_approves(world):
    drafted(world, "@qualcuno <img src=x> **grassetto** [a](http://x) #12")
    assert "Report: presente" in world.run("prepare")[1]
    code, out, _ = world.run("open-pr")
    assert (code, last(out)) == (0, "esito: aperta"), out
    body = Path(world.env["BODY"]).read_text()
    assert "approva i dati e il report" in body and "### Report in italiano" in body and "### Report in inglese" in body
    assert "Commento it." in body and "Commento en." in body and "- 1 MW (0,5–2)" in body
    assert body.count("Paragrafo scritto da un modello (`modello-di-prova`") == 1
    assert "@qualcuno" not in body and "<img" not in body.replace("\\<", "") and "**grassetto**" not in body
    assert "\\[a\\](http" in body and "http://x" not in body and "#12" not in body


@pytest.mark.parametrize("text", ["GH-15", "www.evil.example", "Fixes https://github.com/o/r/issues/15", "Fixes #15", "@gente"])
def test_report_text_creates_no_links_or_references(text):
    assert text not in su.safe_text(text) and su.safe_text(text).replace("\u200b", "").replace("\\", "") == text


@pytest.mark.parametrize("text", ["- voce", "+ voce", "1. voce", "# titolo"])
def test_report_text_creates_no_lists_or_headings(text):
    assert su.safe_text(text)[0] in "\u200b\\"


def test_an_open_block_in_the_note_does_not_hide_the_report(world):
    drafted(world)
    world.run("prepare")
    note = world.base / "nota.md"
    note.write_text("```\nblocco mai chiuso")
    assert world.run("open-pr", "--note-file", str(note))[0] == 0
    body = Path(world.env["BODY"]).read_text()
    assert body.index("## Report") < body.index("### Report in inglese") < body.index("## Nota") < body.index("```")


def test_the_data_can_go_out_without_the_report(world):
    drafted(world)
    out = world.run("prepare", "--no-report")[1]
    assert "Report: assente" in out and "escluso su richiesta" in out
    assert world.run("open-pr")[0] == 0
    body = Path(world.env["BODY"]).read_text()
    assert "Il report non è incluso" in body and "## Report" not in body and "approva i dati e il report" not in body
