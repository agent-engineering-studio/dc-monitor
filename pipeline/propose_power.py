"""Proposte di potenza dichiarata lette da un documento con l'aiuto di un modello (issues #20 e #91).

Il modello è quello del client MCP (pipeline/mcp_server.py): legge UN documento indicato da una persona, la ricerca
delle fonti resta manuale. Ogni proposta va in <dati>/proposals/proposed_power.csv con la sua provenienza. Il
passaggio a data_reference/declared_power.csv lo fa una persona, in una pull request, dopo aver aperto la fonte: la
pipeline di stima legge solo declared_power.csv.

Una riga si scarta se la citazione non compare alla lettera nel documento o se il numero non compare nella
citazione. Se il documento non dice che è potenza IT (MW elettrici, MVA, potenza totale del campus o non indicata),
se accanto al numero non c'è l'unità dichiarata o se la frase non parla di IT, la riga è «ambigua»: si scrive senza
valore in MW e non si converte.

Qui stanno le funzioni pure, la scrittura delle proposte e la lettura della fonte. L'indirizzo della fonte lo
decide il client: si leggono solo pagine https pubbliche, collegandosi all'indirizzo IP appena controllato.
"""
from __future__ import annotations

import codecs
import csv
import html
import http.client
import io
import ipaddress
import os
import re
import socket
import ssl
import stat
import threading
import time
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote as url_quote
from urllib.parse import urljoin, urlsplit

from . import ai, paths
from .config import ASSISTED
from .declared import BASE_COLUMNS, DATE_RE
from .export import safe_cell

PROPOSALS_DIR = "proposals"
POWER_FILE = "proposed_power.csv"
# senza la semantica del valore (minimo o massimo, perimetro verificato): quella la scrive solo una persona
PROPOSED_COLUMNS = (*BASE_COLUMNS, "status", "reason", "model", "prompt_version", "proposed_at")
POWER_HEADER = ("# Proposte di potenza lette da un modello (issue #20). NON usate dalla stima: una persona apre la\n"
                "# fonte e copia le righe corrette in data_reference/declared_power.csv, in una pull request.\n"
                "# Il nome del modello lo dichiara il client e non è verificato.\n")
SOURCES_DIR = "sources"
SOURCE_NAME = re.compile(r"[A-Za-z0-9._-]+\.txt")
NAT64 = ipaddress.ip_network("64:ff9b::/96")
RELAY_6TO4 = ipaddress.ip_network("192.88.99.0/24")          # anycast dei relay 6to4, dismesso
# codifiche accettate, con il nome canonico di Python: le altre (punycode, idna, ...) non sono di un documento
CHARSETS = ("utf-8", "ascii", "iso8859-1", "iso8859-15", "cp1250", "cp1252", "utf-16")
# l'unità dichiarata, come deve comparire subito dopo il numero
UNITS = {"MW": r"(?:MW|megawatts?)(?![A-Za-z])", "kW": r"(?:kW|(?:k|ch)ilowatts?)(?![A-Za-z])",
         "MVA": r"(?:MVA|megavolt[ -]?amp\w*)(?![A-Za-z])", "MWe": r"(?:MWe|megawatts? electric\w*)(?![A-Za-z])"}
