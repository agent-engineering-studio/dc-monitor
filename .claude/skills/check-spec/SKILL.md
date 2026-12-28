---
name: check-spec
description: Compares the requirements in specs/<issue>-<slug>/ with the current code and tests of dc-monitor and lists what is missing, partial, contradictory or unrequested. Read-only. Use before opening a pull request for an issue that has a spec, or when the user asks whether the work matches the spec ("rispetta la specifica?", "che cosa manca?"). Not a general code review.
argument-hint: "<issue number>"
---

# Check code against its spec

Read-only: do not edit code, spec or plan, and do not comment on GitHub. Report in the user's language.

1. Open `specs/<issue>-<slug>/spec.md` and `plan.md`. If there is no spec, say so and stop. If its status is not approved, say so first.
2. Take the branch's changes: `git diff $(git merge-base origin/main HEAD)`, with the pull request's target branch in place of `main` if it is another one, plus untracked files from `git status --short`.
3. For every requirement, find the code that satisfies it and the test that would fail without it. A ticked task or an agent's report is not evidence. Run the relevant tests.
4. Read the files in `.claude/rules/` for the areas the diff touches, because a diff does not load them. Check their constraints, the principles in `CLAUDE.md` that the change touches, and the "Must not happen" section.
5. Look for behaviour in the diff that no requirement asks for.

## Report

Start with the outcome: how many requirements are met out of the total. Then list only the gaps, most serious first:

- **Contradictory:** the code does the opposite of a requirement or breaks a principle.
- **Missing:** nothing implements it.
- **Partial:** a case is not covered, or no test proves it.
- **Unrequested:** present in the diff, absent from the spec.

Each gap has the requirement or principle number, `file:line` and a concrete example. Separate what you verified from what you suspect, and name what you could not check. If the branch already has a pull request, list its review comments that nobody has fixed or answered. If there are no gaps, say so. The lead decides whether to fix the code or ask for a change to the spec.
