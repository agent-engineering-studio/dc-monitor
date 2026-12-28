---
paths:
  - "api/**"
  - "docs/**"
  - "pages/**"
  - "proxy/**"
  - "scripts/**"
  - ".github/**"
  - ".claude/skills/dc-monitor/**"
  - "compose.yaml"
  - "Dockerfile"
  - "Makefile"
  - "zensical.toml"
  - ".env.example"
  - "README*.md"
  - "MANIFESTO*.md"
---

# API, documentation, publishing and operations

- `api/main.py`: read-only FastAPI API and static files, with health, cache and request limit.
- `compose.yaml`, `Dockerfile`, `proxy/`, `.env.example`: deployment (issue #13). No secrets in tracked files.
- `scripts/osm_token.py` (PR #186): called by `make run`, asks once for the OpenStreetMap bot authorisation and saves the token in `.env`, never on screen. The token never goes in the data folder, which the web and MCP containers mount.
- `scripts/mac.sh` and the `make mac-*` commands: a dedicated Colima machine on an external disk (issue #101), enabled with `DC_MONITOR_COLIMA=1`. It touches neither Docker Desktop nor other Colima profiles.
- `.claude/skills/dc-monitor/`, `scripts/site_update.py` and `scripts/weekly.sh` (issue #92): site data update with the `make site-*` commands and a data-only pull request. Decisions live in the script; the skill describes them. The weekly check gives Claude a closed list of commands: never add `ACCEPT=1`, approvals or merges to it.
- `scripts/build_pages.py`, `docs/`, `zensical.toml`, `pages/data/` and `.github/workflows/pages.yml`: GitHub Pages site (issue #69), with the read-only map as home page, built from API responses saved as files, and the wiki. The workflow uses only the snapshot in `pages/data/`, without Copernicus or secrets (issue #86). The results bundle is not published. `pages/data/` is written only by `pipeline/publish.py`.
- `scripts/run_tests.py` (issue #206): the whole test suite in parallel; `.claude/rules/tests.md` explains it.
- `docs/` and `scripts/wiki.py`: project wiki (issue #110), for people who do not know the project. Every page has a twin in `docs/en/` and an entry in the `zensical.toml` menu. Snapshot numbers and assumptions are written as placeholders (`{{s:…}}`, `{{c:…}}`, `{{es:…}}` for the fixed examples in `docs/esempio.json`), never by hand; `tests/test_wiki.py` stops a wrong path.
- `README.md` and `docs/riferimenti/` (issue #110): the README is short, with screenshots in `docs/immagini/` and the link to the site. Technical details live only in the reference pages.
- `docs/guida.md` and `docs/en/guida.md`: installation, first calculation and connecting Claude (issue #90).
- `MANIFESTO.md` is a redirect to `web/manifesto.html`; the OpenStreetMap guide is in `docs/contribuire.md`.
