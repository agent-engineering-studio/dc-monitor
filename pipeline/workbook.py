"""File Excel di una regione (issue #129): i siti con tutti i dati noti, le fonti, ciò che manca e il significato dei campi.

Funzioni pure sui dati già pubblicati: nessun calcolo a parte, i valori sono quelli della mappa. Una cella vuota vuol dire
«non noto», mai zero. Le etichette sono quelle della pagina (web/i18n) e i destinatari quelli del pacchetto del paese
(web/countries), così il file e la pagina «Cosa manca» dicono la stessa cosa. Le medie per zona ENTSO-E restano fuori: non
sono sotto ODbL.
"""
from __future__ import annotations

import io
import json
import re
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from pipeline import export

WEB = Path(__file__).resolve().parent.parent / "web"
MAP_URL = "https://agentengineering.it/dc-monitor/"
AREA_CODE = re.compile(r"^[A-Z]{2}-[A-Z0-9]{1,3}$")          # codice ISO 3166-2: entra nell'indirizzo del file
LANGS = ("it", "en")
TEXTS = json.loads((Path(__file__).parent / "workbook_texts.json").read_text(encoding="utf-8"))
MAX_CELL = 32767                                             # limite di Excel per il testo di una cella
# Stati dell'Unione, come EU in web/facts.js: senza un pacchetto proprio usano le regole comuni.
EU = frozenset("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split())
DATA = ("power", "energy", "generators", "ground_air", "size", "opening", "operator")      # come DATA in web/gaps.js


@lru_cache(maxsize=2)
def _texts(lang: str) -> dict:
    return json.loads((WEB / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=8)
def _pack(country: str) -> dict:
    own = WEB / "countries" / f"{country}.json"
    path = own if own.is_file() else WEB / "countries" / ("EU.json" if country in EU else "other.json")
    return json.loads(path.read_text(encoding="utf-8"))


# --- territorio -------------------------------------------------------------------------------------------------

def area_of(p: dict) -> dict | None:
    """Regione del sito; dove il livello manca (Irlanda) la provincia. Come areaOf in web/gaps.js."""
    a = p.get("place") or {}
    return a.get("region") or a.get("province") or None


def areas(collection: dict) -> dict[str, str]:
    """Codice e nome dei territori con almeno un sito e un codice da usare nell'indirizzo."""
    found = (area_of(f["properties"]) or {} for f in collection["features"])
    return dict(sorted((a["code"], a["name"]) for a in found if AREA_CODE.match(a.get("code") or "")))


def file_name(code: str, name: str) -> str:
    """dc-monitor_IT-25_Lombardia.xlsx; uguale a excelFile in web/territory.js."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", plain).strip("-")
    return f"dc-monitor_{code}{'_' + slug if slug else ''}.xlsx"


# --- che cosa si sa di un sito: le stesse regole di web/facts.js, confrontate in tests/test_workbook.py ---------------

def operator_of(p: dict) -> tuple[str, str | None]:
    if p.get("operator"):
        return p["operator"], "osm"
    c = (p.get("cited") or {}).get("operator")
    every = [c, *(c.get("others") or [])] if c else []
    sure = [x for x in every if x["site_link"] == "certo"]
    return ", ".join(x["value"] for x in sure or every), "cited" if sure else "probable" if every else None


def _cited(d: dict | None) -> bool:
    return bool(d) and bool(re.match(r'^https://[^\s"<>]+$', d.get("source_url") or ""))


def _opening(p: dict) -> dict:
    return (p.get("cited") or {}).get("in_service") or {}


def _used(d: dict | None) -> bool:
    return bool(d) and d.get("status") == "used"


def search_for(p: dict, datum: str, rows: list[dict]) -> dict | None:
    """La ricerca più precisa che vale per il sito: sito, regione, paese."""
    scopes = (p["id"], ((p.get("place") or {}).get("region") or {}).get("code"), "*")
    return next((r for k in scopes if k for r in rows if r["scope"] == k and r["datum"] == datum), None)


def datum_state(p: dict, datum: str, summary: dict) -> tuple[str | None, dict | None]:
    """Stato di un dato e ricerca da cui viene. None: l'istantanea non dice che cosa si è cercato."""
    op, o, air = operator_of(p)[1], _opening(p), p.get("air_station")
    combustion = ((p.get("onsite_generation") or {}).get("by_class") or {}).get("combustione")
    have = {"power": _used(p.get("declared")), "energy": _used(p.get("declared_energy")), "generators": False,
            "ground_air": bool(air) and air.get("no2_ug_m3") is not None, "size": p["kind"] != "point",
            "opening": o.get("site_link") == "certo" and o.get("precision") != "prevista", "operator": op in ("osm", "cited")}
    part = {"power": _cited(p.get("declared")), "energy": _cited(p.get("declared_energy")), "generators": bool(combustion),
            "ground_air": bool(air), "size": False, "opening": bool(o.get("value")), "operator": op == "probable"}
    if have[datum] or part[datum]:
        return ("known" if have[datum] else "partial"), None
    rows = summary.get("source_searches")
    if not isinstance(rows, list):
        return None, None
    hit = search_for(p, datum, rows)
    return ({"pubblico_non_riusabile": "closed", "non_trovato": "notfound"}[hit["status"]] if hit else "unsearched"), hit


def asked_data(summary: dict) -> list[str]:
    """Dati di cui si può dire che mancano: ciò che l'istantanea non ha mai letto resta fuori. Come shown in web/gaps.js."""
    return [k for k in DATA if (k != "opening" or summary.get("cited") is not None)
            and (k != "ground_air" or (summary.get("air_stations") or {}).get("performed"))]


# --- colonne del foglio dei siti --------------------------------------------------------------------------------

def _words(lang: str, it: str, en: str) -> str:
    return it if lang == "it" else en


def _t(lang: str, key: str, code: object) -> str | None:
    return None if code in (None, "") else _texts(lang).get(f"{key}.{code}", str(code))


def refuted(p: dict) -> bool:
    """Sito smentito dal satellite: vale zero perché escluso dal calcolo, e zero non è la sua stima (come nella scheda)."""
    return (p.get("verification") or {}).get("status") == "smentito"


def no_estimate(p: dict) -> bool:
    """Sito fuori dal calcolo: smentito, o non ancora in funzione alla data della stima (issue #140)."""
    return refuted(p) or bool(p.get("service"))


def _basis(p: dict, lang: str) -> str:
    if d := p.get("service"):
        return _texts(lang)["say.idle." + d["state"]]
    if refuted(p):
        return _texts(lang)["say.zeroed"]
    use = export._declared(p)[3]
    if use == "sostituisce":
        return _words(lang, "dichiarata da una fonte", "declared by a source")
    if use == "limita":
        return _words(lang, "calcolata, con un massimo dichiarato", "calculated, with a declared maximum")
    if (p.get("documented_area") or {}).get("status") == "used":
        how = _words(lang, "calcolata dalla superficie indicata da una fonte", "calculated from the area given by a source")
    elif p["kind"] == "point":
        how = _words(lang, "valore standard, la superficie non è nota", "standard value, the floor area is not known")
    else:
        how = _words(lang, "calcolata dalla superficie", "calculated from the floor area")
    scaled = (p.get("calibration") or {}).get("factor") not in (None, 1)
    return how + (_words(lang, "; riportata al totale nazionale", "; scaled to the national total") if scaled else "")


def _use(value: str, lang: str) -> str | None:
    en = {"sostituisce": "replaces the estimate", "limita": "limits the estimate", "nessuno": "not used"}
    it = {"sostituisce": "sostituisce la stima", "limita": "limita la stima", "nessuno": "non usato"}
    return (it if lang == "it" else en).get(value)


def _bound(value: str, lang: str) -> str | None:
    return {"inferiore": _words(lang, "almeno", "at least"), "superiore": _words(lang, "al massimo", "at most"),
            "puntuale": _words(lang, "valore preciso", "exact value"), "non_noto": None}.get(value, value or None)


def _operator_source(p: dict, lang: str) -> str | None:
    return {"osm": "OpenStreetMap", "cited": _words(lang, "fonte citata", "cited source"),
            "probable": _words(lang, "fonte citata, legame probabile", "cited source, probable link")}.get(operator_of(p)[1])


def _opening_note(p: dict, lang: str) -> str | None:
    o = _opening(p)
    notes = [{"entro": _words(lang, "entro questa data", "by this date"),
              "prevista": _words(lang, "prevista, non confermata", "planned, not confirmed")}.get(o.get("precision"))]
    if o and o.get("site_link") != "certo":
        notes.append(_words(lang, "legame probabile con il sito", "probable link to the site"))
    return "; ".join(n for n in notes if n) or None


def _generators(p: dict, lang: str) -> str | None:
    found = ((p.get("onsite_generation") or {}).get("by_class") or {}).items()
    return ", ".join(_texts(lang).get(f"onsite.{c}", "{n} " + c).replace("{n}", str(n)) for c, n in found) or None


def _seen(p: dict, lang: str, what: str) -> str | None:
    v = p.get("verification")
    return _t(lang, "say.building" if what == "building" else "say.air", v[what]["result"]) if v else None


def _signals(p: dict, lang: str) -> str | None:
    c = p.get("criticality")
    return None if not c else ", ".join(_t(lang, "crit", s["code"]) for s in c["signals"]) or None


def _place(p: dict, level: str) -> str | None:
    return ((p.get("place") or {}).get(level) or {}).get("name")


def _block(block: str, key: str):
    return lambda p, _l: (p.get(block) or {}).get(key)


# Colonne del foglio dei siti: codice, valore(proprietà, lingua), larghezza e formato. Titoli e significati stanno in
# workbook_texts.json. Latitudine e longitudine vengono dalla geometria.
def _range(field: str, fmt: str) -> list[tuple]:
    """Le tre colonne di una stima, sempre insieme: basso, centrale, alto."""
    return [(f"{field}_{k}", lambda p, _l, k=k: None if no_estimate(p) else p[field][k], 14, fmt) for k in ("low", "central", "high")]


COLUMNS = [
    ("id", lambda p, _l: p["id"], 14, None),
    ("name", lambda p, _l: p["name"], 30, None),
    ("operator", lambda p, _l: operator_of(p)[0], 26, None),
    ("operator_source", _operator_source, 24, None),
    ("province", lambda p, _l: _place(p, "province"), 18, None),
    ("municipality", lambda p, _l: _place(p, "municipality"), 22, None),
    ("lat", None, 11, "0.00000"),
    ("lon", None, 11, "0.00000"),
    ("kind", lambda p, lang: _t(lang, "kind", p["kind"]), 11, None),
    ("footprint_m2", lambda p, _l: p["footprint_m2"] if p["kind"] != "point" else None, 12, "#,##0"),
    ("levels", lambda p, _l: p.get("levels"), 8, None),
    *_range("it_mw", "#,##0.0##"),
    ("power_basis", _basis, 48, None),
    *_range("mwh_y", "#,##0"),
    *_range("tco2_y", "#,##0"),
    ("confidence", lambda p, lang: None if no_estimate(p) else _t(lang, "confidence", p["confidence"]), 14, None),
    ("ci_g_kwh", lambda p, _l: p.get("ci_g_kwh"), 12, "#,##0.0"),
    ("declared_mw", _block("declared", "it_mw"), 12, "#,##0.0##"),
    ("declared_type", lambda p, lang: _t(lang, "declaredType", (p.get("declared") or {}).get("value_type")), 24, None),
    ("declared_bound", lambda p, lang: _bound(export._declared(p)[2], lang), 16, None),
    ("declared_use", lambda p, lang: _use(export._declared(p)[3], lang), 20, None),
    ("declared_mwh", _block("declared_energy", "energy_mwh"), 14, "#,##0"),
    ("declared_mwh_year", _block("declared_energy", "year"), 12, "0"),
    ("declared_mwh_use", lambda p, lang: _use(export._declared_energy(p)[1], lang), 20, None),
    ("opening", lambda p, _l: _opening(p).get("value"), 12, None),
    ("opening_note", _opening_note, 26, None),
    ("generators", _generators, 22, None),
    ("satellite_ground", lambda p, lang: _seen(p, lang, "building"), 40, None),
    ("satellite_air", lambda p, lang: _seen(p, lang, "no2"), 40, None),
    ("zone_no2", _block("criticality", "air_umol_m2"), 14, "0.0"),
    ("signals", _signals, 30, None),
    ("air_station", _block("air_station", "name"), 28, None),
    ("air_station_km", _block("air_station", "distance_km"), 12, "0.0"),
    ("air_station_no2", _block("air_station", "no2_ug_m3"), 12, "0.0"),
    ("air_station_year", _block("air_station", "year"), 10, "0"),
    ("osm_url", lambda p, _l: p["osm_url"], 44, None),
]


def _title(key: str, lang: str) -> str:
    f, i = TEXTS["fields"][key], LANGS.index(lang)
    return f["title"][i] + (f' ({f["unit"][i]})' if f["unit"][i] else "")


# --- righe dei fogli ----------------------------------------------------------------------------------------------

def site_rows(feats: list[dict], lang: str) -> list[list]:
    out = []
    for f in feats:
        lon, lat = f["geometry"]["coordinates"]
        out.append([{"lat": lat, "lon": lon}[c[0]] if c[1] is None else c[1](f["properties"], lang) for c in COLUMNS])
    return out


def source_rows(feats: list[dict], lang: str) -> list[list]:
    """Una riga per ogni valore preso da una fonte, compresi quelli che la stima non usa."""
    tx, out = _texts(lang), []

    def add(p, datum, value, d, note=None):
        label = (TEXTS["declared_power"][LANGS.index(lang)] if datum == "power" else tx["service.title"] if datum == "service"
                 else tx["datum." + datum])
        out.append([p["id"], p["name"], label, value, d.get("quote"), d.get("source_title"), d.get("source_url"),
                    d.get("published_date"), d.get("read_at"), note])

    for f in feats:
        p = f["properties"]
        for block, datum, value in (
            ("declared", "power", lambda d: f'{d["it_mw"]:g} MW, {_t(lang, "declaredType", d["value_type"])}'),
            ("declared_energy", "energy", lambda d: f'{d["energy_mwh"]:g} MWh ({d["year"]})')):
            if d := p.get(block):
                for x in (d, *(d.get("others") or [])):
                    add(p, datum, value(x), x, x.get("scope_note_en" if lang == "en" else "scope_note"))
        for key, datum in (("operator", "operator"), ("in_service", "opening")):
            if d := (p.get("cited") or {}).get(key):
                for x in (d, *(d.get("others") or [])):
                    add(p, datum, x["value"], x, None if x["site_link"] == "certo" else tx["cited.probable"])
        if d := p.get("service"):
            add(p, "service", tx["service." + d["state"]], d, d["note_en" if lang == "en" else "note"])
        if d := p.get("documented_area"):
            role = ("area.out" if no_estimate(p) else "area.declared" if (p.get("declared") or {}).get("status") == "used"
                    else "area.used" if d["status"] == "used" else "area.reason." + d["reason"])
            note = " ".join(x for x in (tx[role], d["note_en" if lang == "en" else "note"]) if x)
            add(p, "area", f'{d["area_m2"]:g} m²' if d["area_m2"] else tx["area.unknown"], d, note)
        if (a := p.get("air_station")) and a.get("no2_ug_m3") is not None:
            add(p, "ground_air", f'{a["no2_ug_m3"]:g} µg/m³ ({a["year"]})', {"source_title": a["name"], "source_url": a["url"]})
    return out


def missing_rows(feats: list[dict], summary: dict, lang: str) -> list[list]:
    """Una riga per ogni dato che manca a un sito, con lo stato della ricerca e a chi chiederlo."""
    tx, pack, out = _texts(lang), _pack(summary["country"]), []

    def ask(k):
        if k == "operator":
            return tx["gaps.askOperator"]
        info = pack["data"].get(k)
        title = pack["recipients"][info["recipient"]]["title"] if info else tx["gaps.askUnknown"]
        return title if isinstance(title, str) else title[lang]

    def add(code, name, k, state, hit):
        hit = hit or {}
        out.append([code, name, tx["datum." + k], tx["state.datum." + state] if state else None, ask(k),
                    (lang == "en" and hit.get("note_en")) or hit.get("note"), hit.get("url"), hit.get("checked_at")])

    for f in feats:
        p = f["properties"]
        for k in asked_data(summary):
            state, hit = datum_state(p, k, summary)
            if state != "known":
                add(p["id"], p["name"], k, state, hit)
    return out


def license_rows(summary: dict, lang: str) -> list[list]:
    def own(s, k):
        return (lang == "en" and s.get(k + "_en")) or s.get(k)

    lic = summary["license"]
    return [["dc-monitor", _words(lang, lic["notice"], TEXTS["notice"][1]),
             lic["license"], lic["license_url"], MAP_URL, None],
            *([own(s, "name"), own(s, "attribution"), own(s, "license"), s.get("license_url"), s.get("url"), s.get("read_at")]
              for s in summary["sources"])]


def field_rows(lang: str) -> list[list]:
    i = LANGS.index(lang)
    return [[_title(c[0], lang), c[0], (f := TEXTS["fields"][c[0]])["unit"][i], f["meaning"][i], f["meaning"][1 - i]] for c in COLUMNS]


def readme_rows(name: str, n: int, summary: dict, lang: str, total: int | None = None) -> list[list]:
    """`total`: siti del territorio in tutto il paese; se il riquadro ne lascia fuori, il foglio lo dice (issue #115)."""
    x, lic, zone = TEXTS["readme"][lang], summary["license"], summary.get("zone")
    facts = [n, summary["generated_at"][:10], f'{lic["license"]}, {lic["license_url"]}', MAP_URL + ("?lang=en" if lang == "en" else "")]
    where = [[x["zone"][0], x["zone"][1] + (f': {zone["name"]}' if zone.get("name") else "") + "."
              + (" " + x["part"].replace("{n}", str(n)).replace("{of}", str(total)) if total and total > n else "")
              + (" " + x["more"].replace("{n}", str(away)) if (away := zone.get("unplaced_outside")) else "")]] if zone else []
    return [[x["title"].replace("{name}", name)], [x["notice"]], [],
            *([k, v] for k, v in zip(x["facts"], facts, strict=True)), *where, [], *x["notes"]]


# --- scrittura (openpyxl si carica solo qui: publish.py usa le righe e resta con la libreria standard) ---

def _clean(value: object) -> object:
    """Testo vuoto come cella vuota; niente formule né caratteri che Excel rifiuta: i nomi li scrive chiunque."""
    if not isinstance(value, str):
        return value
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    text = ILLEGAL_CHARACTERS_RE.sub("", value)
    return export.safe_cell(text)[:MAX_CELL] if text else None


def _sheet(wb, title: str, head: list[str] | None, rows: list[list], widths: list[int], wrap: bool = True) -> None:
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    ws = wb.create_sheet(title)
    for row in ([head] if head else []) + rows:
        ws.append([_clean(x) for x in row])
    for col, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = width
    if wrap:
        for row in ws.iter_rows():
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    if head:
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="E8E4DC")
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "C2" if head[0] in ("Codice", "Code") or len(head) == len(COLUMNS) else "A2"
        ws.auto_filter.ref = ws.dimensions


def workbook(code: str, collection: dict, summary: dict, lang: str = "it") -> bytes:
    """Il file della regione `code`. KeyError se nessun sito sta in quella regione."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    name = areas(collection)[code]
    collection, summary = export._without_zones(collection, summary)
    feats = [f for f in collection["features"] if (area_of(f["properties"]) or {}).get("code") == code]
    feats.sort(key=lambda f: (-f["properties"]["tco2_y"]["central"], f["properties"]["id"]))
    total = (((summary.get("zone") or {}).get("areas") or {}).get(code) or {}).get("sites")
    wb, heads, sheets = Workbook(), TEXTS["heads"][lang], TEXTS["sheets"][lang]
    wb.remove(wb.active)
    wb.properties.title, wb.properties.creator = f"dc-monitor, {name}", "dc-monitor"
    wb.properties.created = wb.properties.modified = datetime.fromisoformat(summary["generated_at"]).replace(tzinfo=None)
    _sheet(wb, sheets[0], None, readme_rows(name, len(feats), summary, lang, total), [24, 100])
    wb[sheets[0]]["A1"].font = Font(bold=True, size=16)
    wb[sheets[0]]["A1"].alignment = wb[sheets[0]]["A2"].alignment = Alignment(wrap_text=False)
    wb[sheets[0]]["A2"].font = Font(bold=True)
    wb[sheets[0]]["B4"].alignment = Alignment(horizontal="left")       # il numero dei siti, accanto alla sua etichetta
    _sheet(wb, sheets[1], [_title(c[0], lang) for c in COLUMNS], site_rows(feats, lang), [c[2] for c in COLUMNS], wrap=False)
    for col, c in enumerate(COLUMNS, 1):
        if c[3]:
            for row in range(2, len(feats) + 2):
                wb[sheets[1]].cell(row, col).number_format = c[3]
    _sheet(wb, sheets[2], heads["fonti"], source_rows(feats, lang), [14, 28, 22, 24, 60, 40, 44, 13, 13, 50])
    _sheet(wb, sheets[3], heads["mancanti"], missing_rows(feats, summary, lang), [14, 28, 28, 28, 34, 60, 44, 13])
    _sheet(wb, sheets[4], heads["campi"], field_rows(lang), [34, 20, 12, 60, 60])
    _sheet(wb, sheets[5], heads["licenze"], license_rows(summary, lang), [50, 50, 24, 44, 44, 13])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
