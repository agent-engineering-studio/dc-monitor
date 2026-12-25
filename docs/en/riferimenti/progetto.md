# Licences and code checks

Under which licences code and data are released, how to report an error and what is checked at every change.

## Licences, methodology and corrections

The code is released under the MIT licence (`LICENSE`). The data produced derive from OpenStreetMap and are released under ODbL 1.0: the details, with the attributions required by each source, are in [Data licence](../licenza-dati.md). Those assessments are not legal advice.

Every run writes the sources used, with licence and read date, into the summary and into the sites file, and the page shows them in its footer. The pages `metodologia.html` (Italian) and `methodology.html` (English) explain to a non-technical reader what is estimated, with which assumptions, what the satellite does and what the limits are. The package `/api/countries/{country}/download` contains CSV, GeoJSON, summary and `LICENZA.txt`; in the CSV, cells that would start with `=`, `+`, `-` or `@` are prefixed with an apostrophe, so that a spreadsheet does not run them as formulas.

Anyone who finds an error reports it with the form `.github/ISSUE_TEMPLATE/segnalazione-dato.yml`, reachable from the methodology page. The repository is public: a free GitHub account is enough.

## Automated checks

On every push and pull request the workflow `.github/workflows/ci.yml` runs:

- the tests, without network, including those that block security regressions (`tests/test_security.py`): HTTP headers, country parameter restricted to two letters, country code validated in the Overpass query, no HTML written into the page, no script or style from external domains;
- static analysis with `ruff`, configured in `pyproject.toml`, including bandit's security rules;
- a search for known vulnerabilities in dependencies with `pip-audit`;
- a search for secrets across the whole repository history with `gitleaks`, which shows the file in the logs and never the secret.

Dependency versions are pinned in `requirements.txt` and Dependabot proposes updates to Python, GitHub actions and the Docker image every week.

**Not checked automatically:** the dynamic scan of the API. The HawkScan step is prepared in `ci.yml` with its configuration in `stackhawk.yml`, but it is off because the key is missing. To turn it on you need a StackHawk application, the repository secrets `HAWK_API_KEY` and `HAWK_APP_ID` and the repository variable `HAWKSCAN_ENABLED=true`. Real calls to Overpass and Copernicus are not checked automatically either, nor is the look of the page.
