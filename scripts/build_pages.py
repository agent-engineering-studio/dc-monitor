"""Sito GitHub Pages di dc-monitor (issue #69): documentazione e mappa in sola lettura.

    python -m scripts.build_pages docs --out build/docs                     # pagine per Zensical
    python -m scripts.build_pages map --data pages/data --out site/mappa \\
        --tiles basemap.pmtiles                                             # mappa statica
    python -m scripts.build_pages home --site site                          # la mappa come pagina iniziale

La mappa statica sono le pagine di web/ più le risposte dell'API salvate come file. Le risposte si chiedono
all'API vera, in memoria (TestClient), sui dati dell'istantanea: i numeri restano quelli calcolati dalla
pipeline, senza un secondo codice che li ricopi. Nessuna chiamata di rete.

Le pagine della wiki stanno in docs/, con i numeri presi dall'istantanea (scripts/wiki.py, issue #110).
README, manifesto e licenza dei dati si copiano dalla radice del
repository, con i collegamenti fra loro adattati al sito e quelli verso altri file portati su GitHub.
"""
from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shutil
from pathlib import Path

from pipeline import osm_missing, workbook
from scripts import wiki

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/agent-engineering-studio/dc-monitor"

# Documenti della radice e dove vanno nel sito; le pagine scritte apposta stanno in docs/.
DOCS = {
    "README.md": "readme.md",
    "README.en.md": "en/readme.md",
    "MANIFESTO.md": "manifesto.md",
    "MANIFESTO.en.md": "en/manifesto.md",
    "LICENZA_DATI.md": "licenza-dati.md",
    "LICENZA_DATI.en.md": "en/licenza-dati.md",
}

# La stessa politica dell'API in modalità pmtiles (api.main.content_security_policy), come <meta> perché
# GitHub Pages non permette intestazioni proprie. frame-ancestors in un <meta> non vale e si omette.
STATIC_CSP = ("default-src 'self'; script-src 'self'; worker-src 'self'; img-src 'self' data: blob:; "
              "connect-src 'self'; style-src 'self' 'unsafe-inline'")

_LINK = re.compile(r"\]\(([^)\s]+)\)")


# --- funzioni pure ---------------------------------------------------------------------------------------------

def static_path(url: str, ext: str | None = None) -> str:
    """Percorso del file che sostituisce una risposta dell'API, come lo calcola web/api.js.

    "/api/countries/IT/summary" -> "api/countries/IT/summary.json"; "?lang=en" entra nel nome
    ("report.en.json"); un indirizzo con estensione (".png") la tiene; ext la impone (".zip").
    """
    path, _, query = url.partition("?")
    lang = dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("lang")
    last = path.rsplit("/", 1)[-1]
    suffix = ext if ext is not None else ("" if "." in last else ".json")
    return path.lstrip("/") + (f".{lang}" if lang else "") + suffix


def static_head(html: str) -> str:
    """Segna la pagina come statica e le dà la Content-Security-Policy, subito dopo <meta charset>."""
    tags = ('\n  <meta name="dc-monitor-static" content="github-pages">'
            f'\n  <meta http-equiv="Content-Security-Policy" content="{STATIC_CSP}">')
    marker = '<meta charset="utf-8">'
    if marker not in html:
        raise ValueError("pagina senza <meta charset=\"utf-8\">: non so dove aggiungere i meta")
    return html.replace(marker, marker + tags, 1)


def rewrite_links(text: str, source: str, dest: str) -> str:
    """Collegamenti relativi di un documento della radice, riportati al sito.

    Un documento elencato in DOCS diventa il percorso relativo alla sua pagina; un altro file del repository
    diventa il suo indirizzo su GitHub; indirizzi assoluti e ancore restano come sono.
    """
    def fix(m: re.Match) -> str:
        target = m.group(1)
        if re.match(r"^[a-z]+:|^#|^/", target):
            return m.group(0)
        file, _, anchor = target.partition("#")
        file = posixpath.normpath(posixpath.join(posixpath.dirname(source), file))
        if file in DOCS:
            new = posixpath.relpath(DOCS[file], posixpath.dirname(dest) or ".")
        elif file.startswith("docs/"):                    # immagini e pagine già nel sito
            new = posixpath.relpath(file.removeprefix("docs/"), posixpath.dirname(dest) or ".")
        else:
            new = f"{REPO}/blob/main/{file}"
        return f"]({new}{'#' + anchor if anchor else ''})"
    return _LINK.sub(fix, text)