PROMPT_VERSION = "potenza-v1"
TASK = "potenza dichiarata di un data center"
INSTRUCTIONS = (
    "Elenca in `figures` ogni potenza che il documento attribuisce al data center indicato, al massimo 10. "
    "Per ciascuna: il numero come scritto (`value`) e la sua unità (`unit`); se è potenza IT (carico IT, potenza "
    "IT, IT load), potenza elettrica o di connessione alla rete, potenza totale del campus, oppure non indicata; "
    "se è installata, a regime, autorizzata o un obiettivo di progetto; il perimetro (un edificio, una fase o "
    "l'intero campus); la data a cui il dato si riferisce, se il documento la dice (AAAA-MM-GG oppure AAAA); "
    "il PUE solo se dichiarato, con la sua frase. `quote` è la frase del documento, copiata alla lettera, che "
    "contiene il numero. Se il documento non dice di che potenza si tratta usa \"non_indicata\": non dedurlo. "
    "Se il documento non contiene potenze, `figures` è una lista vuota."
)
ENUM = lambda *v: {"type": "string", "enum": list(v)}  # noqa: E731
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["figures"],
    "properties": {"figures": {"type": "array", "maxItems": 10, "items": {
        "type": "object", "additionalProperties": False,
        "required": ["value", "unit", "power_kind", "value_type", "perimeter", "reference_date", "pue", "pue_quote", "quote"],
        "properties": {
            "value": {"type": "number", "minimum": 0},
            "unit": ENUM("MW", "kW", "MVA", "MWe", "altro"),
            "power_kind": ENUM("it", "elettrica", "totale_campus", "non_indicata"),
            "value_type": ENUM("installata", "a_regime", "autorizzata", "obiettivo", "non_indicato"),
            "perimeter": ENUM("edificio", "fase", "campus", "non_indicato"),
            "reference_date": {"type": ["string", "null"], "maxLength": 10},
            "pue": {"type": ["number", "null"]},
            "pue_quote": {"type": ["string", "null"], "maxLength": 600},
            "quote": {"type": "string", "maxLength": 600},
        },
    }}},
}
OSM_REF = re.compile(r"^(?:(node|way|relation)/(\d+)|([nwr])(\d+))$")


# ---------- funzioni pure ----------

def site_id(ref: str) -> str:
    """way/123 o w123 → w123."""
    m = OSM_REF.match(ref.strip())
    if not m:
        raise ValueError(f"sito non valido: {ref!r} (atteso way/123 oppure w123)")
    return (m.group(1)[0] + m.group(2)) if m.group(1) else (m.group(3) + m.group(4))


def html_to_text(page: str) -> str:
    """Testo leggibile da una pagina HTML: niente commenti, script, stili e tag; entità sciolte; spazi compattati.

    Limite: il testo di elementi nascosti (attributo hidden, CSS) resta, perché servirebbe interpretare la pagina.
    """
    # un commento o un blocco non chiuso arriva in fondo alla pagina e un tag non contiene «<»: il tempo resta lineare
    page = re.sub(r"(?is)<!--(?:>|->|.*?(?:-->|\Z))|<(script|style|noscript|template)\b.*?(?:</\1>|\Z)", " ", page)
    page = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h\d|tr)>", "\n", page)
    text = html.unescape(re.sub(r"<[^<>]+>", " ", page))
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines() if ln.strip())


def numbers_in(text: str) -> set[float]:
    """Numeri di una frase, in tutte le letture possibili (ai.readings)."""
    return {n for tok in ai.NUM_TOKEN.findall(text) for n in ai.readings(tok)}


def unit_beside(quote: str, value: float, unit: str) -> bool:
    """Subito dopo il numero la frase riporta quell'unità, anche attaccata: «48MW+», «48 megawatt»."""
    text = unicodedata.normalize("NFKC", quote)
    after = re.compile(r"\s*\+?[\s-]*" + UNITS[unit], re.I)
    return any(any(abs(n - value) < 1e-9 for n in ai.readings(m[0])) and after.match(text, m.end())
               for m in ai.NUM_TOKEN.finditer(text))


def says_it(quote: str) -> bool:
    """La frase parla di potenza IT (espressioni in ASSISTED)."""
    text = " ".join(unicodedata.normalize("NFKC", quote).split())
    return any(re.search(p, text) for p in ASSISTED["it_phrases"])


