# Plan: Automatic workflow for diagnosing, fixing and verifying defects (#206)

## Contract

- `scripts/run_tests.py`: `run(root, parts) -> Result(passed, failed, skipped, output, ok)`, where the first three map each test to its message. From the command line it prints failures, skipped tests with their reason and a total; it exits with 0 only if every part ran and passed. Tests that use PostGIS share one database, so they stay in one part.
- `.claude/hooks/checks.py <lint|turn|stop|review-start|review-stop|pr>`: standard library only, hook input on stdin, decision as JSON on stdout. It always exits with 0: Claude Code ignores exit code 2 from a `Stop` hook when the error text contains "No such file", which a failed test can print.
- Fingerprint: the git tree of all files that are tracked or not ignored, written through a temporary index. A commit with the same content has the same tree.
- Records, in `<git common dir>/claude-checks/`, shared by all worktrees: `trees/<tree>/tests`, `trees/<tree>/review-<model family>`, `sessions/<session>` (tree at the start of the turn), `reviews/<agent>` (tree at the start of the review).
- Each command in `settings.json` does nothing if the script is missing: after a checkout of an older commit the session keeps its hooks, and a missing script would block every command.
- A review counts if the files did not change while it ran and the report ends with `Review: complete`.
- The pull request hook runs the tests itself when no record exists for the proposed files. If anything goes wrong inside it, it refuses.

## Tasks

- [x] T1 (R8): parallel suite. `scripts/run_tests.py`, `tests/test_run_tests.py`. Lead.
- [x] T2 (R10, R11, R12): hooks. `.claude/settings.json`, `.claude/hooks/checks.py`, `tests/test_claude_hooks.py`. Lead.
- [x] T3 (R1–R7, R9, R14): skill, agents, rule, `CLAUDE.md`, `tests/test_claude_files.py`. Lead.
- [x] T4 (R1–R5): trials on the code before the fixes for #187 and #192, on a fix that needs a threshold and on a wrong fix. Separate sessions, without history or network.
- [x] T5 (R10–R13): one real attempt for each hook, and a run with the weekly options.
- [ ] T6 (R6, R9, R12): independent review, pull request, reading of its checks and comments.

The tasks share contracts and are small, so the lead does them directly; agents do the trials and the review.
