# Spec-driven workflow for Claude Code

Date: 26 December 2026. Base: `main` at 20271c1. Issue: #154. Status: approved by the maintainer on 26 December 2026.

## Why

Large issues need one place that says what must be true when the work is done, and a way to check the code against it. Today two of the closed issues have a spec, nothing links requirements to tests, and `CLAUDE.md` loads the whole module map in every session. GitHub's [spec-kit](https://github.com/github/spec-kit) (v1.5.1, commit 571736d, read on 26 December 2026) has useful answers to these problems.

## Approaches

- **A. Install spec-kit.** Ready-made and upgradable, but adds nine generic commands that overlap with our agents and with superpowers.
- **B. Install its `lean` preset.** Lighter, but `implement` runs tasks in sequence without our agents, and principles would live in two files.
- **C. Adopt the ideas in our own files.** Chosen by the maintainer. No dependency; we maintain the files ourselves.

## Requirements

Language

- **R1.** Everything written for Claude is in English: `CLAUDE.md`, rules, agents, skills, specs, plans, and prompts inside scripts. This includes names.
- **R2.** The product does not change language: interface and docs stay in Italian and English, code comments stay in Italian. Literal command output quoted in a prompt (for example `niente-da-fare`) stays as the command prints it.

Specs

- **R3.** A large issue has `specs/<issue>-<slug>/spec.md` (why, requirements `R1…`, acceptance criteria, out of scope) and `plan.md` (contract, assigned files, tasks that cite requirements). A small change needs only its issue.
- **R4.** After the merge a spec is history: later changes get a new spec that links to the old one. Existing files in `specs/` are neither moved nor translated.

`CLAUDE.md` and rules

- **R5.** `CLAUDE.md` keeps numbered principles (`P1…`), commands, working rules and delegation. The principles are the project's constitution and exist only there.
- **R6.** The module map moves to `.claude/rules/pipeline.md`, `web.md` and `site.md`, each with a `paths` field, so it loads only when matching files are read. A constraint that must hold before any file is opened stays in `CLAUDE.md`.
- **R7.** The dated status section goes away; issue #15 holds the status. Any fact found only in that section is first moved to `docs/riferimenti/` in both languages.
- **R8.** No existing constraint is lost or weakened by the translation or the move.

Skills

- **R9.** `write-spec` turns an issue into `spec.md`, asks at most three questions, stops for approval, then writes `plan.md`. It does not write code.
- **R10.** `check-spec` compares requirements with code and tests and lists what is missing, partial, contradictory or unrequested, with `file:line`. It is read-only.
- **R11.** The `dc-monitor` skill is translated with the same steps, commands and limits. Its description keeps Italian trigger phrases, because requests arrive in Italian.

Agents

- **R12.** `sviluppatore`, `documentazione`, `controllore` and `revisore` become `developer`, `docs-writer`, `checker` and `reviewer`, with the same models and tools.
- **R13.** `developer` reports the test that covers each assigned requirement. `reviewer` checks requirement by requirement and cites principles by number. `checker` can verify that every requirement has a task and a test.

## Acceptance

- Every constraint in the old `CLAUDE.md`, agents and skill is mapped to its new place in the pull request; an independent review confirms the mapping.
- No reference to the old agent names remains outside the existing specs.
- In a new session the four agents and three skills are listed, and reading a file in `pipeline/` loads its rule.
- `python -m pytest -q` and `ruff check .` pass.

## Out of scope

- Installing spec-kit or adding any dependency.
- Changing the estimation engine, data, interface or CI.
- Translating code comments, old specs, issues or commit history.

## After the merge

First trial: the remaining part of #115, gaps split by territory inside the installation box. If the spec does not help there, simplify the workflow before using it again.
