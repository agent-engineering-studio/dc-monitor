# Plan: the report is approved together with the data pull request (#203)

## Contract

- `report.published(rep) -> dict`: the copy for the site, `status: "pubblicato"`, `approval: null`; an old approved report is returned unchanged.
- `report.is_public(rep)`: true for `pubblicato` and for an old, intact `approvato`.
- `publish.publish(..., report=True)`, option `--no-report`; `site_update.py prepare --no-report`; `make site-prepare REPORT=0`.
- `site_update.report_lines(files, country) -> list[str]`: the report as safe markdown.

## Tasks

- [x] T1 (R1, R3, R4, R6): `pipeline/report.py`, `pipeline/publish.py`, `web/report.*`, i18n, tests. Lead.
- [x] T2 (R2, R3, R7): `scripts/site_update.py`, `Makefile`, tests. Lead.
- [x] T3 (R5): remove the old procedure from `report.py`, `worker.py`, `mcp_server.py`, tests. Lead.
- [x] T4 (R8): `docs/`, `docs/en/`, `.claude/`. Lead.
