"""Controllo settimanale (issue #92): make e claude finti, git vero su un repository temporaneo."""
import os
import plistlib
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (shutil.which("bash") and shutil.which("git")), reason="servono bash e git")

MAKE = r'''echo "make $*" >> "$LOG"; echo "accept=${ACCEPT:-} flags=${MAKEFLAGS:-}" >> "$LOG.env"
case "$*" in
  *site-due*) if [ -e "$LOG.pr" ]; then echo "c'è già una pull request di dati aperta: https://x/1"; echo "esito: niente-da-fare"
              else echo "esito: ${DUE:-dovuto}"; fi;;
  *site-status*) [ -z "${SLOW:-}" ] || sleep 20
                 if [ -n "${NEVER:-}" ] && ! grep -q "make -s job" "$LOG"; then
                   echo "lavoro paese di questo mese: no"; echo "esito: non-pronto"
                 else echo "lavoro paese di questo mese: sì"; echo "esito: ${STATUS:-pronto}"; fi;;
  *mac-status*) echo "${MAC:-macchina: spenta}"; [ -z "${MAC_FAIL:-}" ];;
  *mac-start*) [ -z "${START_FAIL:-}" ];;
esac'''
CLAUDE = r'''echo "claude" >> "$LOG"; printf '%s\n' "$@" > "$LOG.args"; [ -z "${HANG:-}" ] || exec sleep 20
[ -n "${NO_PR:-}" ] || touch "$LOG.pr"; exit "${CLAUDE_CODE:-0}"'''
DOCKER = r'''[ -z "${NO_DOCKER:-}" ] || exit 1; [ "$1" != ps ] || echo "${RUNNING:-}"'''


