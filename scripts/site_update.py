#!/usr/bin/env python3
"""Aggiorna i dati del sito statico con una pull request di soli dati (issue #92). Si usa tramite make.

    python3 scripts/site_update.py due       --country IT    # c'è un aggiornamento da fare? Non serve Docker
    python3 scripts/site_update.py status    --country IT [--wait SECONDI]
    python3 scripts/site_update.py refresh   --country IT    # accoda il calcolo solo se serve; lo usa make mac-start
    python3 scripts/site_update.py prepare   --country IT [--accept-changes]
    python3 scripts/site_update.py open-pr   --country IT [--note-file FILE] [--dry-run]

Con --json esce un oggetto JSON su stdout e i messaggi vanno su stderr. L'ultima riga è sempre «esito: …».

Il checkout dell'utente non si tocca: si confronta con origin/main (dopo un «git fetch origin main») e il commit
nasce in un worktree temporaneo, sempre rimosso, senza rami locali. Nessun merge, nessun push su main, nessun push
forzato. Solo libreria standard, Python 3.9 o successivo.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from pipeline import paths  # noqa: E402  (solo libreria standard)

STAGING = "site_update"            # sottocartella dei dati per la preparazione
SNAPSHOT = "pages-data"            # l'istantanea preparata, dentro STAGING
STATE = "stato.json"               # accanto all'istantanea, mai dentro
REPORT_LINE_MAX = 4000            # una riga del report nella pull request
BODY = "pr-body.md"                # corpo della pull request da completare a mano
CALC_CODE = ".calc_code.json"      # impronta del codice e delle fonti dell'ultimo calcolo accodato, per paese
# file di pipeline/ che non cambiano il risultato di un calcolo
NOT_CALC = ("jobs.py", "mcp_server.py", "opendata.py", "propose_power.py", "publish.py", "scheduler.py", "workbook.py")
LOCK = ".site_update.lock"         # accanto a STAGING, che prepare cancella e ricrea
# variabili con cui chi chiama potrebbe spostare git su un altro repository o indice
GIT_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR",
            "GIT_NAMESPACE", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_PREFIX")
CONTAINER_DATA = "/app/data"       # la cartella dei dati vista dai contenitori (compose.yaml)
WORKER = "dc-monitor-worker"
MCP = "dc-monitor-mcp"
BASE = "main"
TARGET = "pages/data"
BRANCH_PREFIX = "dati/"
ACTIVE_STATES = ("in coda", "in corso")
MAX_WAIT = 540
POLL = 10
NAME_MAX = 80
NOTE_MAX = 4000
LIST_MAX = 30                      # voci di un elenco nel testo e nella pull request; il JSON le porta tutte
COUNTRY_RE = re.compile(r"^[A-Z]{2}$")
JOB_RE = re.compile(r"^\s*(\d+)  (in coda|in corso|ok|parziale|errore|annullato)\s+(\S+)(?: ([A-Z]{2}))?(?: (\S+))?"
                    r"  \(tentativi (\d+), chiesto ([^)]*)\)(?:  (.*))?$")

EXIT = {"dovuto": 0, "pronto": 0, "aperta": 0, "calcolo": 0, "errore": 1, "niente-da-fare": 3, "in-corso": 4, "non-pronto": 5,
        "fermo": 6}


class Stop(Exception):
    """Chiude il comando con un esito e un messaggio leggibile."""

    def __init__(self, message: str, outcome: str = "errore"):
        super().__init__(message)
        self.outcome = outcome


# ---------- decisioni (funzioni pure) ----------

def parse_time(value: str) -> datetime:
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)  # noqa: UP017


def same_or_later_month(generated_at: str, now: datetime) -> bool:
    d = parse_time(generated_at)
    return (d.year, d.month) >= (now.year, now.month)


def data_prs(prs: list, country: str) -> list:
    """Le pull request aperte di soli dati per il paese."""
    return [p for p in prs if not p.get("isCrossRepository")       # un fork non deve poter bloccare gli aggiornamenti
            and str(p.get("headRefName", "")).startswith(f"{BRANCH_PREFIX}{country}-")]


def decide_due(generated_at: str | None, prs: list, country: str, now: datetime) -> tuple[bool, str]:
    opened = data_prs(prs, country)
    if opened:
        return False, f"c'è già una pull request di dati aperta: {opened[0].get('url')}"
    if generated_at is None:
        return True, f"su origin/{BASE} manca il manifesto di {country}"
    if same_or_later_month(generated_at, now):
        return False, f"i dati pubblicati ({generated_at}) sono già del mese corrente"
    return True, f"i dati pubblicati ({generated_at}) sono di un mese precedente"


def parse_jobs(text: str) -> list:
    """Legge l'uscita di «python -m pipeline.jobs list» (pipeline.jobs.line)."""
    jobs: list = []
    for raw in text.splitlines():
        m = JOB_RE.match(raw)
        if m:
            jobs.append({"id": int(m[1]), "state": m[2], "kind": m[3], "country": m[4], "period": m[5],
                         "attempts": int(m[6]), "requested_at": m[7], "message": m[8] or ""})
        elif raw.strip():
            if not jobs:                       # formato cambiato: meglio fermarsi che dire «nessun lavoro»
                raise Stop(f"elenco dei lavori non riconosciuto: {clean_text(raw, 200)}")
            jobs[-1]["message"] += " " + raw.strip()    # messaggio su più righe
    return jobs


