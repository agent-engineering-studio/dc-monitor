---
paths:
  - "tests/**"
  - "scripts/run_tests.py"
  - ".claude/hooks/**"
---

# Tests

- `scripts/run_tests.py` runs the whole suite in parallel, with the same outcome as `python -m pytest -q`. For one file use `python -m pytest -q tests/test_x.py`.
- A skipped test was not tried: report it with its reason. PostGIS tests run in CI, or locally when `DC_MONITOR_TEST_DATABASE_URL` is set.
- **A defect gets a test that fails first,** for the reason found in the diagnosis. Never weaken, skip or delete a test to make the suite pass.
- **Real responses.** What a service returns is recorded in `tests/fixtures/` with the reading date in its name, not written from memory or from the documentation. No credentials, no `personal/` data. An invented one says so in its name (`sintetico`).
- **Units** come from the observed response. A test uses the observed value and checks the result in its unit.
- **Discarded items** are counted and named. When code drops an element, a test checks that the total read equals the total used plus the total discarded, and that the run says which ones.
- **One figure, one value.** A number shown in several places (map, card, report, Excel, API) has a test that compares them, base of the percentage included.
- **Texts about a figure** are tested both where it is known and where it is missing, in both languages.
- Tests on synthetic data do not show that a result is plausible. A change to the estimate or to verification also needs a trial calculation on real data, compared with the published one, before the data are published.
- `.claude/hooks/checks.py` runs these checks in Claude Code sessions: `ruff` after an edit, the suite at the end of a turn that changed files, tests and reviews before a pull request. Records are tied to the exact content of the files. The end-of-turn check looks only at the copy of the project the session is in: work in another worktree is checked before its pull request. A review counts for the content of the copy the session is in: before starting reviewers, have the branch checked out there, committed and with no other changes. If a hook is wrong, fix the hook: do not bypass it.
