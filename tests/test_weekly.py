"""Controllo settimanale (issue #92): make e claude finti, git vero su un repository temporaneo."""
import os
import plistlib
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(not (shutil.which("bash") and shutil.which("git")), reason="servono bash e git")

MAKE = r'''echo "make $*" >> "$LOG"
case "$*" in
  *site-due*) if [ -e "$LOG.pr" ]; then echo "c'è già una pull request di dati aperta: https://x/1"; echo "esito: niente-da-fare"
              else echo "motivo"; echo "esito: ${DUE:-dovuto}"; fi; [ "${DUE:-dovuto}" = dovuto ] || exit 2;;
  *mac-status*) echo "${MAC:-macchina: spenta}"; [ -z "${MAC_FAIL:-}" ];;
esac'''
CLAUDE = r'''echo "claude" >> "$LOG"; printf '%s\n' "$@" > "$LOG.args"; [ -n "${NO_PR:-}" ] || touch "$LOG.pr"; exit "${CLAUDE_CODE:-0}"'''


@pytest.fixture
def weekly(tmp_path):
    repo, stubs = tmp_path / "progetto", tmp_path / "bin"
    (repo / "scripts").mkdir(parents=True)
    stubs.mkdir()
    shutil.copy(ROOT / "scripts" / "weekly.sh", repo / "scripts")
    for name, body in {"make": MAKE, "claude": CLAUDE, "osascript": "exit 0"}.items():
        (stubs / name).write_text(f"#!/bin/bash\n{body}\n")
        (stubs / name).chmod(0o755)

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo, check=True,  # noqa: S603, S607
                       capture_output=True)
    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-qm", "x")
    git("clone", "-q", "--bare", str(repo), str(tmp_path / "remoto"))
    git("remote", "add", "origin", str(tmp_path / "remoto"))

    def run(**env):
        log = tmp_path / "log"
        for f in tmp_path.glob("log*"):
            f.unlink()
        full = {**os.environ, "PATH": f"{stubs}:{os.environ['PATH']}", "LOG": str(log), **env}
        r = subprocess.run(["bash", "scripts/weekly.sh", "run", "IT"], cwd=repo, env=full, capture_output=True, text=True)  # noqa: S603, S607
        args = tmp_path / "log.args"
        return r.returncode, r.stdout + r.stderr, log.read_text().splitlines(), args.read_text().splitlines() if args.is_file() else []

    run.repo, run.git = repo, git
    return run


def test_nothing_due_ends_at_once(weekly):
    code, _, log, _ = weekly(DUE="niente-da-fare")
    assert code == 0 and log == ["make -s site-due COUNTRY=IT"]


def test_due_runs_claude_with_a_closed_list_of_commands(weekly):
    code, out, log, args = weekly()
    assert code == 0 and "https://x/1" in out
    assert log.index("claude") < log.index("make -s mac-stop")
    allowed = args[args.index("--allowedTools") + 1:]
    assert "Bash(make site-pr COUNTRY=IT)" in allowed and "Bash(make mac-start)" in allowed
    assert not any("*" in a or "ACCEPT" in a or "approve" in a or "merge" in a for a in allowed)
    assert args[args.index("--permission-mode") + 1] == "dontAsk" and "--strict-mcp-config" in args
    assert args[args.index("--setting-sources") + 1] == "project"


def test_the_machine_is_turned_off_even_if_claude_fails(weekly):
    code, out, log, _ = weekly(CLAUDE_CODE="1", NO_PR="1")
    assert code != 0 and "make -s mac-stop" in log and "serve una persona" in out


def test_a_machine_already_on_stays_on(weekly):
    assert "make -s mac-stop" not in weekly(MAC="macchina: accesa")[2]


def test_without_colima_uses_the_active_docker(weekly):
    code, _, log, args = weekly(MAC="in .env serve DC_MONITOR_COLIMA=1", MAC_FAIL="1")
    assert code == 0 and "make -s mac-stop" not in log
    assert "Bash(make run)" in args and "Bash(make mac-start)" not in args


@pytest.mark.parametrize("env", [{"DUE": "errore"}, {"MAC": "cartella dei dati non trovata", "MAC_FAIL": "1"}])
def test_errors_never_reach_claude(weekly, env):
    code, _, log, _ = weekly(**env)
    assert code != 0 and "claude" not in log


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