def waits_for_retry(job: dict) -> bool:
    """In coda dopo un errore: il worker lo riprende dopo ore (config.WORKER), non ha senso aspettarlo.

    Un lavoro interrotto da un arresto torna in coda con un messaggio che inizia con «interrotto» e riparte subito.
    """
    return job["state"] == "in coda" and job["attempts"] >= 1 and not job["message"].startswith("interrotto")


def job_month(job: dict) -> str:
    return (job.get("period") or job.get("requested_at") or "")[:7]


def is_country_job(job: dict, country: str) -> bool:
    return job["kind"] == "paese" and job["country"] == country


def job_status(jobs: list, generated_at: str | None, country: str, now: datetime) -> dict:
    waiting = [j for j in jobs if waits_for_retry(j)]
    active = [j for j in jobs if j["state"] in ACTIVE_STATES and not waits_for_retry(j)]
    mine = [j for j in jobs if is_country_job(j, country)]
    last = max(mine, key=lambda j: j["id"]) if mine else None
    current = generated_at is not None and same_or_later_month(generated_at, now)
    month = now.strftime("%Y-%m")
    return {"ready": not active and current and not any(is_country_job(j, country) for j in waiting),
            "active": active, "waiting_retry": waiting, "last_job": last, "generated_at": generated_at,
            "current_month": current,
            # un lavoro annullato non è mai partito
            "job_this_month": any(j["state"] != "annullato" and job_month(j) == month for j in mine)}


def decide_refresh(status: dict, country: str, same_code: bool) -> tuple[str, str]:
    """All'avvio: «calcolo» da accodare, «attesa» se c'è già o lo accoda il worker, «niente» se i dati vanno bene."""
    if any(is_country_job(j, country) for j in [*status["active"], *status["waiting_retry"]]):
        return "attesa", "un calcolo è già in coda o in corso"
    if not status["current_month"] and not status["job_this_month"]:
        return "attesa", "il calcolo del mese lo accoda il worker"      # accodarlo anche qui lo farebbe due volte
    if (status["last_job"] or {}).get("state") == "errore":
        return "calcolo", "l'ultimo calcolo non è riuscito"
    if status["generated_at"] is None:
        return "calcolo", "mancano i dati"
    if not same_code:
        return "calcolo", "il codice della stima o le fonti sono cambiati"
    return "niente", "i dati sono aggiornati"


def clean_text(value, limit: int = NAME_MAX) -> str:
    """Testo di terzi su una riga: senza caratteri di controllo o di formato (anche bidirezionali), troncato."""
    text = "".join(" " if c.isspace() else c for c in str(value if value is not None else "")
                   if c.isspace() or not unicodedata.category(c).startswith("C"))
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def md_code(value, limit: int = NAME_MAX) -> str:
    """Dentro un blocco di codice in linea GitHub non interpreta markdown, HTML, menzioni o riferimenti."""
    text = clean_text(value, limit).replace("`", "'")
    return f"`{text or '-'}`"


def safe_note(text: str) -> str:
    """La nota tiene il suo markdown, ma senza caratteri di controllo e senza menzioni."""
    text = "".join(c for c in text.replace("\r\n", "\n") if c in "\n\t" or not unicodedata.category(c).startswith("C"))
    return re.sub(r"@(?=[\w-])", "@\u200b", text.strip()[:NOTE_MAX])


def fingerprint(files: dict) -> dict:
    return {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())}


def outside_target(names: list) -> list:
    return [n for n in names if not n.startswith(TARGET + "/")]


def free_branch(country: str, day: str, taken: set) -> str:
    base = f"{BRANCH_PREFIX}{country}-{day}"
    name, n = base, 1
    while name in taken:
        n += 1
        name = f"{base}-{n}"
    return name


