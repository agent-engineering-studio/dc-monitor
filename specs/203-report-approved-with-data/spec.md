# The report is approved together with the data pull request

27 December 2026. Base commit 11e8b98. Issue #203. Status: draft. The maintainer chose the approach and asked for the issue to be solved on 27 December 2026; this text is approved by merging its pull request.

## Why

To publish the country report, a person opens two drafts, copies two codes, types a name and confirms in a terminal. Every calculation starts this again, and without it the report disappears from the site. The person already decides on the same data in the pull request.

## Requirements

- **R1.** A prepared snapshot contains the report in both languages when the two drafts exist, are intact and refer to the same data as the snapshot. Otherwise it contains neither, and the preparation says why.
- **R2.** The data pull request opened with `make site-pr` shows the full text of the report in Italian and English, marks the paragraphs written by a model, and says that merging approves both data and report. A note never hides that text. Whoever prepares the snapshot by hand or through the MCP server is told the same.
- **R3.** `make site-prepare REPORT=0` prepares the data without the report. The pull request then says that the report is not included.
- **R4.** The published report says that it was published with the data after a person's approval. It names nobody. Local drafts stay marked as drafts, not to be cited, and are not indexed.
- **R5.** The codes, the typed name, `--approve`, `--read`, `--guided` and `make report-approve` no longer exist.
- **R6.** Reports already approved with the old procedure stay readable and keep their name and date, until their text changes.
- **R7.** Third-party names in the report cannot create mentions, HTML or formatting in the pull request.
- **R8.** Guide, reference pages and instructions for Claude describe the new procedure, in both languages where they exist in both.

## Acceptance

- R1, R3: publishing tests with intact, altered, missing and out-of-date drafts, and with the option.
- R2, R7: tests on the pull request text, with a model paragraph and hostile names.
- R4, R6: tests on the page's status, the API header and both kinds of published report.
- R5: the options are refused; no reference is left outside `specs/`.
- R8: wiki tests and reading of both languages.

## Must not happen

- A report or a merge approved by a program (P3): no tool merges, and the weekly run only opens the pull request.
- A local draft presented as published or approved.
- A report that refers to data other than those published next to it (P2).

## Decisions

- **Merging the data pull request is the approval** (maintainer). P3 does not change: a person still decides. What is lost is the evidence that both drafts were opened.
- **No name in the published report.** The pull request on GitHub records who merged it and when.
- **The worker no longer copies approved reports to `reports_approved/`.** The repository's history keeps every published report. Existing copies are not touched.
- **Discarded: a button on the local page.** It would remain a second approval to repeat after every calculation.

## Out of scope

- The content of the report and the checks on model paragraphs.
