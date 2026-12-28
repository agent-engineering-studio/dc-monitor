"""Controlli automatici delle sessioni di Claude Code (issue #206), su un repository temporaneo con programmi finti."""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".claude" / "hooks" / "checks.py"
# l'immagine di prova del Dockerfile non contiene .claude/
pytestmark = pytest.mark.skipif(not (SCRIPT.is_file() and shutil.which("git")), reason="servono la cartella .claude e git")
PR = {"tool_name": "Bash", "tool_input": {"command": "gh pr create --title x --body y"}}


@pytest.fixture
def checks():
    spec = importlib.util.spec_from_file_location("checks", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sh(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=x", "-c", "user.email=x@x", *args],  # noqa: S603, S607
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Progetto con un ramo «lavoro» che cambia un file web; i test finti seguono il file test_esito, fuori dal progetto."""
    root = tmp_path / "progetto"
    (root / "pipeline").mkdir(parents=True)
    (root / ".gitignore").write_text(".venv/\n")
    (root / "pagina.js").write_text("1\n")
    (root / "pipeline" / "a.py").write_text("A = 1\n")
    sh(tmp_path, "init", "-q", "-b", "main", str(root))
    sh(root, "add", "-A")
    sh(root, "commit", "-qm", "inizio")
    sh(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    sh(root, "switch", "-qc", "lavoro")
    (root / ".venv" / "bin").mkdir(parents=True)
    python = root / ".venv" / "bin" / "python"
    python.write_text(f'#!/bin/sh\necho giro >> "{tmp_path}/giri"\n[ ! -e "{tmp_path}/rotto" ] || {{ echo "No such file: x"; exit 1; }}\n')
    python.chmod(0o755)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    monkeypatch.chdir(root)
    return root


def runs(repo):
    path = repo.parent / "giri"
    return len(path.read_text().splitlines()) if path.exists() else 0


def change(repo, name="pagina.js", text="2\n", commit=True):
    (repo / name).write_text(text)
    if commit:
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "modifica")


def review(checks, repo, model="claude-opus-5-6", text="Nessun difetto.\n\nReview: complete", during=None, agent="a1"):
    data = {"cwd": str(repo), "agent_id": agent, "agent_type": "reviewer"}
    checks.review_start(data)
    if during:
        during()
    checks.review_stop({**data, "model": model, "last_assistant_message": text}, wait_s=0)


def refusal(checks, repo, data=PR):
    out = checks.pr({"cwd": str(repo), **data})
    return out and out["hookSpecificOutput"]["permissionDecisionReason"]


# ---- fine turno

def test_an_unchanged_turn_runs_no_tests(checks, repo):
    change(repo, commit=False)
    checks.turn({"session_id": "s"})
    assert checks.stop({"session_id": "s"}) is None and runs(repo) == 0


def test_changed_files_are_tested_once_until_they_change_again(checks, repo):
    checks.turn({"session_id": "s"})
    change(repo, commit=False)
    assert checks.stop({"session_id": "s"}) is None and checks.stop({"session_id": "s"}) is None and runs(repo) == 1
    sh(repo, "add", "-A")
    sh(repo, "commit", "-qm", "stesso contenuto")
    assert checks.stop({"session_id": "s"}) is None and runs(repo) == 1
    (repo / "nuovo.txt").write_text("non ancora in git")
    assert checks.stop({"session_id": "s"}) is None and runs(repo) == 2


def test_failed_tests_send_back_once_and_then_tell_the_person(checks, repo):
    checks.turn({"session_id": "s"})
    change(repo, commit=False)
    (repo.parent / "rotto").touch()
    first = checks.stop({"session_id": "s"})
    assert first["decision"] == "block" and "No such file" in first["reason"]
    second = checks.stop({"session_id": "s", "stop_hook_active": True})
    assert "decision" not in second and "test falliti" in second["systemMessage"]


def test_a_missing_environment_is_not_a_success(checks, repo):
    shutil.rmtree(repo / ".venv")
    checks.turn({"session_id": "s"})
    change(repo, commit=False)
    assert "non provati" in checks.stop({"session_id": "s"})["reason"]


def test_the_index_of_the_person_is_not_touched(checks, repo):
    change(repo, commit=False)
    checks.tree(repo)
    assert sh(repo, "diff", "--cached", "--name-only") == ""


# ---- pull request

def test_tests_and_one_review_open_a_small_pull_request(checks, repo):
    change(repo)
    assert "0 di 1" in refusal(checks, repo)
    review(checks, repo)
    assert refusal(checks, repo) is None


def test_code_that_counts_needs_two_reviews_by_different_models(checks, repo):
    change(repo, "pipeline/a.py", "A = 2\n")
    review(checks, repo)
    review(checks, repo, agent="a2")
    assert "1 di 2 (opus)" in refusal(checks, repo)
    review(checks, repo, "claude-sonnet-5-6", agent="a3")
    assert refusal(checks, repo) is None


def test_failed_tests_stop_the_pull_request(checks, repo):
    change(repo)
    review(checks, repo)
    (repo.parent / "rotto").touch()
    assert "test falliti" in refusal(checks, repo)


def test_a_change_after_the_review_needs_a_new_one(checks, repo):
    change(repo)
    review(checks, repo)
    change(repo, text="3\n")
    assert "0 di 1" in refusal(checks, repo)


@pytest.mark.parametrize("text", ["Serve la issue.", "Review: incomplete", "End with `Review: complete` if all is read"])
def test_an_unfinished_review_does_not_count(checks, repo, text):
    change(repo)
    review(checks, repo, text=text)
    assert "0 di 1" in refusal(checks, repo)


def test_a_review_of_files_that_changed_meanwhile_does_not_count(checks, repo):
    change(repo)
    review(checks, repo, during=lambda: change(repo, text="3\n"))
    assert "0 di 1" in refusal(checks, repo)


def test_report_and_model_are_also_read_from_the_transcript(checks, repo, tmp_path):
    change(repo)
    log = tmp_path / "t.jsonl"
    call = {"type": "tool_use", "name": "SubagentHandback", "input": {"message": "Bene.\nReview: complete"}}
    row = {"type": "assistant", "timestamp": "2999-01-01T00:00:00.000Z",
           "message": {"role": "assistant", "model": "claude-opus-5-6", "content": [call]}}
    log.write_text("rotto\n" + json.dumps(row) + "\n")
    data = {"cwd": str(repo), "agent_id": "a"}
    checks.review_start(data)
    checks.review_stop({**data, "agent_transcript_path": str(log), "last_assistant_message": "Fatto."}, wait_s=0)
    assert refusal(checks, repo) is None


def test_only_the_last_word_of_this_run_counts(checks, repo, tmp_path):
    """Un revisore ripreso dopo una correzione: vale la conclusione nuova, non quella che aveva scritto prima."""
    change(repo)
    log = tmp_path / "t.jsonl"

    def entry(text, when, name=None):
        block = {"type": "tool_use", "name": name, "input": {"message": text}} if name else {"type": "text", "text": text}
        if not when:      # forma osservata il 28/12/2026: ripete i messaggi vecchi, senza data né modello
            return json.dumps({"type": "api-request-blob", "message": {"role": "assistant", "content": [block]}}) + "\n"
        return json.dumps({"type": "assistant", "timestamp": when,
                           "message": {"role": "assistant", "model": "claude-opus-5-6", "content": [block]}}) + "\n"
    old, now = "2020-01-01T00:00:00.000Z", "2999-01-01T00:00:00.000Z"
    data = {"cwd": str(repo), "agent_id": "a", "agent_transcript_path": str(log)}
    for lines, last in [
            ([entry("Review: complete", old, "SubagentHandback")], "Fatto."),
            ([entry("Review: complete", old, "SubagentHandback"), entry("Review: complete", None, "SubagentHandback")], "Fatto."),
            ([entry("Review: complete", old), entry("Review: incomplete", now, "SubagentHandback")], ""),
            ([entry("Finirò con:\nReview: complete", now), entry("Mi manca la issue.", now)], "Mi manca la issue."),
            ([entry("Review: complete", now, "SubagentHandback")], "Review: incomplete")]:
        log.write_text("".join(lines))
        checks.review_start(data)
        checks.review_stop({**data, "last_assistant_message": last}, wait_s=0)
        assert "0 di 1" in refusal(checks, repo), lines
    log.write_text(entry("Review: incomplete", old) + entry("`Review: complete`", now, "SubagentHandback")
                   + entry("Review: incomplete", None, "SubagentHandback"))
    checks.review_start(data)
    checks.review_stop({**data, "last_assistant_message": "Fatto."}, wait_s=0)
    assert refusal(checks, repo) is None


def test_uncommitted_files_are_not_what_is_proposed(checks, repo):
    change(repo)
    review(checks, repo)
    change(repo, text="4\n", commit=False)
    assert "altro contenuto" in refusal(checks, repo)


def test_a_branch_must_be_pushed_and_have_changes(checks, repo):
    assert "non ha modifiche" in refusal(checks, repo)
    sh(repo, "update-ref", "refs/remotes/origin/lavoro", "HEAD")
    change(repo)
    assert "git push" in refusal(checks, repo)


def test_branch_and_folder_come_from_the_command(checks, repo, tmp_path):
    change(repo)
    review(checks, repo)
    checks.run_tests(repo)
    other = tmp_path / "altra copia"
    sh(repo, "worktree", "add", "-q", "-b", "altro", str(other), "main")
    (other / "pagina.js").write_text("9\n")
    sh(other, "commit", "-qam", "altro")

    def ask(command):
        return refusal(checks, repo, {"tool_name": "Bash", "tool_input": {"command": command}})
    assert ask("gh pr create --head lavoro --fill") is None
    assert "0 di 1" in ask("gh pr create -H altro --fill")
    assert "0 di 1" in ask(f"cd '{other}' && gh pr create --fill")
    body = "cat > b.md <<'EOF'\ngit commit e git push\nEOF\ngh pr create --head lavoro --body-file b.md"
    assert ask(body) is None and ask('echo "git push" && gh pr create --head "lavoro"') is None
    assert "da solo" in ask("git commit -am x && gh pr create --fill")
    assert "non esiste" in ask("gh pr create --head nessuno")
    assert ask('gh pr create --head lavoro --title x --body "curl -H Accept:json --head altro"') is None
    assert ask("gh pr create --head lavoro --fill && gh api x -H Accept:json -R chi/altro") is None
    long = "gh pr create --title x --body \"$(cat <<'EOF'\nuno; due (tre)\nEOF\n)\" --head "
    assert "0 di 1" in ask(long + "altro") and ask(long + "lavoro") is None
    assert "0 di 1" in ask(f'url="$({long}altro)"; echo --head lavoro')
    assert "per esteso" in ask('gh pr create --head "$(git branch --show-current)"')
    assert "da solo" in ask("git -c user.name=x commit -am x && gh pr create --fill")
    assert ask("git merge-base origin/main HEAD; gh pr create --head lavoro") is None


def test_pull_requests_of_other_projects_are_not_judged(checks, repo, tmp_path):
    change(repo)
    sh(repo, "remote", "add", "origin", "https://github.com/chi/dc.git")
    sh(tmp_path, "init", "-q", str(tmp_path / "altro progetto"))

    def ask(command, **more):
        return refusal(checks, repo, {"tool_name": "Bash", "tool_input": {"command": command}, **more})
    assert ask(f"cd '{tmp_path}/altro progetto' && gh pr create --fill") is None
    assert ask("gh pr create --fill", cwd=str(tmp_path / "altro progetto")) is None
    assert ask("gh pr create -R chi/altro --fill") is None and ask("gh pr create -R chi/dc --fill")
    assert ask("gh pr create -R https://github.com/chi/dc.git --fill")
    assert "per esteso" in ask('gh pr create -R "$REPO" --fill') and "per esteso" in ask('gh pr create --repo "$(gh repo view)" --fill')
    tool = {"tool_name": "mcp__x__create_pull_request"}
    assert refusal(checks, repo, {**tool, "tool_input": {"owner": "chi", "repo": "altro", "head": "lavoro"}}) is None
    assert refusal(checks, repo, {**tool, "tool_input": {"owner": "chi", "repo": "dc", "head": "lavoro"}})


def test_files_outside_the_commit_are_named(checks, repo):
    change(repo)
    (repo / "appunti.txt").write_text("x")
    review(checks, repo)
    assert "appunti.txt" in refusal(checks, repo)


@pytest.mark.parametrize("command", ["ls", "gh pr view 3", "echo 'poi gh pr create'", "make site-pr COUNTRY=IT", "gh pr list && git push",
                                     "cat > t.py <<'EOF'\nx && gh pr create\nEOF\nls", 'git commit -m "usa\ngh pr create"'])
def test_other_commands_are_left_alone(checks, repo, command):
    assert refusal(checks, repo, {"tool_name": "Bash", "tool_input": {"command": command}}) is None


@pytest.mark.parametrize("command", [
    "gh pr new -f", "GH_TOKEN=x gh pr create", "echo a\ngh pr create", "gh pr --repo=x/dc create",
    "# apri la PR dell'issue 206\ngh pr create --title 'x' --fill", 'url="$(gh pr create --fill)"', "url=`gh pr create --fill`",
    "GH_TOKEN=$(gh auth token) gh pr create", "if gh pr create --fill; then echo ok; fi", "env X=y gh pr create", "timeout 60 gh pr create",
    "/opt/homebrew/bin/gh pr create", 'cat <<<"testo"\ngh pr create', "gh pr \\\n  create --fill",
    'gh pr create --body "$(cat <<\'EOF\'\nl\'ultimo "caso"\nEOF\n)"', "echo 'virgolette aperte\ngh pr create"])
def test_usual_ways_of_writing_the_command_are_seen(checks, repo, command):
    assert refusal(checks, repo, {"tool_name": "Bash", "tool_input": {"command": command}})


def test_github_tools_follow_the_same_rule(checks, repo):
    change(repo)

    def ask(**given):
        return refusal(checks, repo, {"tool_name": "mcp__x__create_pull_request", "tool_input": given})
    assert "0 di 1" in ask(head="lavoro")
    review(checks, repo)
    assert ask(head="lavoro") is None and "gh pr create" in ask(prompt="fai tu")


def test_an_error_in_the_check_refuses(checks, repo, monkeypatch):
    monkeypatch.setattr(checks, "missing", lambda *_: 1 / 0)
    assert "division" in refusal(checks, repo)


# ---- ramo di destinazione (issue #208)

def bash(command):
    return {"tool_name": "Bash", "tool_input": {"command": command}}


def github(**given):
    return {"tool_name": "mcp__x__create_pull_request", "tool_input": given}


@pytest.fixture
def release(repo):
    """main ha un cambio in pipeline/ che «release» non ha ancora; «lavoro» parte da main e cambia solo il web."""
    sh(repo, "switch", "-q", "main")
    sh(repo, "branch", "release")
    sh(repo, "update-ref", "refs/remotes/origin/release", "HEAD")
    change(repo, "pipeline/a.py", "A = 2\n")
    sh(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    sh(repo, "switch", "-qC", "lavoro")
    change(repo)
    return repo


# «lavoro» rispetto a main cambia solo il web (1 revisore), rispetto a release anche pipeline/ (2)
@pytest.mark.parametrize("options", [
    "--base release", "--base=release", "-B release", "-B=release", "-Brelease", '--base "release"', "-fB release", "-dfBrelease",
    "-ewB release", "--base main --base release", "-B main -fB release", "--base release --body \"$(echo --base main)\""])
def test_the_base_is_read_from_the_command(checks, release, options):
    assert "0 di 2" in refusal(checks, release, bash(f"gh pr create {options} --fill"))


@pytest.mark.parametrize("options", ["--base main", "--base release --base main", "-B release -dB main", '--title "-B release"',
                                     "-tBozza"])
def test_the_last_base_wins_and_texts_are_not_options(checks, release, options):
    assert "0 di 1" in refusal(checks, release, bash(f"gh pr create {options} --fill"))


def test_grouped_and_repeated_head_and_repo(checks, release):
    sh(release, "remote", "add", "origin", "https://github.com/chi/dc.git")
    assert "nessuno" in refusal(checks, release, bash("gh pr create -dfH nessuno"))
    assert "nessuno" in refusal(checks, release, bash("gh pr create --head lavoro --head nessuno --fill"))
    assert refusal(checks, release, bash("gh pr create -fR chi/altro")) is None
    assert refusal(checks, release, bash("gh pr create -R chi/dc -R chi/altro --fill")) is None


@pytest.mark.parametrize("command", ['gh pr create --base "$BASE"', "gh pr create -fB `cat base`", "gh pr create -B main -B $B"])
def test_a_base_that_cannot_be_computed_is_refused(checks, release, command):
    assert "per esteso il valore di -B o --base" in refusal(checks, release, bash(command))


def test_the_base_of_the_proposed_branch_comes_from_git_config(checks, release):
    sh(release, "config", "branch.lavoro.gh-merge-base", "release")
    assert "0 di 2" in refusal(checks, release, bash("gh pr create --fill"))
    assert "0 di 1" in refusal(checks, release, bash("gh pr create --base main --fill"))
    # conta il ramo proposto, non quello in cui ci si trova: gh 2.108.0 legge l'impostazione dal ramo di --head
    sh(release, "switch", "-q", "main")
    sh(release, "config", "branch.main.gh-merge-base", "main")
    assert "0 di 2" in refusal(checks, release, bash("gh pr create --head lavoro --fill"))
    assert "0 di 2" in refusal(checks, release, bash("gh pr create --head chi:lavoro --fill"))


def test_the_default_base_comes_from_origin_head(checks, release):
    assert "0 di 1" in refusal(checks, release, bash("gh pr create --fill"))
    sh(release, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/release")
    assert "0 di 2" in refusal(checks, release, bash("gh pr create --fill"))
    assert "0 di 2" in refusal(checks, release, github(head="lavoro"))


def test_github_tools_say_their_base(checks, release):
    assert "0 di 1" in refusal(checks, release, github(head="lavoro"))
    assert "0 di 2" in refusal(checks, release, github(head="lavoro", base="release"))


def test_changes_are_measured_against_the_target(checks, release):
    """main verso release ha modifiche, anche se è uguale a origin/main."""
    sh(release, "switch", "-q", "main")
    for data in (bash("gh pr create --base release --head main --fill"), github(head="main", base="release")):
        assert "0 di 2" in refusal(checks, release, data)
    assert "non ha modifiche rispetto a origin/release" in refusal(checks, release, bash("gh pr create -B release -H release"))


def test_a_branch_stacked_on_a_pipeline_branch_needs_one_review(checks, repo):
    change(repo, "pipeline/a.py", "A = 2\n")
    sh(repo, "update-ref", "refs/remotes/origin/lavoro", "HEAD")
    sh(repo, "switch", "-qc", "sopra")
    change(repo)
    assert "0 di 1" in refusal(checks, repo, bash("gh pr create --base lavoro --fill"))
    review(checks, repo)
    assert refusal(checks, repo, bash("gh pr create --base lavoro --fill")) is None


@pytest.mark.parametrize("base", ["inesistente", "solo-locale", "release~1"])
def test_a_base_missing_from_origin_is_named(checks, release, base):
    sh(release, "branch", "solo-locale", "main")
    for data in (bash(f"gh pr create --base {base} --fill"), github(head="lavoro", base=base)):
        said = refusal(checks, release, data)
        assert f"origin/{base}" in said and "git fetch origin" in said and "fatal" not in said


# ---- ruff

def test_ruff_errors_reach_claude_and_the_file_stays_as_it_is(checks, repo):
    ruff = shutil.which("ruff") or ROOT / ".venv" / "bin" / "ruff"
    if not Path(ruff).exists():
        pytest.skip("serve ruff")
    (repo / ".venv" / "bin" / "ruff").symlink_to(ruff)
    bad = repo / "pipeline" / "a.py"
    bad.write_text("import os\n")
    out = checks.lint({"tool_input": {"file_path": str(bad)}})
    assert out["decision"] == "block" and "F401" in out["reason"] and bad.read_text() == "import os\n"
    bad.write_text("A = 1\n")
    assert checks.lint({"tool_input": {"file_path": str(bad)}}) is None


def test_ruff_skips_other_files_and_says_when_it_is_missing(checks, repo, monkeypatch):
    outside = repo.parent / "fuori.py"
    outside.write_text("import os\n")
    assert checks.lint({"tool_input": {"file_path": str(outside)}}) is None
    assert checks.lint({"tool_input": {"file_path": str(repo / "pagina.js")}}) is None
    monkeypatch.setattr(checks.shutil, "which", lambda _: None)
    assert "non provato" in checks.lint({"tool_input": {"file_path": str(repo / "pipeline" / "a.py")}})["reason"]


# ---- collegamento agli eventi

def test_settings_call_actions_that_exist_with_enough_time(checks):
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text())["hooks"]
    called = {}
    for event, groups in hooks.items():
        for group in groups:
            for hook in group["hooks"]:
                assert "$CLAUDE_PROJECT_DIR/.claude/hooks/checks.py" in hook["command"]
                called[hook["command"].split()[-1]] = (event, group.get("matcher"), hook["timeout"])
    assert set(called) == set(checks.ACTIONS)
    assert min(called["stop"][2], called["pr"][2]) > checks.TESTS_MAX_S
    assert all(re.fullmatch(called["pr"][1], t) for t in ("Bash", "mcp__claude_ai_GitHub__create_pull_request"))
    assert called["review-start"][:2] == ("SubagentStart", "reviewer") and called["review-stop"][:2] == ("SubagentStop", "reviewer")


def test_a_missing_script_never_blocks_the_session(tmp_path):
    """Tornando a un commit precedente lo script sparisce, ma la sessione tiene gli hook: un codice 2 bloccherebbe ogni comando."""
    hooks = json.loads((ROOT / ".claude" / "settings.json").read_text())["hooks"]
    for command in [h["command"] for groups in hooks.values() for g in groups for h in g["hooks"]]:
        out = subprocess.run(["sh", "-c", command], input="{}", capture_output=True, text=True, check=False,  # noqa: S603, S607
                             env={"PATH": os.environ["PATH"], "CLAUDE_PROJECT_DIR": str(tmp_path)})
        assert (out.returncode, out.stdout, out.stderr) == (0, "", "")


def test_a_timeout_closes_every_process(checks, repo, monkeypatch):
    pid = repo.parent / "pid"
    (repo / ".venv" / "bin" / "python").write_text(f'#!/bin/sh\nsleep 60 &\necho $! > "{pid}"\nwait\n')
    monkeypatch.setattr(checks, "TESTS_MAX_S", 1)
    ok, text = checks.run_tests(repo)
    assert ok is None and "oltre 1 secondi" in text
    for _ in range(50):
        if subprocess.run(["ps", "-o", "stat=", "-p", pid.read_text().strip()],  # noqa: S603, S607
                          capture_output=True, text=True, check=False).stdout.strip()[:1] in ("", "Z"):
            return
        time.sleep(0.1)
    pytest.fail("un processo dei test è rimasto acceso")


def test_the_script_answers_in_json_and_never_breaks_a_session(repo):
    def call(action, text):
        return subprocess.run(["python3", str(SCRIPT), action], input=text, capture_output=True, text=True, check=False)  # noqa: S603, S607
    bad = call("stop", "non json")
    assert bad.returncode == 0 and "non eseguito" in json.loads(bad.stdout)["systemMessage"]
    quiet = call("pr", json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
    assert (quiet.returncode, quiet.stdout) == (0, "")
