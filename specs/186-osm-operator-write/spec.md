# Add the missing operator to OpenStreetMap

Date: 2026-12-27. Base commit: e682733. Pull request: #186. Status: requested by Giuseppe Zileni on 2026-12-27
(decision card "automatic edits", then "authenticate the application from the containers, credentials in .env").

Adds to `specs/183-satellite-gaps-osm/`, which left writing to OpenStreetMap out of scope: its R7 sentence
"No code writes to OpenStreetMap" no longer holds for `pipeline/osm_bot.py`.

## Requirements

- R1. After a scheduled country run, the worker adds `operator` to objects that have none, when the project holds
  exactly one cited operator, linked "certo". No tag overwritten, no object created, moved or deleted, no object
  written twice, at most 50 per run (assumption), Italy only.
- R2. It writes only with a bot account token and the address of the community discussion. Both empty by default.
- R3. Jobs asked by the MCP server, the weekly check or a person never write.
- R4. Credentials come from `.env` into the worker container; `make osm-login` turns the OAuth 2 client id and
  secret into the token.
- R5. The wiki page and the community post in this folder state what the code does.

## Must not happen

- A token or client secret in a tracked file (P5).
- A write from tests.

## Sources

- https://wiki.openstreetmap.org/wiki/OAuth and https://wiki.openstreetmap.org/wiki/API_v0.6, read 2026-12-27.
