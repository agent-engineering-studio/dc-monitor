# Plan: spec-driven workflow for Claude Code (#154)

Implements [spec.md](spec.md). Branch `spec-workflow`, from `main` at 20271c1. Done by the lead in one session, because every file depends on the same wording; one independent review before the pull request.

## Contract

- Rules: `.claude/rules/{pipeline,web,site}.md`, with `paths` in the frontmatter.
- Skills: `.claude/skills/{write-spec,check-spec,dc-monitor}/SKILL.md`.
- Agents: `.claude/agents/{developer,docs-writer,checker,reviewer}.md`.
- Principles are cited as `P1`…, requirements as `R1`….
- `tests/test_claude_files.py` checks what a machine can check, without network.

## Review focus

- A constraint weakened by the translation.
- A constraint now visible only after opening a file, when it is needed before.
- A file moved or renamed later, leaving a rule that names or matches nothing.
- The scheduled run: its prompt and the section of the skill must use the same words, the list of allowed commands must not change, and its report must stay in Italian.

## Tasks

- [x] **T1 (R5–R8).** `CLAUDE.md` and the three rules. Test: every rule has `paths`, every pattern matches an existing file, every path named in a rule exists, every module in `pipeline/` is described.
- [x] **T2 (R9, R10).** `write-spec` and `check-spec`.
- [x] **T3 (R1, R2, R11).** `dc-monitor` skill and the prompt in `scripts/weekly.sh`. Test: the words that mark a scheduled run are the same in both; `tests/test_weekly.py` still passes unchanged.
- [x] **T4 (R12, R13).** The four agents. Test: names match files; old names appear nowhere in `CLAUDE.md` and `.claude/`.
- [x] **T5 (R3, R4, R8).** Full test run, ruff, a new session that lists agents and skills, independent review of the mapping, pull request.