def check_figure(fig: dict) -> tuple[str, str, float | None]:
    """(stato, motivo, MW IT). Stati: proposta, ambigua, scartata. La citazione nel documento la controlla review."""
    if not any(abs(n - fig["value"]) < 1e-9 for n in numbers_in(fig["quote"])):
        return "scartata", "numero_assente_dalla_citazione", None
    if fig["pue"] is not None and not (fig["pue_quote"] and any(abs(n - fig["pue"]) < 1e-9 for n in numbers_in(fig["pue_quote"]))):
        return "scartata", "pue_assente_dalla_citazione", None
    if fig["power_kind"] != "it":
        return "ambigua", f"potenza_{fig['power_kind']}", None
    if fig["unit"] not in UNITS:
        return "ambigua", f"unita_{fig['unit']}", None
    if not unit_beside(fig["quote"], fig["value"], fig["unit"]):
        return "ambigua", "unita_assente_dalla_citazione", None
    if not says_it(fig["quote"]):
        return "ambigua", "potenza_it_non_citata", None
    if fig["unit"] == "MW":
        return "proposta", "", fig["value"]
    if fig["unit"] == "kW":
        return "proposta", "", fig["value"] / 1000
    return "ambigua", f"unita_{fig['unit']}", None


def to_rows(osm_id: str, data: dict, prov: dict, source_title: str, now: datetime,
            absent: frozenset[int] = frozenset()) -> list[dict]:
    """Proposte in righe del CSV, con la provenienza. Le scartate tornano con il motivo ma non si scrivono.

    `absent` sono le posizioni delle righe la cui citazione non è nel documento.
    """
    origin = f"; {prov['source_note']}" if prov.get("source_note") else ""
    rows = []
    for i, fig in enumerate(data["figures"]):
        status, reason, mw = (("scartata", "citazione_assente_dal_documento", None) if i in absent
                              else check_figure(fig))
        ref = fig["reference_date"] if fig["reference_date"] and DATE_RE.match(fig["reference_date"]) else ""
        rows.append({
            "osm_id": osm_id, "it_mw": "" if mw is None else round(mw, 3),
            "power_kind": fig["power_kind"], "value_type": fig["value_type"], "perimeter": fig["perimeter"],
            "pue": "" if fig["pue"] is None or status == "scartata" else fig["pue"],
            "reference_date": ref, "published_date": "", "source_url": prov["source_url"], "source_title": source_title,
            "quote": fig["quote"], "read_at": prov["source_read_at"],
            "note": f"letto nel documento: {fig['value']} {fig['unit']}, data «{fig['reference_date'] or ''}»{origin}",
            "status": status, "reason": reason, "model": f"{prov['model']} (dichiarato, non verificato)",
            "prompt_version": prov["prompt_version"],
            "proposed_at": now.isoformat(timespec="seconds"),
        })
    return rows


def review(osm_id: str, figures: list, document: str, source_url: str, source_title: str, read_at: str,
           model: str, now: datetime | None = None, source_file: str = "") -> dict:
    """Schema, citazioni alla lettera nel documento e controllo di ogni numero. Lo schema non rispettato respinge
    tutta la chiamata; una citazione inventata fa scartare la sua riga. `source_file` è il nome del file in sources/
    da cui viene il testo: l'indirizzo in quel caso l'ha solo dichiarato il client."""
    now = now or datetime.now(UTC)
    data = {"figures": figures}
    errs = ai.validate(data, SCHEMA)
    if errs:
        return {"status": "discarded", "errors": errs, "rows": []}
    absent = frozenset(i for i, fig in enumerate(figures) if ai.check_quotes(fig, document))
    quoted = [q for i, fig in enumerate(figures) if i not in absent for q in ai.quotes(fig)]
    prov = ai.provenance(TASK, PROMPT_VERSION, source_url, read_at, model, quoted, now)
    if source_file:
        prov["source_note"] = f"testo da {SOURCES_DIR}/{source_file}, indirizzo dichiarato"
    return {"status": "ok", "provenance": prov, "rows": to_rows(osm_id, data, prov, source_title, now, absent)}


