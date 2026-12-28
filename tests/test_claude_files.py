"""File scritti per Claude (issue #154): regole, skill e agenti restano allineati al progetto."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CLAUDE = ROOT / ".claude"
RULES = sorted((CLAUDE / "rules").glob("*.md"))
AGENTS = sorted((CLAUDE / "agents").glob("*.md"))
SKILLS = sorted((CLAUDE / "skills").glob("*/SKILL.md"))
MODELS = {"developer": "sonnet", "docs-writer": "sonnet", "checker": "haiku", "reviewer": "opus",
          "debugger": "opus", "verifier": "sonnet"}
# l'immagine di prova del Dockerfile non contiene .claude/; in un checkout la cartella c'è sempre
pytestmark = pytest.mark.skipif(not CLAUDE.is_dir(), reason="serve la cartella .claude")


def front(path):
    """Intestazione dei file, senza PyYAML: righe «chiave: valore» ed elenchi con il trattino."""
    out, key = {}, ""
    for line in path.read_text().split("---\n")[1].splitlines():
        if line.startswith("  - "):
            out[key] = [*(out[key] or []), line[4:].strip('"')]
        else:
            key, _, value = line.partition(":")
            out[key] = value.strip()
    return out


@pytest.mark.parametrize("rule", RULES, ids=lambda p: p.stem)
def test_rule_patterns_match_and_named_paths_exist(rule):
    patterns = front(rule)["paths"]
    assert patterns and all(any(ROOT.glob(p)) for p in patterns)
    folders = r"pipeline|web|api|docs|scripts|data_reference|db|tests|pages|proxy|\.github|\.claude"
    named = re.findall(rf"`((?:{folders})/[^`<{{*]*)`", rule.read_text())
    # data/personal/ e simili nascono sul computer di chi calcola: qui si guardano solo le cartelle tracciate
    assert named and [p for p in named if not (ROOT / p).exists()] == []


def test_every_pipeline_module_is_described():
    text = (CLAUDE / "rules" / "pipeline.md").read_text()
    assert [m.name for m in (ROOT / "pipeline").glob("*.py") if m.name != "__init__.py" and m.name not in text] == []


def test_agents_and_skills_have_the_name_of_their_file():
    assert {front(p)["name"] for p in AGENTS} == {p.stem for p in AGENTS} == set(MODELS)
    assert {front(p)["name"]: front(p)["model"] for p in AGENTS} == MODELS
    assert {front(p)["name"] for p in SKILLS} == {p.parent.name for p in SKILLS} == {
        "dc-monitor", "write-spec", "check-spec", "fix-bug"}
    assert all(f"`{p.stem}`" in (ROOT / "CLAUDE.md").read_text() for p in AGENTS)


def test_claude_md_points_to_every_rule():
    named = set(re.findall(r"`\.claude/rules/([\w-]+)\.md`", (ROOT / "CLAUDE.md").read_text()))
    assert named == {p.stem for p in RULES} == {"pipeline", "web", "site", "tests"}


def test_who_works_on_a_diff_is_told_to_read_the_rules():
    files = [CLAUDE / "agents" / f"{n}.md" for n in ("developer", "docs-writer", "reviewer", "debugger")]
    assert all("`.claude/rules/`" in p.read_text() for p in [*files, CLAUDE / "skills" / "check-spec" / "SKILL.md"])


def test_only_the_lead_starts_agents_and_who_judges_cannot_edit():
    tools = {p.stem: set(front(p)["tools"].split(", ")) for p in AGENTS}
    assert not any("Agent" in t for t in tools.values())
    assert all(tools[n] == {"Read", "Grep", "Glob", "Bash"} for n in ("debugger", "verifier", "reviewer", "checker"))


def test_a_defect_starts_the_skill_and_every_agent_has_its_step():
    skill = CLAUDE / "skills" / "fix-bug" / "SKILL.md"
    assert all(t in front(skill)["description"] for t in ("non funziona", "numero sbagliato", "crashes", "test or CI fails"))
    steps = [skill.read_text().index(f"`{n}`") for n in ("debugger", "developer", "checker", "reviewer", "verifier")]
    assert steps == sorted(steps) and "`fix-bug`" in (ROOT / "CLAUDE.md").read_text()
    assert all("`.claude/rules/tests.md`" in (CLAUDE / "agents" / f"{n}.md").read_text() for n in ("developer", "debugger", "reviewer"))


def test_old_agent_names_are_gone():
    old = re.compile(r"\b(sviluppatore|documentazione|controllore|revisore)\b")
    assert [p.name for p in [ROOT / "CLAUDE.md", *RULES, *AGENTS, *SKILLS] if old.search(p.read_text())] == []


def test_the_weekly_prompt_names_the_section_of_the_skill():
    script, skill = (ROOT / "scripts" / "weekly.sh").read_text(), (CLAUDE / "skills" / "dc-monitor" / "SKILL.md").read_text()
    assert "/dc-monitor Scheduled run:" in script and "### Scheduled run" in skill


@pytest.mark.skipif(not shutil.which("git") or not (ROOT / ".git").exists(), reason="serve il repository git")
def test_claude_files_are_not_ignored():
    files = [str(p.relative_to(ROOT)) for p in (*RULES, *AGENTS, *SKILLS)]
    out = subprocess.run(["git", "check-ignore", *files], cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603, S607
    assert out.stdout == ""