# --- costruzione -----------------------------------------------------------------------------------------------

def build_docs(out: Path, root: Path = ROOT, data: Path | None = None) -> list[str]:
    """Pagine per Zensical: docs/ con i numeri dell'istantanea, più i documenti della radice con i collegamenti adattati."""
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(root / "docs", out, ignore=shutil.ignore_patterns("schemi", "esempio.json"))
    fill = {lang: wiki.filler(data or root / "pages" / "data", root / "docs", lang) for lang in ("it", "en")}
    for file in out.rglob("*.md"):
        page = file.relative_to(out).as_posix()
        try:
            text = fill["en" if page.startswith("en/") else "it"](file.read_text(encoding="utf-8"))
        except wiki.WikiError as e:
            raise SystemExit(f"docs/{page}: {e}") from None
        file.write_text(wiki.language_link(text, page), encoding="utf-8")
    for src, dest in DOCS.items():
        text = (root / src).read_text(encoding="utf-8")
        (out / dest).parent.mkdir(parents=True, exist_ok=True)
        (out / dest).write_text(rewrite_links(text, src, dest), encoding="utf-8")
    return sorted(str(p.relative_to(out)) for p in out.rglob("*.md"))


def build_map(data: Path, out: Path, tiles: Path | None = None, root: Path = ROOT) -> list[str]:
    """Pagine di web/ e risposte dell'API salvate come file. Restituisce i file di dati scritti."""
    os.environ.pop("DC_MONITOR_DATABASE_URL", None)       # l'istantanea viene dai file, mai da una base di dati
    os.environ["DC_MONITOR_DATA"] = str(data)             # la cartella è esplicita: DATA_ROOT non conta (issue #88)
    from fastapi.testclient import TestClient

    from api import main as api_main

    api_main.DATA, api_main.TILES = data, data / "tiles"
    api_main.ZONE = None                                  # il sito pubblico mostra tutta la nazione (issue #115)
    api_main.AUTOLOAD, api_main.BASEMAP, api_main.RATE_LIMIT = "", "pmtiles", 0

    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(root / "web", out)
    for page in out.glob("*.html"):
        page.write_text(static_head(page.read_text(encoding="utf-8")), encoding="utf-8")

    written: list[str] = []

    def save(client, url: str, ext: str | None = None, required: bool = True) -> object | None:
        r = client.get(url)
        if r.status_code == 404 and not required:
            return None
        r.raise_for_status()
        path = out / static_path(url, ext)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
        written.append(static_path(url, ext))
        return r.json() if path.suffix == ".json" else None

    with TestClient(api_main.app) as c:
        save(c, "/api/config")
        (out / "api" / "status.json").write_text(json.dumps({"state": "pronto", "country": None, "message": ""}))
        written.append("api/status.json")
        countries = save(c, "/api/countries")
        if not countries:
            raise SystemExit(f"nessun paese in {data}: manca summary_XX.json")
        save(c, "/api/world/summary", required=False)
        save(c, "/api/world/sites", required=False)
        for cc in countries:
            base = f"/api/countries/{cc}"
            sites = save(c, base + "/sites")
            save(c, base + "/summary")
            save(c, base + "/analysis", required=False)
            # il pacchetto dei risultati non si pubblica (decisione del 23/12/2026, #72): resta d'uso locale
            save(c, base + "/download", ext=".zip")
            for code in workbook.areas(sites):          # un file Excel per regione e per lingua (issue #129)
                for lang in ("it", "en"):
                    save(c, f"{base}/regions/{code}/excel?lang={lang}", ext=".xlsx")
            for lang in ("it", "en"):       # una bozza non letta da una persona non si pubblica (#23)
                url = f"{base}/report?lang={lang}"
                r = c.get(url)
                if r.status_code == 200 and r.json()["public"]:
                    save(c, url)
            if (data / f"history_{cc}.json").is_file():
                save(c, base + "/history")
                for f in sites["features"]:
                    save(c, f"/api/sites/{f['properties']['id']}/history")
            if (data / f"observations_{cc}.json").is_file():
                for f in sites["features"]:
                    save(c, f"{base}/sites/{f['properties']['id']}/observations")
            no2 = save(c, base + "/no2", required=False)
            for m in (no2 or {}).get("months", []):
                save(c, f"{base}/no2/{m['month']}.png")

    for cc in countries:            # compiti per chi mappa (issue #183): solo siti e campi mancanti, nessun valore citato
        sites = json.loads((out / static_path(f"/api/countries/{cc}/sites")).read_text(encoding="utf-8"))
        name = f"osm-tasks_{cc}.geojson"
        (out / name).write_text(json.dumps(osm_missing.tasks(sites["features"]), ensure_ascii=False), encoding="utf-8")
        written.append(name)

    if (data / "opendata").is_dir():         # registro open data (issue #113): file già pronti, a un indirizzo stabile
        shutil.copytree(data / "opendata", out / "opendata")
        written += [p.relative_to(out).as_posix() for p in sorted((out / "opendata").rglob("*")) if p.is_file()]

    if tiles is not None:
        (out / "tiles").mkdir(exist_ok=True)
        shutil.copyfile(tiles, out / "tiles" / api_main.PMTILES_FILE)
    return written