# ---------- file delle proposte ----------

def cell(value) -> str:
    """Una cella su una riga sola e mai eseguibile come formula da un foglio di calcolo."""
    return safe_cell(" ".join(("" if value is None else str(value)).split()))


def power_key(row: dict) -> tuple:
    """Stesso sito, fonte, valore e citazione. Il valore comprende quello letto nel documento, scritto in `note`."""
    return row["osm_id"], row["source_url"], row["it_mw"], row["note"].split(", data")[0], row["quote"]


class ProposalsError(ValueError):
    """Il file delle proposte che c'è già non è quello atteso: non si tocca."""


def read_rows(old: str, columns: tuple, name: str) -> list[dict] | None:
    """Righe di un file di proposte; None se non ha ancora l'intestazione (vuoto o di soli commenti)."""
    def refuse(what: str) -> ProposalsError:
        return ProposalsError(f"{PROPOSALS_DIR}/{name} {what}: spostalo altrove e ripeti, ne verrà scritto uno nuovo. "
                              "Niente è stato scritto")

    if old.startswith("\ufeff"):
        raise refuse("inizia con un BOM (salvato da un foglio di calcolo?)")
    # commenti e righe vuote si tolgono solo fuori da un campo fra virgolette
    data, quoted = [], False
    for line in io.StringIO(old):
        if not quoted and (line.startswith("#") or not line.strip()):
            continue
        data.append(line)
        quoted ^= line.count('"') % 2 == 1
    if not data:
        return None
    header = data[0].rstrip("\r\n")
    if header != ",".join(columns):
        raise refuse("usa «;» invece della virgola" if ";" in header else "non ha l'intestazione attesa")
    try:
        return list(csv.DictReader(data, restval=""))
    except csv.Error:
        raise refuse("non si legge come CSV") from None


def append_rows(path: Path, rows: list[dict], columns: tuple, header: str, key) -> int:
    """Aggiunge le righe non ancora presenti e restituisce quante. Una scrittura alla volta, sostituendo il file."""
    if not rows:
        return 0
    path.parent.mkdir(exist_ok=True)         # la cartella dei dati deve esistere già: non si crea un disco scollegato
    with paths.exclusive(path.parent):
        try:
            old = path.read_text(encoding="utf-8") if path.is_file() else ""
        except UnicodeDecodeError:
            raise ProposalsError(f"{PROPOSALS_DIR}/{path.name} non è testo UTF-8: spostalo altrove e ripeti. "
                                 "Niente è stato scritto") from None
        present = read_rows(old, columns, path.name)
        seen = {key(r) for r in present or []}
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
        if present is None:
            if not old.strip():
                old = ""
                out.write(header)
            w.writeheader()
        added = 0
        for row in rows:
            clean = {k: cell(row.get(k)) for k in columns}
            if key(clean) not in seen:
                seen.add(key(clean))
                w.writerow(clean)
                added += 1
        if added:
            if old and not old.endswith("\n"):
                old += "\n"
            paths.replace_text(path, old + out.getvalue())
    return added


def append_power(data_dir: Path, rows: list[dict]) -> int:
    """Le scartate non si scrivono."""
    keep = [r for r in rows if r["status"] != "scartata"]
    return append_rows(data_dir / PROPOSALS_DIR / POWER_FILE, keep, PROPOSED_COLUMNS, POWER_HEADER, power_key)


# ---------- la fonte: controlli ----------

class SourceError(ValueError):
    """La fonte non si può leggere. Il messaggio non riporta mai il corpo di una risposta."""