@pytest.fixture
def weekly(tmp_path):
    repo, stubs = tmp_path / "progetto", tmp_path / "bin"
    (repo / "scripts").mkdir(parents=True)
    stubs.mkdir()
    shutil.copy(ROOT / "scripts" / "weekly.sh", repo / "scripts")
    for name, body in {"make": MAKE, "claude": CLAUDE, "docker": DOCKER, "osascript": "exit 0"}.items():
        (stubs / name).write_text(f"#!/bin/bash\n{body}\n")
        (stubs / name).chmod(0o755)

    def git(*args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True,  # noqa: S603, S607
                              capture_output=True, text=True).stdout
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-qm", "x")
    git("clone", "-q", "--bare", str(repo), str(tmp_path / "remoto"))
    git("remote", "add", "origin", str(tmp_path / "remoto"))

    def run(during=None, **env):
        log = tmp_path / "log"
        for f in tmp_path.glob("log*"):
            f.unlink()
        full = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}", "LOG": str(log), "WEEKLY_PAUSE_S": "0", **env}
        out = tmp_path / "uscita"
        with out.open("w") as f:
            p = subprocess.Popen(["bash", "scripts/weekly.sh", "run", "IT"], cwd=repo, env=full, stdout=f,  # noqa: S603, S607
                                 stderr=subprocess.STDOUT, start_new_session=True,
                                 # se i test girano in sottofondo SIGINT è ignorato, e bash non può riattivarlo
                                 preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
            if during:
                during(p, log)
            code = p.wait(timeout=15)
        args = tmp_path / "log.args"
        return code, out.read_text(), log.read_text().splitlines(), args.read_text().splitlines() if args.is_file() else []

    run.repo, run.git, run.env = repo, git, tmp_path / "log.env"
    return run


def test_nothing_due_ends_at_once(weekly):
    code, _, log, _ = weekly(DUE="niente-da-fare")
    assert code == 0 and log == ["make -s site-due COUNTRY=IT"]


def test_due_runs_claude_with_a_closed_list_of_commands(weekly):
    code, out, log, args = weekly()
    assert code == 0 and "https://x/1" in out
    order = [log.index(x) for x in ("make -s mac-start", "make -s site-status COUNTRY=IT WAIT=540", "claude", "make -s mac-stop")]
    assert order == sorted(order)
    # l'elenco esatto: ogni aggiunta va pensata
    assert args[args.index("--allowedTools") + 1:] == [
        "Skill(dc-monitor)", "Bash(make site-status COUNTRY=IT)", "Bash(make site-prepare COUNTRY=IT)", "Bash(make site-pr COUNTRY=IT)"]
    assert args[args.index("--permission-mode") + 1] == "dontAsk" and "--strict-mcp-config" in args
    assert args[args.index("--setting-sources") + 1] == "project" and "Read(./.env)" in args


def test_accept_never_reaches_the_commands(weekly):
    weekly(ACCEPT="1", MAKEFLAGS=" -- ACCEPT=1", MAKEOVERRIDES="ACCEPT=1")
    assert set(weekly.env.read_text().splitlines()) == {"accept= flags="}


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
@pytest.mark.parametrize("group", [True, False])
@pytest.mark.parametrize("env, moment", [({"HANG": "1"}, "claude"), ({"SLOW": "1"}, "site-status")])
def test_an_interruption_turns_everything_off(weekly, sig, group, env, moment):
    def during(p, log):
        end = time.monotonic() + 10
        while time.monotonic() < end and not (log.is_file() and moment in log.read_text()):
            time.sleep(0.05)
        time.sleep(0.2)
        os.killpg(p.pid, sig) if group else os.kill(p.pid, sig)
    code, _, log, _ = weekly(during, **env)
    assert code != 0 and log[-1] == "make -s mac-stop"


def test_a_stuck_claude_is_stopped(weekly):
    code, out, log, _ = weekly(HANG="1", WEEKLY_CLAUDE_MAX_S="1")
    assert code != 0 and "oltre il tempo massimo" in out and "make -s mac-stop" in log


def test_the_machine_is_turned_off_after_every_failure(weekly):
    for env in ({"CLAUDE_CODE": "1", "NO_PR": "1"}, {"START_FAIL": "1"}, {"STATUS": "non-pronto"}, {"STATUS": "errore"},
                {"STATUS": "in-corso", "WEEKLY_JOBS_MAX_S": "0"}):
        code, _, log, _ = weekly(**env)
        assert code != 0 and log.count("make -s mac-stop") == 1, env
        assert ("claude" in log) == ("CLAUDE_CODE" in env)


def test_a_missing_job_is_asked_once(weekly):
    code, _, log, _ = weekly(NEVER="1")
    assert code == 0 and log.count("make -s job KIND=paese COUNTRY=IT") == 1


def test_a_machine_already_on_stays_on_but_gets_the_new_code(weekly):
    log = weekly(MAC="macchina: accesa")[2]
    assert "make -s mac-start" in log and "make -s mac-stop" not in log


@pytest.mark.parametrize("running", ["", "abc"])
def test_without_colima_uses_the_active_docker(weekly, running):
    code, _, log, _ = weekly(MAC="in .env serve DC_MONITOR_COLIMA=1", MAC_FAIL="1", RUNNING=running)
    assert code == 0 and "make -s run" in log and "make -s mac-stop" not in log
    assert ("make -s down" in log) == (not running)


@pytest.mark.parametrize("env", [
    {"DUE": "errore"}, {"MAC": "cartella dei dati non trovata", "MAC_FAIL": "1"}, {"MAC": "macchina: accesa, ma Docker non risponde"},
    {"MAC": "serve DC_MONITOR_COLIMA=1", "MAC_FAIL": "1", "NO_DOCKER": "1"}])
def test_errors_never_reach_claude(weekly, env):
    code, _, log, _ = weekly(**env)
    assert code != 0 and "claude" not in log and "make -s mac-start" not in log


def test_main_is_aligned_first_and_must_not_have_own_commits(weekly):
    weekly.git("commit", "-q", "--allow-empty", "-m", "nuovo")
    head = weekly.git("rev-parse", "HEAD")
    assert "claude" not in weekly()[2]                       # commit locale non inviato
    weekly.git("push", "-q", "origin", "main")
    weekly.git("reset", "-q", "--hard", "HEAD~1")
    assert weekly()[0] == 0 and weekly.git("rev-parse", "HEAD") == head


def test_only_from_a_clean_main(weekly):
    (weekly.repo / "scripts" / "weekly.sh").open("a").write("\n# modifica\n")
    assert weekly()[0] != 0 and "claude" not in weekly()[2]
    weekly.git("checkout", "-q", "--", ".")
    weekly.git("switch", "-qc", "altro")
    assert weekly()[0] != 0 and "claude" not in weekly()[2]


def test_plist_is_valid():
    out = subprocess.run(["bash", str(ROOT / "scripts" / "weekly.sh"), "plist", "IT"], capture_output=True).stdout  # noqa: S603, S607
    d = plistlib.loads(out)
    assert d["ProgramArguments"][-2:] == ["site-weekly", "COUNTRY=IT"] and d["StartCalendarInterval"]["Weekday"] == 1


def test_skill_uses_only_existing_commands():
    import re
    skill = (ROOT / ".claude" / "skills" / "dc-monitor" / "SKILL.md").read_text(encoding="utf-8")
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    names = set(re.findall(r"make ((?:site|mac)-[a-z]+|run|down|job)\b", skill))
    assert names and all(re.search(rf"^[a-z -]*\b{n}\b[a-z -]*:", makefile, re.M) for n in names)
    server = (ROOT / "pipeline" / "mcp_server.py").read_text(encoding="utf-8")
    tools = set(re.findall(r"`((?:get|list|read|propose|compare|comment)_[a-z_]+)`", skill))
    assert tools and all(f"async def {t}(" in server for t in tools)