def differences(old: dict, new: dict, country: str, notes: list) -> dict:
    """Differenze fra l'istantanea di origin/main e quella preparata ({nome del file: contenuto})."""
    def load(files, name):
        return json.loads(files[name]) if name in files else None

    def side(files):
        summary = load(files, f"summary_{country}.json") or {}
        sites = load(files, f"sites_{country}.geojson") or {"features": []}
        no2 = load(files, f"no2_{country}.json") or {}
        return {"summary": summary, "sites": {f["properties"]["id"]: f["properties"] for f in sites["features"]},
                "months": {m["month"] for m in no2.get("months", [])}, "report": f"report_{country}.json" in files}

    a, b = side(old), side(new)

    def pair(key):
        return {"prima": a["summary"].get(key), "dopo": b["summary"].get(key)}

    def status(p):
        return clean_text((p.get("verification") or {}).get("status")) or None

    def site(sites, i):
        return {"id": clean_text(i), "nome": clean_text(sites[i].get("name")) or "senza nome",
                "affidabilita": clean_text(sites[i].get("confidence")) or None}

    by_status = {k: (s["summary"].get("verification") or {}).get("by_status") for k, s in (("prima", a), ("dopo", b))}
    return {
        "data_dei_dati": pair("generated_at"),
        "siti": pair("sites"),
        "totale_mtco2_y": pair("total_mtco2_y"),
        "totale_it_mw": pair("total_it_mw"),
        "per_stato": by_status,
        "siti_aggiunti": [site(b["sites"], i) for i in sorted(set(b["sites"]) - set(a["sites"]))],
        "siti_tolti": [site(a["sites"], i) for i in sorted(set(a["sites"]) - set(b["sites"]))],
        "cambi_di_stato": [{**site(b["sites"], i), "prima": status(a["sites"][i]), "dopo": status(b["sites"][i])}
                           for i in sorted(set(a["sites"]) & set(b["sites"]))
                           if status(a["sites"][i]) != status(b["sites"][i])],
        # il valore di prima, perché quello di dopo è uno zero che non è una stima (issue #140)
        "usciti_dalla_stima": [{**site(b["sites"], i), "tco2_y": (a["sites"].get(i) or {}).get("tco2_y")}
                               for i in sorted(b["sites"])
                               if b["sites"][i].get("service") and not (a["sites"].get(i) or {}).get("service")],
        "rientrati_nella_stima": [{**site(b["sites"], i), "tco2_y": b["sites"][i].get("tco2_y")}
                                  for i in sorted(set(a["sites"]) & set(b["sites"]))
                                  if a["sites"][i].get("service") and not b["sites"][i].get("service")],
        "non_attribuita_mw": pair("unattributed_it_mw"),
        "note": [clean_text(n, 300) for n in notes],
        "report": {"prima": a["report"], "dopo": b["report"]},
        "mesi_no2_nuovi": [clean_text(m) for m in sorted(b["months"] - a["months"])],
        "mesi_no2_tolti": [clean_text(m) for m in sorted(a["months"] - b["months"])],
        "file_cambiati": sorted(n for n in {*old, *new} if old.get(n) != new.get(n)),
    }


def difference_lines(d: dict, quote=lambda s: f"«{s}»") -> list:
    """Righe dell'elenco puntato; `quote` protegge i testi di terzi (nomi, identificativi, note)."""
    def arrow(pair, show=lambda v: "assente" if v is None else str(v)):
        a, b = show(pair["prima"]), show(pair["dopo"])
        return f"{b} (invariato)" if a == b else f"da {a} a {b}"

    def total(r):
        return "assente" if not r else f"{r['central']} (forbice {r['low']}-{r['high']})"

    def counts(c):
        return "verifica assente" if not c else ", ".join(f"{quote(clean_text(k))} {int(v)}" for k, v in c.items())

    def present(x):
        return "presente" if x else "assente"

    out = ["I totali sono stime con forbice, non misure",
           f"Data dei dati: {arrow(d['data_dei_dati'])}",
           f"Numero di siti: {arrow(d['siti'])}",
           f"Emissioni stimate, MtCO2/anno: {arrow(d['totale_mtco2_y'], total)}",
           f"Potenza IT stimata, MW: {arrow(d['totale_it_mw'], total)}",
           f"Siti per stato: {arrow(d['per_stato'], counts)}"]

    def listed(title, rows, show):
        if not rows:
            out.append(f"{title}: nessuno")
            return
        items = [show(r) for r in rows[:LIST_MAX]]
        if len(rows) > LIST_MAX:
            items.append(f"e altri {len(rows) - LIST_MAX}")
        out.append(f"{title} ({len(rows)}): " + "; ".join(items))

    def name(r):
        level = quote(r["affidabilita"]) if r["affidabilita"] else "non indicata"
        return f"{quote(r['nome'])} ({quote(r['id'])}, affidabilità {level})"

    listed("Siti aggiunti", d["siti_aggiunti"], name)
    listed("Siti tolti", d["siti_tolti"], name)
    listed("Siti che cambiano stato", d["cambi_di_stato"],
           lambda r: f"{name(r)} da {quote(r['prima'] or 'assente')} a {quote(r['dopo'] or 'assente')}")
    if d["usciti_dalla_stima"]:
        listed("Siti usciti dalla stima perché non ancora in funzione alla sua data", d["usciti_dalla_stima"],
               lambda r: f"{name(r)}, prima {total(r['tco2_y'])} t CO2/anno" if r["tco2_y"] else name(r))
    if d["rientrati_nella_stima"]:
        listed("Siti rientrati nella stima", d["rientrati_nella_stima"], lambda r: f"{name(r)}, ora {total(r['tco2_y'])} t CO2/anno")
    if d["non_attribuita_mw"]["prima"] != d["non_attribuita_mw"]["dopo"]:
        out.append(f"Potenza non attribuita ad alcun sito, MW: {arrow(d['non_attribuita_mw'])}")
    out.append(f"Report: {present(d['report']['dopo'])} (prima {present(d['report']['prima'])})")
    out.append("Mesi NO2 nuovi: " + (", ".join(d["mesi_no2_nuovi"]) or "nessuno"))
    if d["mesi_no2_tolti"]:
        out.append("Mesi NO2 tolti: " + ", ".join(d["mesi_no2_tolti"]))
    out += [f"Nota di publish: {quote(n)}" for n in d["note"]]
    out.append(f"File cambiati: {len(d['file_cambiati'])}")
    return out