def check_url(url: str) -> tuple[str, str]:
    """(nome dell'host, percorso da chiedere) di un indirizzo https sulla porta 443 e senza credenziali."""
    if len(url) > 2000 or any(c.isspace() or not c.isprintable() for c in url):
        raise SourceError("indirizzo della fonte non valido")
    try:
        parts = urlsplit(url)
        port = parts.port
        host = (parts.hostname or "").encode("idna").decode("ascii")
    except ValueError:                       # porta o nome non leggibili
        raise SourceError("indirizzo della fonte non valido") from None
    if parts.scheme != "https" or not host:
        raise SourceError("la fonte deve essere un indirizzo https")
    if "@" in parts.netloc:
        raise SourceError("l'indirizzo della fonte non può contenere credenziali")
    if port not in (None, 443):
        raise SourceError("la fonte si legge solo sulla porta 443")
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    return host, url_quote(target, safe="/%:@!$&'()*+,;=-._~?")


def public_ip(address: str) -> bool:
    """Solo indirizzi pubblici: niente reti private, loopback, link-local (compresi i metadata 169.254.169.254),
    multicast o riservati, anche quando un IPv4 è scritto dentro un IPv6."""
    ip = ipaddress.ip_address(address.split("%")[0])
    if ip.version == 4 and ip in RELAY_6TO4:
        return False
    if ip.version == 6:
        # site-local (dismesso) e ISATAP, che porta un IPv4 negli ultimi 32 bit
        if ip.is_site_local or (int(ip) >> 32) & 0xFFFFFFFF in (0x00005EFE, 0x02005EFE):
            return False
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if inner is None and ip in NAT64:
            inner = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        if inner is not None:
            return public_ip(str(inner))
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def check_name(name: str) -> str:
    if not SOURCE_NAME.fullmatch(name):
        raise SourceError("la fonte è un indirizzo https oppure il nome di un file .txt nella cartella sources, senza percorso")
    return name


# ---------- la fonte: lettura ----------

def resolve_host(host: str) -> list[str]:
    return list(dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))


