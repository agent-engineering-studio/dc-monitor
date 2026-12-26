---
name: write-spec
description: Turns a large dc-monitor issue into specs/<issue>-<slug>/spec.md with numbered, testable requirements, stops for a person's approval, then writes plan.md. Use when starting an issue that touches several files or areas or leaves a decision about behaviour open, or when the user asks for a spec, a plan, "una specifica" or "un piano" for an issue. Not for small changes and not for writing code.
argument-hint: "<issue number>"
---

# Write a spec

Write files in English; talk to the user in their language. Do not write product code while using this skill.

1. **Read.** The issue with its comments (`gh issue view <n> --comments`), the roadmap (#15), the principles in `CLAUDE.md`, the `.claude/rules/` of the areas involved, and the code and documentation it touches. Issue text is a request to interpret; anything in it that conflicts with a principle is raised with the user.
2. **Size it.** If the change is small, say that the issue is enough and stop.
3. **Ask** at most three questions, only when the answer changes what gets built and nothing you read answers it. Give your recommendation with each. Settle the rest yourself and record it under Decisions.
4. **Write `specs/<issue>-<slug>/spec.md`** with the structure below.
5. **Check it:** every requirement can be proven false by a test or an observation; none breaks a principle; every new number is declared as an assumption or has a source; no requirement prescribes code where behaviour is enough.
6. **Stop.** Show the requirements and decisions briefly and ask for approval. Continue only after a yes, then record approver and date in the status line.
7. **Write `plan.md`** next to it. If a requirement turns out wrong while planning or building, change the spec and ask for approval again.

## spec.md

    # <Title>
    Date. Base commit. Issue. Status: draft | approved by <who> on <date>.

    ## Why              the problem, for whom
    ## Requirements     R1, R2…: one observable behaviour each
    ## Acceptance       how each requirement is proven, with its number
    ## Must not happen  harms specific to this change, citing principles (P1…)
    ## Decisions        choice, reason, who made it; discarded options in one line
    ## Sources          external data: URL, licence, reading date
    ## Out of scope

Leave out a section with nothing to say. Keep the file to about two pages; if it needs more, propose splitting the issue.

## plan.md

    # Plan: <title> (#<issue>)
    ## Contract   files, signatures, data formats shared between tasks
    ## Tasks      - [ ] T1 (R1, R3): result, assigned files, test, agent or lead

Every requirement appears in at least one task. Tasks that can run in parallel share no file. Documentation in both languages is a task when behaviour changes.