def safe_text(text: str) -> str:
    """Una riga di testo che GitHub mostra com'è: niente formattazione, HTML o menzioni."""
    text = re.sub(r"([\\`*_\[\]<>#&|~$])", r"\\\1", clean_text(text, REPORT_LINE_MAX))
    text = re.sub(r"^([-+]|\d+(?=[.)]))", lambda m: f"\u200b{m[1]}", text)                     # non diventa un elenco
    # uno spazio di larghezza nulla spezza menzioni, riferimenti a issue e indirizzi, che GitHub collega da solo
    return re.sub(r"(?i)(@|#|\bgh(?=-\d)|\bwww(?=\.)|:(?=//))", "\\1\u200b", text)


def report_lines(files: dict, country: str) -> list:
    """Il report dell'istantanea, nelle due lingue: chi unisce la pull request approva questo testo (issue #203)."""
    out = []
    for suffix, language in (("", "italiano"), (".en", "inglese")):
        rep = json.loads(files[f"report_{country}{suffix}.json"])
        out += ["", f"### Report in {language}", "", f"**{safe_text(rep['title'])}**"]
        for s in rep["sections"]:
            out += ["", f"#### {safe_text(s['title'])}", ""]
            for line in s["fixed"]:
                out += [f"- {safe_text(line[2:])}"] if line.startswith("- ") else ["", safe_text(line), ""]
            c = s.get("comment")
            if c:
                out += ["", safe_text(c["text"])]
                if c.get("by"):
                    out += ["", f"Paragrafo scritto da un modello ({md_code(c['by']['model'])}, nome dichiarato e non verificato)."]
    return out


def pr_text(country: str, d: dict, note: str | None, files: dict | None = None) -> tuple[str, str]:
    day = parse_time(d["data_dei_dati"]["dopo"]).date().isoformat()
    title = f"Dati {country} aggiornati al {day}"
    lines = [f"Istantanea pubblica di {country}: cambiano solo file in `{TARGET}/` (issue #92).", "",
             *(f"- {line}" for line in difference_lines(d, lambda s: md_code(s, 300))), "",
             "Le emissioni sono stimate, non misurate. Il merge spetta a una persona."]
    shown = d["report"]["dopo"]
    lines += ["", "**Chi unisce questa pull request approva i dati e il report**, il cui testo completo è qui sotto." if shown
              else "Il report non è incluso: dopo il merge non sarà sul sito."]
    if shown:
        lines += ["", "## Report", *report_lines(files, country)]
    if note and safe_note(note):      # per ultima: un blocco lasciato aperto nella nota non nasconde il report
        lines += ["", "## Nota", "", safe_note(note)]
    return title, "\n".join(lines) + "\n"


# ---------- comandi esterni ----------

def run(cmd: list, cwd: Path = REPO, timeout: int = 180, text: bool = True) -> subprocess.CompletedProcess:
    kw = {"encoding": "utf-8", "errors": "replace"} if text else {}
    env = {k: v for k, v in os.environ.items() if k not in GIT_VARS}
    try:
        return subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, timeout=timeout, **kw)  # noqa: S603
    except FileNotFoundError:
        raise Stop(f"comando non trovato: {cmd[0]}") from None
    except subprocess.TimeoutExpired:
        raise Stop(f"{' '.join(cmd[:3])}: nessuna risposta entro {timeout} secondi") from None


def checked(cmd: list, **kw):
    r = run(cmd, **kw)
    if r.returncode:
        err = r.stderr if isinstance(r.stderr, str) else r.stderr.decode("utf-8", "replace")
        raise Stop(f"{' '.join(cmd[:3])} non riuscito: {err.strip()[-600:]}")
    return r.stdout


def fetch_main() -> str:
    """Aggiorna origin/main e ne restituisce lo SHA."""
    checked(["git", "fetch", "--quiet", "origin", BASE])
    return checked(["git", "rev-parse", "--verify", f"refs/remotes/origin/{BASE}^{{commit}}"]).strip()


def published_date(sha: str, country: str) -> str | None:
    path = f"{TARGET}/manifest_{country}.json"
    if not checked(["git", "ls-tree", "--name-only", sha, "--", path]).strip():
        return None
    return json.loads(checked(["git", "show", f"{sha}:{path}"]))["generated_at"]