class PinnedConnection(http.client.HTTPSConnection):
    """HTTPS verso l'indirizzo IP già controllato, con certificato e Host del nome richiesto.

    Senza il vincolo, una seconda risoluzione del nome potrebbe portare a un indirizzo privato. http.client non
    legge variabili proxy né netrc.
    """

    def __init__(self, host: str, ip: str, timeout: float):
        super().__init__(host, 443, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip
        self._raw = None

    def connect(self):
        raw = socket.create_connection((self._ip, 443), self.timeout)
        self.sock = self._raw = self._context.wrap_socket(raw, server_hostname=self.host)

    def abort(self):
        """Interrompe la lettura allo scadere del tempo totale, anche se il server manda un byte alla volta."""
        if self._raw is not None:
            try:
                self._raw.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def open_connection(host: str, ip: str, timeout: float) -> PinnedConnection:
    return PinnedConnection(host, ip, timeout)


def _decode(body: bytes, content_type: str) -> str:
    """Testo di una risposta HTML o di testo semplice; altri tipi si rifiutano."""
    kind = content_type.split(";")[0].strip().lower()
    if not (kind.startswith("text/") or kind == "application/xhtml+xml"):
        raise SourceError("tipo di documento non gestito: serve HTML o testo. Salvalo come testo nella cartella sources")
    m = re.search(r"charset\s*=\s*\"?([A-Za-z0-9._-]+)", content_type, re.I)
    try:
        charset = codecs.lookup(m[1]).name if m else "utf-8"
    except LookupError:
        charset = None
    if charset not in CHARSETS:
        raise SourceError("codifica del documento non gestita: salvalo come testo UTF-8 nella cartella sources")
    text = body.decode(charset, "replace")
    return html_to_text(text) if "html" in kind else text


def _get(host: str, target: str, deadline: float, max_bytes: int) -> tuple[int, str | None, str, bytes]:
    """Una richiesta: (stato, Location, Content-Type, corpo)."""
    ips = resolve_host(host)
    if not ips or not all(public_ip(ip) for ip in ips):
        raise SourceError("la fonte porta a un indirizzo non pubblico")
    conn, error = None, None
    for ip in ips:
        left = deadline - time.monotonic()
        if left <= 0:
            break
        conn = open_connection(host, ip, left)
        try:
            conn.connect()
            break
        except OSError as e:                 # per esempio IPv6 senza rotta: si prova l'indirizzo seguente
            conn.close()
            conn, error = None, e
    if conn is None:
        raise SourceError(f"fonte non raggiungibile ({type(error).__name__ if error else 'tempo scaduto'})")
    timer = threading.Timer(max(deadline - time.monotonic(), 0), conn.abort)
    timer.daemon = True
    timer.start()
    try:
        conn.request("GET", target, headers={"User-Agent": "dc-monitor (lettura di una fonte pubblica)",
                                             "Accept": "text/html, text/plain", "Accept-Encoding": "identity"})
        r = conn.getresponse()
        if r.status != 200:
            return r.status, r.getheader("Location"), "", b""
        if (r.getheader("Content-Encoding") or "identity").lower() != "identity":
            raise SourceError("la fonte risponde compressa anche se non richiesto")
        body = bytearray()
        while chunk := r.read1(65536):
            body += chunk
            if len(body) > max_bytes:
                raise SourceError(f"documento oltre il limite di {max_bytes} byte")
            if time.monotonic() > deadline:
                break
        if time.monotonic() > deadline:
            raise SourceError("tempo scaduto nella lettura della fonte")
        if getattr(r, "length", None):       # il server ha annunciato più byte di quelli arrivati
            raise SourceError("documento interrotto prima della fine")
        return 200, None, r.getheader("Content-Type") or "", bytes(body)
    except (OSError, http.client.HTTPException) as e:
        if time.monotonic() >= deadline:     # la connessione l'ha chiusa il timer
            raise SourceError("tempo scaduto nella lettura della fonte") from None
        raise SourceError(f"lettura della fonte non riuscita ({type(e).__name__})") from None
    finally:
        timer.cancel()
        conn.close()


def fetch_source(url: str, cfg: dict = ASSISTED) -> tuple[str, str]:
    """(testo, indirizzo letto) del documento indicato. I reindirizzamenti si seguono a mano, ognuno ricontrollato."""
    deadline = time.monotonic() + cfg["source_timeout_s"]
    for _ in range(cfg["source_redirects"] + 1):
        host, target = check_url(url)
        try:
            status, location, content_type, body = _get(host, target, deadline, cfg["source_max_bytes"])
        except SourceError:
            raise
        except (OSError, UnicodeError) as e:           # nome che non si risolve
            raise SourceError(f"fonte non raggiungibile ({type(e).__name__})") from None
        if status in (301, 302, 303, 307, 308) and location:
            url = urljoin(url, location)
            continue
        if status != 200:
            raise SourceError(f"la fonte risponde HTTP {status}")
        return _decode(body, content_type), url
    raise SourceError("troppi reindirizzamenti")


def read_file(data_dir: Path, name: str, cfg: dict = ASSISTED) -> str:
    """Testo di un file messo da una persona in <dati>/sources/: niente percorsi né collegamenti simbolici."""
    folder = data_dir / SOURCES_DIR
    path = folder / check_name(name)
    if folder.is_symlink() or path.is_symlink():
        raise SourceError("la cartella sources e i suoi file non possono essere collegamenti simbolici")
    try:
        # NOFOLLOW e NONBLOCK: un collegamento o una pipe messi dopo il controllo non si seguono e non bloccano
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        raise SourceError(f"file non trovato nella cartella sources: {name}") from None
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise SourceError(f"{name} non è un file")
    with os.fdopen(fd, "rb") as f:
        body = f.read(cfg["source_max_bytes"] + 1)
    if len(body) > cfg["source_max_bytes"]:
        raise SourceError(f"documento oltre il limite di {cfg['source_max_bytes']} byte")
    try:
        return body.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SourceError(f"{name} non è testo UTF-8") from None