def home_page(html: str) -> str:
    """La pagina della mappa per la radice del sito: <base> fa cercare script, stili e dati in mappa/, senza copiarli."""
    marker = '<meta charset="utf-8">'
    if 'name="dc-monitor-static"' not in html or marker not in html:
        raise ValueError("non è la pagina statica della mappa")
    return html.replace(marker, marker + '\n  <base href="mappa/">', 1)


EN_HOME = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>dc-monitor</title>
  <meta http-equiv="refresh" content="0; url=../?lang=en">
</head>
<body><p><a href="../?lang=en">Open the map</a></p></body>
</html>
"""


def build_home(site: Path) -> None:
    """La mappa è la prima cosa che si vede (issue #110). en/ era la presentazione in inglese: ora porta alla mappa."""
    page = home_page((site / "mappa" / "index.html").read_text(encoding="utf-8"))
    (site / "index.html").write_text(page, encoding="utf-8")
    (site / "en").mkdir(exist_ok=True)
    (site / "en" / "index.html").write_text(EN_HOME, encoding="utf-8")
    # Zensical ha una sola lingua per sito: senza questo un lettore di schermo leggerebbe l'inglese con pronuncia italiana
    for file in (site / "en").rglob("*.html"):
        file.write_text(file.read_text(encoding="utf-8").replace('<html lang="it"', '<html lang="en"', 1), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="Sito GitHub Pages di dc-monitor (issue #69)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("docs", help="pagine della documentazione per Zensical")
    d.add_argument("--out", type=Path, default=ROOT / "build" / "docs")
    m = sub.add_parser("map", help="mappa in sola lettura dai dati di un'istantanea")
    m.add_argument("--data", type=Path, default=ROOT / "pages" / "data")
    m.add_argument("--out", type=Path, default=ROOT / "site" / "mappa")
    m.add_argument("--tiles", type=Path, help="file PMTiles dello sfondo; senza, la mappa resta senza sfondo")
    h = sub.add_parser("home", help="la mappa come pagina iniziale; dopo docs e map")
    h.add_argument("--site", type=Path, default=ROOT / "site")
    a = ap.parse_args()
    if a.cmd == "docs":
        print("\n".join(build_docs(a.out)))
    elif a.cmd == "home":
        build_home(a.site)
    else:
        files = build_map(a.data, a.out, a.tiles)
        print(f"{len(files)} file di dati in {a.out}")


if __name__ == "__main__":
    main()