def published_files(sha: str) -> dict:
    """Contenuto di pages/data a quel commit (git archive), in memoria."""
    if not checked(["git", "ls-tree", "--name-only", sha, "--", TARGET]).strip():
        return {}
    raw = checked(["git", "archive", "--format=tar", f"{sha}:{TARGET}"], text=False)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
        for m in tar.getmembers():
            if m.isdir():
                continue
            parts = m.name.split("/")
            if not m.isfile() or m.name.startswith("/") or ".." in parts:
                raise Stop(f"{TARGET} su origin/{BASE} contiene una voce non ammessa: {clean_text(m.name)}")
            files[m.name] = tar.extractfile(m).read()
    return files


def open_prs() -> list:
    out = checked(["gh", "pr", "list", "--state", "open", "--limit", "200", "--json", "number,headRefName,url,isCrossRepository"])
    return json.loads(out)


def list_jobs() -> list:
    return parse_jobs(checked(["docker", "exec", WORKER, "python", "-m", "pipeline.jobs", "list", "--limit", "100"]))


# ---------- cartelle ----------

def data_dir() -> Path:
    """Come nei contenitori (compose.yaml): conta DATA_ROOT, non DC_MONITOR_DATA. Non crea nulla."""
    path = paths.data_dir({"DATA_ROOT": os.environ.get("DATA_ROOT", "")})
    if not path.is_dir():
        raise Stop(f"cartella dei dati non trovata: {path}")
    return path


@contextlib.contextmanager
def only_one(folder: Path):
    """Un solo prepare o open-pr alla volta. Senza fcntl (Windows) non c'è blocco."""
    try:
        import fcntl
    except ImportError:
        yield
        return
    with (folder / LOCK).open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop(f"un altro prepare o open-pr è in corso su {folder}: attendere che finisca") from None
        yield


def read_tree(folder: Path) -> dict:
    if folder.is_symlink() or not folder.is_dir():
        raise Stop("la preparazione non c'è: ripetere prepare", "fermo")
    files = {}
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():
            raise Stop(f"collegamento simbolico nella preparazione: {clean_text(p.name)}", "fermo")
        if p.is_file():
            files[p.relative_to(folder).as_posix()] = p.read_bytes()
    return files


