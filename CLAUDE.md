# dc-monitor: instructions for Claude Code

A site that maps data centres on OpenStreetMap, estimates their emissions and uses Copernicus as a check. The pages in `docs/riferimenti/` explain the model, sources and limits (`calcolo.md`, `verifica.md`): read them before working on an issue.

Everything written for Claude is in English: this file, `.claude/`, `specs/` and prompts inside scripts, names included. The product, code comments, commits, issues and pull requests follow the language rules below. Answer in the user's language.

## Principles

These are the project's constitution. Specs, reviews and agents cite them by number. Only the maintainer changes them.

- **P1. Emissions are estimated, never measured.** The satellite can refute an estimate or flag it as incomplete; it cannot confirm its value. No text in the interface, README, `docs/` or API may say or imply that Copernicus "confirms" or "measures" a site's emissions.
- **P2. Every number shown carries its range and its reliability label.**
- **P3. The model proposes, a person approves.** A language model, the one in the MCP client (issue #91), may read sources and propose values or text. No value it produces enters the estimate without a source quoted verbatim and a person's approval. Reports and merges are approved by a person.
- **P4. The engine is deterministic.** `pipeline/estimate.py` stays deterministic, and neither the pipeline nor the API calls a model.
- **P5. Only public data leaves the machine.** Only public data goes to the model provider. No credentials in tracked files. `personal/` is never read by the MCP server, and its hourly series never enter public files.
- **P6. Missing is not zero, and not found is not absent.** An empty value means "not known". "Not found" says where we looked, never that the data does not exist. A zero for a site not yet in service needs a quoted source and a person's approval, and every page and file says it is not an estimate.
- **P7. Every external value has a source, licence and reading date.** Every numeric assumption is declared as one.

## Where things are

- `pipeline/`, `data_reference/`, `db/`: calculation, sources, checks, archive, worker, MCP server. Details in `.claude/rules/pipeline.md`.
- `web/`: map and pages, no build step. Details in `.claude/rules/web.md`.
- `api/`, `docs/`, `pages/`, `scripts/`, containers and CI: serving, publishing, wiki, operations. Details in `.claude/rules/site.md`.
- `tests/`, and the automatic checks in `.claude/hooks/`: how to prove that code works. Details in `.claude/rules/tests.md`.
- `specs/`: specs and plans of large issues.

A rule loads when you read or write a matching file, not from a `git diff`, a shell edit such as `sed -i`, or reliably from a separate worktree. Before planning, changing or reviewing something in an area, make sure you have read its rule: open the file yourself if it did not load.

`pages/data/` is written only by `pipeline/publish.py`: never copy files into it by hand.

## Commands

    python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt ruff==0.17.7
    python scripts/run_tests.py     # whole suite in parallel, same outcome as python -m pytest -q
    python -m pipeline.run --country IT --national-mw 609
    python -m pipeline.run_all --countries IT,FR,DE --osm-dir estratti/
    uvicorn api.main:app --reload
    python -m pipeline.jobs list    # worker queue, needs DC_MONITOR_DATABASE_URL

Archive tests run when `DC_MONITOR_TEST_DATABASE_URL` points to a PostGIS container. Satellite verification needs `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` in the environment, or a results bundle (`DC_MONITOR_VERIFICATION_URL` or `--verification-bundle`). Model-assisted steps come from the client connected to the MCP server: the project has no model keys.

## Working rules

- One issue per branch and per pull request. The commit title says what changes, the body cites the issue.
- Tests never use the network: replace external services with fake functions or responses recorded in `tests/fixtures/`.
- Logic that decides (estimates, thresholds, classifications) lives in pure functions tested on known values. Network calls live in separate functions.
- Every new numeric assumption goes in `config.py` or `verify.Rules`, with a comment saying what it represents, and is listed in `docs/riferimenti/calcolo.md`.
- Every new external dataset carries source, licence and reading date in the summary and in `docs/riferimenti/calcolo.md`.
- Text from OpenStreetMap enters the page only through `textContent`, never as HTML.
- The page uses no scripts or styles from external domains. If a new origin is needed, update the Content-Security-Policy in `api/main.py` and explain why in the pull request.
- If a real service answers differently from what the code expects, fix the code and add a test with the observed response.
- A defect is handled with the `fix-bug` skill, without waiting to be asked: reproduction first, then a failing test, then the fix, then independent proof.

### Product languages

- Interface and documentation are in Italian and English (issue #38), changed together in the same pull request.
- Page texts live in `web/i18n/it.json` and `web/i18n/en.json` with the same keys. Pipeline texts shown on the page have an `_en` field next to the Italian one.
- README, manifesto and data licence have an `.en.md` version; pages in `docs/` have a twin in `docs/en/`; the methodology page is `methodology.html`.
- Code comments, commits, issues and pull requests are in Italian. Names of commands and options are in English.
- No tables in the README or in texts: prose and lists.

## Specs

- A large issue (several files or areas, or an open decision about behaviour) gets `specs/<issue>-<slug>/spec.md` and `plan.md`. Write them with the `write-spec` skill. A small change needs only its issue.
- A person approves `spec.md` before any code is written.
- Before the pull request, run the `check-spec` skill.
- After the merge a spec is history: do not rewrite it. New behaviour gets a new spec that links to the old one. Code and `docs/` say how things are today.

## Organising the work

These rules apply only to the main session, which acts as tech lead (Opus 5.6 intended). An agent carrying out an assignment follows the assignment and launches no other agents.

The lead reads the issue, decides interfaces and numeric assumptions, writes the spec and the assignments, integrates and opens the pull request. A person merges. Agents are in `.claude/agents/`:

- `developer` (Sonnet): a bounded piece of code with its tests.
- `docs-writer` (Sonnet): README, `docs/` and interface texts in both languages.
- `checker` (Haiku): mechanical read-only checks.
- `reviewer` (Opus): full reading of the diff with a clean context, before every pull request. If the diff touches `pipeline/`, `api/` or `db/`, start a second one in parallel with `model: sonnet`, and tell neither about the other.
- `debugger` (Opus): finds and proves the cause of a defect, before any fix.
- `verifier` (Sonnet): proves that a fix removes the defect, after every fix.

How to delegate:

- The lead makes small changes directly: delegate when the work is independent and large enough to repay the assignment.
- Fix the contract first, then start the agents. An assignment states the goal, requirements covered (`R1`…), assigned files, signatures and formats, acceptance criterion and starting commit.
- A file has one agent at a time, in particular `web/app.js`, the two READMEs, `web/i18n/` and `compose.yaml`.
- At most three agents together; those writing in parallel work in separate worktrees.
- The lead reads the diff and runs the tests personally before the pull request: an agent's report is not proof.
- After two failed attempts by an agent, the work returns to the lead.

Hooks in `.claude/settings.json` check edited Python files with `ruff`, run the tests at the end of a turn that changed files, and refuse a pull request whose exact files were not tested and reviewed. Do what they ask; never work around them.

## Status

Issue #15 (Roadmap), pinned at the top of the list, holds the state of every issue, open decisions, what has been proven on real data and the order of work. Read it before starting.
