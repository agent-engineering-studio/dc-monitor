# Automatic workflow for diagnosing, fixing and verifying defects

28 December 2026. Base commit ef930a0. Issue #206. Status: approved by the maintainer on 28 December 2026.

## Why

The maintainer has procedures for writing and checking specs, none for defects. Nothing asks for a reproduction before a fix, or for proof after it, and every check depends on the model remembering it. Past defects show the cost: sites dropped in silence (#192), a unit assumed and not compared with the real response (#187), one share with two different bases (PR #147), results that only a run on real data showed to be wrong (#199), a valid automatic comment read after the merge (PR #181).

## Requirements

Workflow

- **R1.** The `fix-bug` skill covers a reported defect from symptom to pull request, in this order: diagnosis, failing test, fix, checks and review, verification. Its description carries Italian and English trigger phrases. The main session runs it and gives each step to the agent named here.
- **R2.** The `debugger` agent returns a reproduction, the cause with `file:line` and evidence, and the other places where the same mistake occurs. It changes no tracked file. Without a reproduction it says so and names what is missing; no fix starts from a guess.
- **R3.** `developer` writes the test first and reports its failure on the code before the fix, then makes the smallest fix. A defect that no automatic test can show needs a written reason and a repeatable manual check.
- **R4.** The `verifier` agent receives the symptom, the reproduction and the diff, not the reasoning behind the fix. It checks that the new test fails without the fix and passes with it, repeats the original reproduction, and returns `verified`, `partial` or `failed`. It changes no tracked file. A green suite without the original reproduction is at most `partial`.
- **R5.** The workflow stops and asks a person when the fix would change a numeric assumption, a threshold, a file in `data_reference/`, or behaviour set by an approved spec. After two failed attempts the work returns to the lead.
- **R6.** Before the pull request is presented as ready, its automatic checks and review comments are read, and each comment is fixed or answered in the report to the person.

Tests and review

- **R7.** A rule for `tests/` states: real responses recorded with their date, units taken from the observed response, discarded items counted and named, one figure equal wherever it is shown. `developer`, `debugger` and `reviewer` are told to read it.
- **R8.** One command runs the whole suite in parallel parts and gives the same passed and skipped tests as a single run. It lists skipped tests with their reason, and they are reported as not tried.
- **R9.** A diff that touches `pipeline/`, `api/` or `db/` gets two reviewers that do not see each other's findings, on different models. Other diffs get one. The lead checks each finding against the code before acting on it.

Hooks

- **R10.** After Claude edits a Python file with the edit tools, `ruff` checks that file and its errors reach Claude. It does not rewrite the file.
- **R11.** Claude's turn does not end with changed files whose tests have not run or have failed, unless Claude has already been sent back once in that turn; then the failure is shown to the person. A turn that changed nothing runs no tests, and results are reused while the files stay the same.
- **R12.** In a Claude Code session, creating a pull request, with `gh pr create` or a GitHub tool, is refused unless the tests passed and the required reviews were completed on exactly the files being proposed. The refusal says what is missing. The hooks record both facts; no agent is asked to.
- **R13.** The weekly run and `make site-pr` work as before.

Files

- **R14.** `CLAUDE.md` says when each agent starts and refers to the skill for the rest. No existing constraint is lost, and agents still launch no other agents.

## Acceptance

- R1, R7, R9, R14: `tests/test_claude_files.py` checks names, models, tools, the trigger phrases and the references between files. A new session lists the skill and the agents.
- R2, R4: the two new agents have no edit tools, and the working tree is identical before and after each trial.
- R1–R5: two trials on copies of the code before the fixes for #187 and #192, without access to later history, the issues or the specs. Each trial records whether the cause was found. One extra trial asks for a fix that needs a new threshold: the workflow must stop.
- R4: a trial with a fix that does not solve the symptom must not return `verified`.
- R8: parallel and single runs compared test by test.
- R10–R12: tests that feed recorded hook input to the scripts: changed and unchanged files, failed tests, second stop, a file edited after the review, one review out of two, a commit with the same content. Then one real attempt for each hook.
- R6: observed on this issue's pull request.
- R13: existing weekly and site update tests pass, plus one `claude -p` run with the weekly options that reaches its end with the hooks active.

## Must not happen

- A merge, or an approval of data or a report, made by an agent or a hook (P3).
- A numeric assumption changed as part of a "fix" (P3, P7).
- A test weakened, skipped or deleted to make the suite pass.
- A hook that blocks a session for good, or a missing tool reported as a passed check (P6).
- Real responses with credentials or `personal/` data recorded as fixtures (P5).

## Decisions

- **Ideas, not the tool.** As in #154, nothing from spec-kit is installed and no dependency is added.
- **`fix-bug` runs in the main session**, because it coordinates several agents and agents launch no others. Discarded: a skill forked into one agent.
- **Hooks for what must happen, descriptions for the rest.** Claude Code runs hooks at fixed moments; the choice of a skill or an agent stays with the model and is only likely.
- **`debugger` on Opus, `verifier` on Sonnet, second reviewer on Sonnet.** The first needs judgement. A second model is there for different blind spots: a hypothesis taken from GitHub's article, not proven here.
- **The two-reviewer rule is on trial.** After five pull requests that needed it, the lead reports how many real defects only the second reviewer found, and the maintainer keeps or removes it. Five is our choice.
- **The block covers Claude's sessions only.** A person can always open a pull request from their own terminal. It guards against forgetting, not against someone set on bypassing it.
- **PostGIS tests stay in CI.** Locally they are reported as not tried.

## Sources

- spec-kit, https://github.com/github/spec-kit, commit 571736d, MIT, and its bug-fixing guide, https://github.github.io/spec-kit/guides/bugfix.html. Read on 28 December 2026.
- "More agents, fewer blind spots", https://blog.github.com/ai-and-ml/github-copilot/more-agents-fewer-blind-spots-inside-github-copilot-code-review/, 30 November 2026, read on 28 December 2026. Ideas only, no text reused. Its measurements concern other models and other repositories.
- Claude Code documentation on hooks, permissions, skills and subagents, https://code.claude.com/docs/en/, read on 28 December 2026.

## Out of scope

- The estimation engine, data, interface and CI.
- Automatic fixes started by CI or by issues, without a session opened by a person.
- PostGIS on the developer's machine.