def write_tree(folder: Path, files: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(body)


def summary_date(folder: Path, country: str) -> str | None:
    path = folder / f"summary_{country}.json"
    return json.loads(path.read_text(encoding="utf-8"))["generated_at"] if path.is_file() else None


def calc_fingerprint(repo: Path = REPO) -> str:
    """Impronta di ciò che decide i numeri: codice della pipeline e fonti."""
    files = [p for folder in ("pipeline", "data_reference") for p in sorted((repo / folder).rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts and p.name not in (*NOT_CALC, ".DS_Store")]
    h = hashlib.sha256()
    for p in files:
        h.update(f"{p.relative_to(repo).as_posix()} {hashlib.sha256(p.read_bytes()).hexdigest()}\n".encode())
    return h.hexdigest()


def read_calc_code(folder: Path) -> dict:
    try:
        known = json.loads((folder / CALC_CODE).read_text(encoding="utf-8"))
    except (OSError, ValueError):           # manca o è illeggibile: non si sa con quale codice sono fatti i dati
        return {}
    return known if isinstance(known, dict) else {}


def write_state(staging: Path, state: dict) -> None:
    paths.replace_text(staging / STATE, json.dumps(state, ensure_ascii=False, indent=2))


def same_folder_in_container(staging: Path) -> None:
    """Il contenitore deve vedere proprio questa cartella: altrimenti publish confronterebbe con il vuoto."""
    seen = checked(["docker", "exec", MCP, "cat", f"{CONTAINER_DATA}/{STAGING}/{STATE}"])
    if seen.strip() != (staging / STATE).read_text(encoding="utf-8").strip():
        raise Stop(f"il contenitore {MCP} non vede {staging}: DATA_ROOT è diversa da quella con cui è stato avviato")


def publish_in_container(*args: str) -> subprocess.CompletedProcess:
    return run(["docker", "exec", MCP, "python", "-m", "pipeline.publish", *args], timeout=600)


def container_message(r: subprocess.CompletedProcess) -> str:
    text = (r.stdout + "\n" + r.stderr).strip()
    return "\n".join(clean_text(line, 300) for line in text.splitlines()[-30:])


# ---------- comandi ----------

def now_utc() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017 (Python 3.9)


def cmd_due(a, say) -> tuple[str, dict]:
    generated_at = published_date(fetch_main(), a.country)
    prs = open_prs()                   # sempre: un errore di gh non deve sembrare «niente da fare»
    due, reason = decide_due(generated_at, prs, a.country, now_utc())
    say(reason)
    return ("dovuto" if due else "niente-da-fare",
            {"motivo": reason, "generated_at": generated_at, "pr": data_prs(prs, a.country)})


def cmd_status(a, say) -> tuple[str, dict]:
    folder = data_dir()
    wait = max(0, min(a.wait, MAX_WAIT))
    start = time.monotonic()
    while True:
        status = job_status(list_jobs(), summary_date(folder, a.country), a.country, now_utc())
        left = wait - (time.monotonic() - start)
        if not status["active"] or left <= 0:
            break
        time.sleep(min(POLL, left))
    for j in [*status["active"], *status["waiting_retry"]]:
        j["message"] = clean_text(j["message"], 300)
    last = status["last_job"]
    if last:
        last["message"] = clean_text(last["message"], 300)
    say("lavori attivi: " + (", ".join(f"{j['id']} {j['kind']} ({j['state']})" for j in status["active"]) or "nessuno"))
    others = []
    for j in status["waiting_retry"]:
        if is_country_job(j, a.country):
            say(f"il lavoro {j['id']} è fallito e aspetta un nuovo tentativo: {j['message']}")
        else:
            others.append(" ".join(x for x in (str(j["id"]), j["kind"], j["country"]) if x))
    if others:
        say("in attesa di un nuovo tentativo: " + ", ".join(others))
    say(f"ultimo lavoro paese {a.country}: " + (
        f"{last['id']}, {last['state']} (periodo {clean_text(last['period']) or 'non indicato'}, "
        f"chiesto {clean_text(last['requested_at'])})" if last else "nessuno"))
    if last and last["message"]:
        say(f"messaggio del lavoro: {last['message']}")
    say(f"lavoro paese di questo mese: {'sì' if status['job_this_month'] else 'no'}")
    say(f"data dei dati: {status['generated_at'] or 'nessun dato'}"
        + ("" if status["current_month"] else " (non del mese corrente)"))
    outcome = "in-corso" if status["active"] else "pronto" if status["ready"] else "non-pronto"
    return outcome, status


def cmd_refresh(a, say) -> tuple[str, dict]:
    folder = data_dir()
    status = job_status(list_jobs(), summary_date(folder, a.country), a.country, now_utc())
    code, known = calc_fingerprint(), read_calc_code(folder)
    action, reason = decide_refresh(status, a.country, known.get(a.country) == code)
    if action == "calcolo":
        checked(["docker", "exec", WORKER, "python", "-m", "pipeline.jobs", "add", "--kind", "paese",
                 "--country", a.country])
    if action != "niente":
        (folder / CALC_CODE).write_text(json.dumps({**known, a.country: code}), encoding="utf-8")
    say(f"dati {a.country}: {reason}")
    if action == "niente":
        return "pronto", {"motivo": reason}
    say("il calcolo prosegue da solo e può richiedere venti minuti o più: intanto la mappa mostra i dati che ci sono, "
        "poi ricarica la pagina. Si riscrive anche la bozza del report")
    return "calcolo", {"motivo": reason}


def cmd_prepare(a, say) -> tuple[str, dict]:
    folder = data_dir()
    with only_one(folder):
        return prepare(a, say, folder)


def prepare(a, say, folder: Path) -> tuple[str, dict]:
    staging = folder / STAGING
    if staging.is_symlink() or staging.is_file():
        staging.unlink()
    elif staging.exists():
        shutil.rmtree(staging)
    sha = fetch_main()
    old = published_files(sha)
    snapshot = staging / SNAPSHOT
    write_tree(snapshot, old)
    (snapshot / "no2").mkdir(exist_ok=True)
    state = {"sha": sha, "country": a.country, "ready": False, "nonce": secrets.token_hex(16)}
    write_state(staging, state)
    try:
        same_folder_in_container(staging)
        r = publish_in_container("--country", a.country, "--from", CONTAINER_DATA,
                                 "--to", f"{CONTAINER_DATA}/{STAGING}/{SNAPSHOT}",
                                 *(["--accept-changes"] if a.accept_changes else []),
                                 *(["--no-report"] if a.no_report else []))
        if r.returncode:
            raise Stop("publish si è fermato, non c'è nulla di pronto:\n" + container_message(r), "fermo")
        new = read_tree(snapshot)
    except BaseException:
        shutil.rmtree(snapshot, ignore_errors=True)      # nulla a metà che sembri pronto
        raise
    notes = [n for n in r.stdout.splitlines() if n.strip() and not re.match(r"^\d+ file in ", n)]
    diff = differences(old, new, a.country, notes)
    if not diff["file_cambiati"]:
        shutil.rmtree(snapshot)
        say(f"nessuna differenza rispetto a origin/{BASE}")
        return "niente-da-fare", {"differenze": diff, "sha": sha}
    write_state(staging, {**state, "ready": True, "files": fingerprint(new), "notes": notes})
    say(f"differenze rispetto a origin/{BASE} ({sha[:12]}); le emissioni sono stimate, non misurate:")
    for line in difference_lines(diff):
        say(f"- {line}")
    say(f"preparazione in {snapshot}")
    return "pronto", {"differenze": diff, "sha": sha, "cartella": str(snapshot)}


def prepared(staging: Path, country: str) -> tuple[dict, dict]:
    """Stato e file di una preparazione riuscita e non modificata."""
    try:
        state = json.loads((staging / STATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Stop("nessuna preparazione: eseguire prima prepare", "fermo") from None
    if not state.get("ready") or state.get("country") != country:
        raise Stop(f"nessuna preparazione riuscita per {country}: eseguire prima prepare", "fermo")
    files = read_tree(staging / SNAPSHOT)
    if fingerprint(files) != state["files"]:
        raise Stop("la preparazione è stata modificata dopo prepare: ripetere prepare", "fermo")
    return state, files


def commit_in_worktree(work: Path, sha: str, files: dict, title: str) -> None:
    """Sostituisce pages/data, fa il commit e controlla che non sia cambiato altro."""
    target = work / TARGET
    if target.exists():
        shutil.rmtree(target)
    write_tree(target, files)
    checked(["git", "add", "-A"], cwd=work)
    checked(["git", "add", "-A", "-f", "--", TARGET], cwd=work)      # anche se un ignore globale li escluderebbe
    checked(["git", "commit", "--quiet", "-m", title, "-m", "Issue #92"], cwd=work)
    head = checked(["git", "rev-parse", "HEAD"], cwd=work).strip()
    changed = checked(["git", "diff", "--name-only", "--no-renames", "-z", sha, head], cwd=work).split("\0")
    extra = outside_target([n for n in changed if n])
    if extra:
        raise Stop(f"il commit tocca file fuori da {TARGET}: {', '.join(clean_text(n) for n in extra[:10])}", "fermo")
    # un gancio di git può aver cambiato i dati: si confrontano nomi e contenuto, non ci si fida dei preparati
    if published_files(head) != files:
        raise Stop("il commit non contiene esattamente i file preparati (un gancio di git li ha cambiati?)", "fermo")
    return head


def reusable_branch(branches: dict, head: str, parent: str) -> str | None:
    """Un ramo di dati già inviato e rimasto senza pull request, con lo stesso albero e lo stesso genitore."""
    tree = checked(["git", "rev-parse", f"{head}^{{tree}}"]).strip()
    for name, tip in sorted(branches.items()):
        if run(["git", "cat-file", "-e", f"{tip}^{{commit}}"]).returncode:
            checked(["git", "fetch", "--quiet", "--no-tags", "--refmap=", "origin", f"refs/heads/{name}"])
        parents = checked(["git", "rev-list", "--parents", "-n", "1", tip]).split()[1:]
        if parents == [parent] and checked(["git", "rev-parse", f"{tip}^{{tree}}"]).strip() == tree:
            return name
    return None


def create_pr(branch: str, title: str, body: str, staging: Path) -> str:
    """Apre la pull request; se gh fallisce controlla che non sia nata comunque."""
    body_file = staging / BODY
    body_file.write_text(body, encoding="utf-8")
    command = ["gh", "pr", "create", "--base", BASE, "--head", branch, "--title", title, "--body-file", str(body_file)]
    try:
        g = run(command)
        if not g.returncode and g.stdout.strip():
            return g.stdout.strip().splitlines()[-1]
        error = g.stderr.strip()[-600:]
    except Stop as e:
        error = str(e)
    try:
        for pr in data_prs(open_prs(), branch[len(BRANCH_PREFIX):].split("-")[0]):
            if pr.get("headRefName") == branch:
                return pr.get("url")
    except (Stop, ValueError):
        pass
    raise Stop(f"il ramo {branch} è stato inviato ma la pull request non è stata aperta: {error}\n"
               f"Per completarla, ripetere open-pr oppure eseguire:\n{shlex.join(command)}")


def cmd_open_pr(a, say) -> tuple[str, dict]:
    folder = data_dir()
    with only_one(folder):
        return open_pr(a, say, folder)


def open_pr(a, say, folder: Path) -> tuple[str, dict]:
    note = None
    if a.note_file:
        note = Path(a.note_file).read_text(encoding="utf-8", errors="replace")
    staging = folder / STAGING
    state, files = prepared(staging, a.country)
    sha = fetch_main()
    if sha != state["sha"]:
        raise Stop(f"origin/{BASE} è cambiato dopo prepare: ripetere prepare", "fermo")
    opened = data_prs(open_prs(), a.country)
    if opened:
        raise Stop(f"c'è già una pull request di dati aperta: {opened[0].get('url')}", "fermo")
    same_folder_in_container(staging)
    r = publish_in_container("--country", a.country, "--check", f"{CONTAINER_DATA}/{STAGING}/{SNAPSHOT}")
    if r.returncode:
        raise Stop("il controllo dell'istantanea non passa:\n" + container_message(r), "fermo")
    diff = differences(published_files(sha), files, a.country, state.get("notes", []))
    title, body = pr_text(a.country, diff, note, files)
    heads = checked(["git", "ls-remote", "--heads", "origin", f"refs/heads/{BRANCH_PREFIX}{a.country}-*"])
    remote = {ref[len("refs/heads/"):]: tip for tip, ref in (line.split("\t") for line in heads.splitlines() if "\t" in line)}

    temp = Path(tempfile.mkdtemp(prefix="dc-monitor-dati-"))
    work = temp / "w"
    try:
        checked(["git", "worktree", "add", "--quiet", "--detach", str(work), sha])     # nessun ramo locale
        head = commit_in_worktree(work, sha, files, title)
        reused = reusable_branch(remote, head, sha)
        branch = reused or free_branch(a.country, now_utc().date().isoformat(), set(remote))
        result = {"titolo": title, "corpo": body, "ramo": branch, "url": None}
        if a.dry_run:
            say("prova: nessun push e nessuna pull request")
            say(f"ramo: {branch}")
            say(f"titolo: {title}")
            say("corpo:\n" + body)
            return "pronto", result
        if reused:
            say(f"il ramo {branch} è già in remoto con questi dati, senza pull request: si riusa")
        else:
            checked(["git", "push", "origin", f"{head}:refs/heads/{branch}"], cwd=work, timeout=600)
        result["url"] = create_pr(branch, title, body, staging)
        say(f"pull request aperta: {result['url']}")
        return "aperta", result
    finally:
        run(["git", "worktree", "remove", "--force", "--force", str(work)])    # anche se l'aggiunta è rimasta a metà
        shutil.rmtree(temp, ignore_errors=True)


# ---------- riga di comando ----------

class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: {message}\nesito: errore", file=sys.stderr)
        raise SystemExit(EXIT["errore"])


def parser() -> argparse.ArgumentParser:
    common = Parser(add_help=False)
    common.add_argument("--country", required=True)
    common.add_argument("--json", action="store_true", help="un oggetto JSON su stdout, messaggi su stderr")
    ap = Parser(description="Aggiorna i dati del sito statico con una pull request di soli dati.")
    sub = ap.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("due", parents=[common], help="c'è un aggiornamento da fare?")
    status = sub.add_parser("status", parents=[common], help="lavori del worker e data dei dati")
    status.add_argument("--wait", type=int, default=0, help=f"secondi di attesa, al massimo {MAX_WAIT}")
    sub.add_parser("refresh", parents=[common], help="accoda il calcolo solo se serve")
    prepare = sub.add_parser("prepare", parents=[common], help="prepara l'istantanea e mostra le differenze")
    prepare.add_argument("--accept-changes", action="store_true", help="differenze oltre soglia già lette")
    prepare.add_argument("--no-report", action="store_true", help="prepara i dati senza il report")
    pr = sub.add_parser("open-pr", parents=[common], help="apre la pull request dei dati preparati")
    pr.add_argument("--note-file")
    pr.add_argument("--dry-run", action="store_true", help="tutto tranne push e pull request")
    return ap


COMMANDS = {"due": cmd_due, "status": cmd_status, "refresh": cmd_refresh, "prepare": cmd_prepare, "open-pr": cmd_open_pr}


class Interrupted(BaseException):
    """SIGTERM o SIGHUP. Non è un Exception: nessun «except» intermedio la trattiene, e i «finally» puliscono."""


def stop_on_signals() -> None:
    caught = [s for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None))
              if s is not None and signal.getsignal(s) != signal.SIG_IGN]     # con nohup SIGHUP resta ignorato

    def handler(number, _frame):
        for s in caught:
            signal.signal(s, signal.SIG_IGN)        # un secondo segnale non deve fermare la pulizia
        raise Interrupted(f"interrotto dal segnale {signal.Signals(number).name}")

    for s in caught:
        signal.signal(s, handler)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    a = parser().parse_args(argv)
    out = sys.stderr if a.json else sys.stdout

    def say(message):
        print(message, file=out, flush=True)

    a.country = a.country.upper()
    result: dict = {}
    stop_on_signals()
    try:
        if not COUNTRY_RE.match(a.country):
            raise Stop("--country richiede un codice ISO a due lettere, es. IT")
        outcome, result = COMMANDS[a.command](a, say)
    except Interrupted as e:
        outcome, result = "errore", {"messaggio": str(e)}
        say(str(e))
    except Stop as e:
        outcome, result = e.outcome, {"messaggio": str(e)}
        say(str(e))
    except SystemExit as e:                                  # pipeline.paths: disco non collegato
        outcome, result = "errore", {"messaggio": str(e)}
        say(str(e))
    except Exception as e:  # noqa: BLE001  (ogni guasto deve chiudersi con «esito: errore»)
        outcome, result = "errore", {"messaggio": f"{type(e).__name__}: {e}"}
        say(result["messaggio"])
    if a.json:
        print(json.dumps({"comando": a.command, "paese": a.country, "esito": outcome, **result}, ensure_ascii=False))
        sys.stdout.flush()
    say(f"esito: {outcome}")
    return EXIT[outcome]


if __name__ == "__main__":
    sys.exit(main())
