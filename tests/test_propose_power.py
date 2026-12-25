"""Proposte di potenza (issues #20 e #91) e lettura della fonte. Documenti in fixture, rete e DNS sempre finti."""
import contextlib
import csv
import io
import json
import os
import socket
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from pipeline import propose_power as pp
from pipeline.config import ASSISTED

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)


def figures(name):
    return json.loads((FIXTURES / f"potenza_proposta_{name}.json").read_text(encoding="utf-8"))["figures"]


def review(doc, name):
    document = (FIXTURES / f"potenza_doc_{doc}.txt").read_text(encoding="utf-8")
    return pp.review("w945724439", figures(name), document, "https://example.org/doc", "Documento di prova", "2026-12-16",
                     "modello-di-prova", now=NOW)


def written(data_dir):
    text = (data_dir / "proposals" / "proposed_power.csv").read_text(encoding="utf-8")
    return list(csv.DictReader(ln for ln in text.splitlines() if not ln.startswith("#")))


# ---------- funzioni pure ----------

@pytest.mark.parametrize("ref, osm_id", [("way/945724439", "w945724439"), ("w12", "w12"), ("node/5", "n5"), ("relation/7", "r7")])
def test_site_id(ref, osm_id):
    assert pp.site_id(ref) == osm_id


def test_site_id_rejects_anything_else():
    with pytest.raises(ValueError):
        pp.site_id("way/12; rm -rf")


@pytest.mark.parametrize("text, n", [
    ("una potenza IT di 24 MW", 24.0), ("un PUE medio di 1,25", 1.25), ("48.5 MW", 48.5),
    ("48MW+ of IT load", 48.0), ("1.200 kW", 1200.0),
])
def test_numbers_in(text, n):
    assert n in pp.numbers_in(text)


def test_html_to_text_drops_markup_and_scripts():
    page = "<html><script>var x='24 MW'</script><style>p{}</style><p>Potenza IT &egrave; di <b>24&nbsp;MW</b>.</p></html>"
    assert pp.html_to_text(page) == "Potenza IT è di 24\xa0MW ."
    assert pp.html_to_text("<p>uno</p><script>mai chiuso 99 MW") == "uno"


def test_html_to_text_stays_fast_on_hostile_pages():
    for page in ("<" * 300_000, "<script " * 40_000, "<a" * 200_000):
        pp.html_to_text(page)                        # con espressioni quadratiche non finirebbe in tempi ragionevoli


# ---------- i casi ----------

def test_clear_figure_becomes_a_proposal_with_provenance():
    res = review("chiaro", "chiaro")
    first, second = res["rows"]
    assert (first["status"], first["it_mw"], first["value_type"], first["perimeter"]) == ("proposta", 24, "installata", "campus")
    assert first["reference_date"] == "2025-12-31" and first["pue"] == 1.25
    assert first["source_url"] == "https://example.org/doc" and first["read_at"] == "2026-12-16"
    assert first["quote"].startswith("Al 31 dicembre 2025")
    assert first["model"] == "modello-di-prova (dichiarato, non verificato)" and first["prompt_version"] == pp.PROMPT_VERSION
    assert "non verificato" in res["provenance"]["model_declared_by"]
    # il secondo numero è potenza IT a regime, con una data solo come anno: proposta, ma la data non si inventa
    assert (second["status"], second["value_type"], second["reference_date"]) == ("proposta", "a_regime", "")


def test_electrical_power_and_mva_are_ambiguous_and_not_converted():
    rows = review("ambiguo", "ambiguo")["rows"]
    assert [(r["status"], r["reason"], r["it_mw"]) for r in rows] == [
        ("ambigua", "potenza_elettrica", ""), ("ambigua", "potenza_non_indicata", "")]


def test_no_figure_gives_no_rows():
    res = review("nessuno", "nessuno")
    assert res["status"] == "ok" and res["rows"] == []


def test_number_absent_from_the_quote_is_discarded():
    (row,) = review("chiaro", "numero_assente")["rows"]
    assert (row["status"], row["reason"], row["it_mw"]) == ("scartata", "numero_assente_dalla_citazione", "")


def test_invented_quote_discards_only_its_row(tmp_path):
    good = figures("chiaro")[0]
    invented = {**good, "quote": "Il campus ha una potenza IT di 99 MW.", "value": 99}
    pue = {**good, "pue_quote": "Il PUE è 1,25 secondo il gestore."}
    document = (FIXTURES / "potenza_doc_chiaro.txt").read_text(encoding="utf-8")
    res = pp.review("w1", [invented, good, pue], document, "https://example.org/doc", "", "2026-12-16", "m", now=NOW)
    assert [(r["status"], r["reason"]) for r in res["rows"]] == [
        ("scartata", "citazione_assente_dal_documento"), ("proposta", ""), ("scartata", "citazione_assente_dal_documento")]
    assert res["rows"][0]["it_mw"] == "" and invented["quote"] not in res["provenance"]["quotes"]
    assert pp.append_power(tmp_path, res["rows"]) == 1
    assert [r["quote"] for r in written(tmp_path)] == [good["quote"]]
    (row,) = review("chiaro", "citazione_inventata")["rows"]
    assert (row["status"], row["reason"]) == ("scartata", "citazione_assente_dal_documento")


def test_a_wrong_schema_still_rejects_the_whole_call():
    res = pp.review("w1", [figures("chiaro")[0], {"value": 1}], "x", "https://example.org/doc", "", "2026-12-16", "m")
    assert res["status"] == "discarded" and res["rows"] == []


# ---------- numeri, unità e «potenza IT» ----------

def one(document, quote, value, unit="MW", kind="it"):
    fig = {"value": value, "unit": unit, "power_kind": kind, "value_type": "installata", "perimeter": "campus",
           "reference_date": None, "pue": None, "pue_quote": None, "quote": quote}
    (row,) = pp.review("w1", [fig], document, "https://example.org/doc", "", "2026-12-16", "m", now=NOW)["rows"]
    return row["status"], row["reason"], row["it_mw"]


@pytest.mark.parametrize("document, value, unit, mw", [
    ("IT load of 1,200.5 kW.", 1200.5, "kW", 1.2), ("Potenza IT di 1.200,5 kW.", 1200.5, "kW", 1.2),
    ("Potenza IT di 1 200 kW.", 1200, "kW", 1.2), ("Potenza IT di 1\u00a0200 kW.", 1200, "kW", 1.2),
    ("Potenza IT di 1\u202f200 kW.", 1200, "kW", 1.2), ("IT load of 1'200 kW.", 1200, "kW", 1.2),
    ("IT load of 1’200 kW.", 1200, "kW", 1.2),
    ("The campus aims to support 48MW+ of IT load with construction to begin in 2023.", 48, "MW", 48),
    ("Critical load: 48 megawatts.", 48, "MW", 48), ("A 48-megawatt critical IT campus.", 48, "MW", 48),
    ("Il sito offre 30MW di potenza IT.", 30, "MW", 30), ("Sono 24 MW IT installati.", 24, "MW", 24),
    ("Un carico informatico di 24 MW.", 24, "MW", 24),
])
def test_proposed(document, value, unit, mw):
    assert one(document, document, value, unit) == ("proposta", "", mw)


@pytest.mark.parametrize("quote, value, unit", [
    ("La potenza IT è 48,5 MW.", 485, "MW"), ("IT load of 1,36 MW.", 136, "MW"),
])
def test_a_decimal_is_not_thousands(quote, value, unit):
    assert one(quote, quote, value, unit)[1] == "numero_assente_dalla_citazione"


@pytest.mark.parametrize("document, quote, value, unit", [
    ("La potenza IT è 48,5 MW.", ",5 MW", 5, "MW"), ("La potenza IT è 48,5 MW.", "La potenza IT è 48,", 48, "MW"),
    ("La potenza IT è 1 200 kW.", "200 kW", 200, "kW"), ("IT load of 1'200 kW.", "200 kW", 200, "kW"),
    ("IT load of 1\u00a0200 kW.", "200 kW", 200, "kW"), ("La potenza IT è 1 200 kW.", "La potenza IT è 1", 1, "kW"),
])
def test_a_quote_cannot_cut_a_number(document, quote, value, unit):
    assert one(document, quote, value, unit) == ("scartata", "citazione_assente_dal_documento", "")


def test_a_year_before_the_number_is_not_a_thousands_group():
    assert one("Nel 2024 100 MW di potenza IT.", "100 MW di potenza IT", 100) == ("proposta", "", 100)


@pytest.mark.parametrize("quote, value, unit", [
    ("Aperto nel 2024, potenza IT 48 MW.", 2024, "MW"), ("IT load 48 kW.", 48, "MW"), ("IT load 48 MW.", 48, "kW"),
    ("IT load 48 MWh.", 48, "MW"), ("IT load 48 MWe.", 48, "MW"), ("Potenza IT: 48, in tre fasi da MW.", 48, "MW"),
    ("IT load 48 MVA.", 48, "MW"),
])
def test_unit_must_be_beside_the_number(quote, value, unit):
    assert one(quote, quote, value, unit) == ("ambigua", "unita_assente_dalla_citazione", "")


@pytest.mark.parametrize("quote", [
    "Il sito ha una potenza di 48 MW.", "The site offers 48 MW, it is said.", "Potenza elettrica 48 MW.",
    "At 48 MW it is the largest.",
])
def test_it_power_must_be_said_in_the_quote(quote):
    assert one(quote, quote, 48) == ("ambigua", "potenza_it_non_citata", "")


def test_a_source_file_is_named_in_note_and_provenance(tmp_path):
    document = (FIXTURES / "potenza_doc_chiaro.txt").read_text(encoding="utf-8")
    res = pp.review("w1", figures("chiaro"), document, "https://example.org/doc", "", "2026-12-16", "m", now=NOW,
                    source_file="doc.txt")
    origin = "testo da sources/doc.txt, indirizzo dichiarato"
    assert res["provenance"]["source_note"] == origin and all(r["note"].endswith(origin) for r in res["rows"])
    assert pp.append_power(tmp_path, res["rows"]) == 2 and written(tmp_path)[0]["note"].endswith(origin)
    assert "source_note" not in review("chiaro", "chiaro")["provenance"]


def test_html_comments_are_dropped():
    assert pp.html_to_text("<p>a</p><!-- <p>120 MW IT</p> --><p>b</p><!----><p>c</p><!-->d") == "a\nb\nc\nd"
    assert pp.html_to_text("<p>a</p><!-- mai chiuso <p>99 MW</p>") == "a"
    assert pp.html_to_text("<script>var s='<!--'</script><p>b</p>") == "b"
    pp.html_to_text("<!--" * 100_000)


# ---------- il file delle proposte che c'è già ----------

def csv_after(tmp_path, change):
    rows = review("chiaro", "chiaro")["rows"]
    pp.append_power(tmp_path, rows[:1])
    f = tmp_path / "proposals" / "proposed_power.csv"
    f.write_text(change(f.read_text(encoding="utf-8")), encoding="utf-8")
    return f, rows


@pytest.mark.parametrize("change, reason", [
    (lambda s: s.replace(",", ";"), "«;»"), (lambda s: "\ufeff" + s, "BOM"),
    (lambda s: s.replace("osm_id,it_mw", "it_mw,osm_id"), "intestazione"),
    (lambda s: s.replace(",proposed_at\n", "\n"), "intestazione"),
    (lambda s: "a,b,c\n", "intestazione"),
])
def test_an_unexpected_file_is_left_alone(tmp_path, change, reason):
    f, rows = csv_after(tmp_path, change)
    before = f.read_bytes()
    with pytest.raises(pp.ProposalsError, match=reason) as e:
        pp.append_power(tmp_path, rows)
    assert "proposed_power.csv" in str(e.value) and "spostalo" in str(e.value) and f.read_bytes() == before


@pytest.mark.parametrize("change", [lambda s: s.rstrip("\n"), lambda s: pp.POWER_HEADER, lambda s: "",
                                    lambda s: pp.POWER_HEADER.rstrip("\n"), lambda s: "\n"])
def test_the_header_is_added_and_lines_stay_apart(tmp_path, change):
    f, rows = csv_after(tmp_path, change)
    kept = len(written(tmp_path)) if "osm_id," in f.read_text(encoding="utf-8") else 0
    assert pp.append_power(tmp_path, rows) == 2 - kept
    out = written(tmp_path)
    assert len(out) == 2 and tuple(out[0]) == pp.PROPOSED_COLUMNS and f.read_text(encoding="utf-8").startswith("# ")


def test_hand_edited_fields_with_quotes_and_new_lines_are_read(tmp_path):
    f, rows = csv_after(tmp_path, lambda s: s)
    edited = written(tmp_path)[0] | {"quote": 'detta "prima riga\n# seconda riga"', "source_title": 'il "campus"'}
    with f.open("w", encoding="utf-8", newline="") as out:
        out.write(pp.POWER_HEADER)
        w = csv.DictWriter(out, fieldnames=pp.PROPOSED_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerow(edited)
        out.write("# un appunto\n")
    assert pp.append_power(tmp_path, rows) == 2 and pp.append_power(tmp_path, rows) == 0


def test_appending_holds_the_lock(tmp_path, monkeypatch):
    held, seen = [], []
    real = pp.paths.exclusive

    @contextlib.contextmanager
    def lock(folder):
        with real(folder):
            held.append(folder)
            try:
                yield
            finally:
                held.pop()

    monkeypatch.setattr(pp.paths, "exclusive", lock)
    replace = pp.paths.replace_text
    monkeypatch.setattr(pp.paths, "replace_text", lambda path, text: (seen.append(list(held)), replace(path, text)))
    rows = review("chiaro", "chiaro")["rows"]
    for i in range(2):
        pp.append_rows(tmp_path / "proposals" / "p.csv", [rows[i]], pp.PROPOSED_COLUMNS, pp.POWER_HEADER,
                       lambda r: (seen.append(list(held)), r["quote"])[1])
    assert seen and all(s == [tmp_path / "proposals"] for s in seen)


# ---------- file delle proposte ----------

def test_proposals_are_written_apart_once_and_discarded_ones_are_not(tmp_path):
    rows = review("chiaro", "chiaro")["rows"] + review("chiaro", "numero_assente")["rows"]
    assert pp.append_power(tmp_path, rows) == 2
    assert pp.append_power(tmp_path, rows) == 0                  # righe identiche: non si ripetono
    out = written(tmp_path)
    assert [r["status"] for r in out] == ["proposta", "proposta"] and tuple(out[0]) == pp.PROPOSED_COLUMNS
    assert all(r["source_url"] and r["read_at"] and r["quote"] for r in out)
    other = [{**rows[0], "source_url": "https://example.org/altro"}]
    assert pp.append_power(tmp_path, other) == 1 and len(written(tmp_path)) == 3
    assert not list((tmp_path / "proposals").glob("*.nuovo"))


def test_cells_cannot_run_as_formulas_or_span_lines(tmp_path):
    row = {**review("chiaro", "chiaro")["rows"][0], "quote": "=cmd|' /C calc'!A0\n# riga", "source_title": " \t@somma(1)"}
    pp.append_power(tmp_path, [row])
    (r,) = written(tmp_path)
    assert r["quote"] == "'=cmd|' /C calc'!A0 # riga" and r["source_title"] == "'@somma(1)"
    assert pp.append_power(tmp_path, [row]) == 0


def test_a_missing_data_folder_is_not_created(tmp_path):
    with pytest.raises(FileNotFoundError):
        pp.append_power(tmp_path / "scollegato", review("chiaro", "chiaro")["rows"])


def test_estimate_reads_only_declared_power(tmp_path, monkeypatch):
    """Una proposta non entra nella stima: la pipeline legge solo declared_power.csv."""
    from pipeline import carbon
    from pipeline import run as run_mod
    monkeypatch.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    monkeypatch.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    assert run_mod.DECLARED_FILE.name == "declared_power.csv"
    dump = FIXTURES / "overpass_IT_2026-12-13.json"
    before = run_mod.run("IT", 609, tmp_path / "out", overpass_json=dump)
    pp.append_power(tmp_path / "out", review("chiaro", "chiaro")["rows"])
    after = run_mod.run("IT", 609, tmp_path / "out", overpass_json=dump)
    assert after["declared_power"] == before["declared_power"] and after["total_mtco2_y"] == before["total_mtco2_y"]
    assert "propose_power" not in (ROOT / "pipeline" / "run.py").read_text(encoding="utf-8")


# ---------- la fonte da rete ----------

@pytest.mark.parametrize("url", [
    "http://example.org/a", "ftp://example.org/a", "file:///etc/passwd", "https://", "https://example.org:8443/",
    "https://utente@example.org/", "https://utente:segreta@example.org/", "https://@example.org/",
    "https://example.org/a b", "https://example.org/\r\nHost: x", "https://example.org:99999/", "https://" + "a" * 2001,
])
def test_url_rejected(url):
    with pytest.raises(pp.SourceError):
        pp.check_url(url)


def test_url_accepted():
    assert pp.check_url("https://Example.org:443/a/è?q=1#x") == ("example.org", "/a/%C3%A8?q=1")
    assert pp.check_url("https://[2606:4700::1111]/") == ("2606:4700::1111", "/")


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",  # noqa: S104
    "224.0.0.1", "240.0.0.1", "::1", "::", "fe80::1", "fe80::1%en0", "fc00::1", "fd00:ec2::254", "ff02::1",
    "::ffff:169.254.169.254", "::ffff:127.0.0.1", "::ffff:10.0.0.1", "64:ff9b::a9fe:a9fe", "2002:a9fe:a9fe::1",
    "::169.254.169.254", "::127.0.0.1",
])
def test_private_addresses_are_not_public(ip):
    assert not pp.public_ip(ip)


@pytest.mark.parametrize("ip", ["93.184.215.14", "1.1.1.1", "2606:4700::1111", "::ffff:1.1.1.1", "64:ff9b::101:101"])
def test_public_addresses(ip):
    assert pp.public_ip(ip)


class Response:
    def __init__(self, status=200, body=b"", headers=None, length=None):
        self.status, self.length = status, length
        self.headers = {"Content-Type": "text/plain; charset=utf-8", **(headers or {})}
        self._body = io.BytesIO(body)

    def getheader(self, name):
        return self.headers.get(name)

    def read1(self, n):
        return self._body.read(n)


@pytest.fixture
def web(monkeypatch):
    """Rete e DNS finti: `pages` per indirizzo, `dns` per nome; `seen` raccoglie (host, ip, percorso)."""
    fake = SimpleNamespace(pages={}, dns={"example.org": ["93.184.215.14"]}, seen=[])

    def resolve(host):
        if host not in fake.dns:
            raise socket.gaierror("nome sconosciuto")
        return fake.dns[host]

    def connect(host, ip, timeout):
        conn = SimpleNamespace(connect=lambda: None, close=lambda: None, abort=lambda: None)

        def request(method, target, headers):
            fake.seen.append((host, ip, target))
            conn.response = fake.pages[f"https://{host}{target}"]

        conn.request = request
        conn.getresponse = lambda: conn.response
        return conn

    monkeypatch.setattr(pp, "resolve_host", resolve)
    monkeypatch.setattr(pp, "open_connection", connect)
    return fake


def test_fetch_html_and_text(web):
    web.pages["https://example.org/a"] = Response(body=b"<p>24 MW IT</p><script>x</script>",
                                                  headers={"Content-Type": "text/html"})
    assert pp.fetch_source("https://example.org/a") == ("24 MW IT", "https://example.org/a")
    web.pages["https://example.org/t"] = Response(body="è".encode("latin-1"),
                                                  headers={"Content-Type": "text/plain; charset=latin-1"})
    assert pp.fetch_source("https://example.org/t")[0] == "è"
    assert web.seen[0] == ("example.org", "93.184.215.14", "/a")          # collegato all'indirizzo controllato


@pytest.mark.parametrize("addresses", [["127.0.0.1"], ["169.254.169.254"], ["::ffff:10.0.0.1"], ["93.184.215.14", "10.0.0.1"], []])
def test_name_resolving_to_a_private_address_is_never_contacted(web, addresses):
    web.dns["interno.example"] = addresses
    with pytest.raises(pp.SourceError, match="non pubblico"):
        pp.fetch_source("https://interno.example/")
    assert web.seen == []


def test_redirects_are_checked_one_by_one(web):
    web.pages["https://example.org/a"] = Response(302, headers={"Location": "/b"})
    web.pages["https://example.org/b"] = Response(body=b"ok")
    assert pp.fetch_source("https://example.org/a") == ("ok", "https://example.org/b")
    web.dns["metadata.example"] = ["169.254.169.254"]
    for target in ("https://metadata.example/latest", "https://169.254.169.254/latest", "http://example.org/b",
                   "https://u:p@example.org/b", "https://example.org:8080/"):
        web.dns["169.254.169.254"] = ["169.254.169.254"]
        web.pages["https://example.org/a"] = Response(302, headers={"Location": target})
        web.seen.clear()
        with pytest.raises(pp.SourceError):
            pp.fetch_source("https://example.org/a")
        assert len(web.seen) == 1, target


def test_redirect_limit(web):
    hops = ASSISTED["source_redirects"]
    for i in range(hops + 1):
        web.pages[f"https://example.org/{i}"] = Response(302, headers={"Location": f"/{i + 1}"})
    with pytest.raises(pp.SourceError, match="troppi reindirizzamenti"):
        pp.fetch_source("https://example.org/0")
    assert len(web.seen) == hops + 1


@pytest.mark.parametrize("response, reason", [
    (Response(body=b"x" * 11), "oltre il limite"),
    (Response(body=b"%PDF", headers={"Content-Type": "application/pdf"}), "tipo di documento"),
    (Response(body=b"x", headers={"Content-Type": ""}), "tipo di documento"),
    (Response(404, body=b"segreto nel corpo"), "HTTP 404"),
    (Response(body=b"x", headers={"Content-Encoding": "gzip"}), "compressa"),
    (Response(body=b"x", length=9), "interrotto"),
])
def test_bad_responses(web, response, reason):
    web.pages["https://example.org/a"] = response
    with pytest.raises(pp.SourceError, match=reason) as e:
        pp.fetch_source("https://example.org/a", {**ASSISTED, "source_max_bytes": 10})
    assert "segreto" not in str(e.value)


def test_unknown_host_and_total_time(web):
    with pytest.raises(pp.SourceError, match="non raggiungibile"):
        pp.fetch_source("https://nessuno.example/")
    web.pages["https://example.org/a"] = Response(body=b"x")
    with pytest.raises(pp.SourceError, match="tempo scaduto"):
        pp.fetch_source("https://example.org/a", {**ASSISTED, "source_timeout_s": 0})


def test_connection_is_pinned_to_the_checked_address(monkeypatch):
    seen = {}
    monkeypatch.setattr(socket, "create_connection", lambda address, timeout: seen.setdefault("address", address))
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")            # le variabili proxy non contano
    conn = pp.PinnedConnection("example.org", "93.184.215.14", 5)
    assert conn._context.check_hostname                                 # certificato del nome richiesto
    conn._context = SimpleNamespace(wrap_socket=lambda raw, server_hostname: seen.setdefault("sni", server_hostname))
    conn.connect()
    assert seen == {"address": ("93.184.215.14", 443), "sni": "example.org"}


# ---------- la fonte da file ----------

@pytest.fixture
def sources(tmp_path):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "doc.txt").write_text("24 MW IT", encoding="utf-8")
    (tmp_path / "segreto.txt").write_text("personale", encoding="utf-8")
    return tmp_path


def test_read_file(sources):
    assert pp.read_file(sources, "doc.txt") == "24 MW IT"


@pytest.mark.parametrize("name", ["../segreto.txt", "/etc/passwd", "sources/doc.txt", "..\\segreto.txt", "doc.md", ".txt",
                                  "doc.txt\n", "manca.txt"])
def test_file_names_with_paths_are_refused(sources, name):
    with pytest.raises(pp.SourceError):
        pp.read_file(sources, name)


def test_links_directories_pipes_and_big_files_are_refused(sources):
    folder = sources / "sources"
    os.symlink(sources / "segreto.txt", folder / "link.txt")
    (folder / "cartella.txt").mkdir()
    os.mkfifo(folder / "pipe.txt")
    for name in ("link.txt", "cartella.txt", "pipe.txt"):
        with pytest.raises(pp.SourceError):
            pp.read_file(sources, name)
    with pytest.raises(pp.SourceError, match="oltre il limite"):
        pp.read_file(sources, "doc.txt", {**ASSISTED, "source_max_bytes": 3})
    other = sources / "altro"
    other.mkdir()
    os.symlink(folder, other / "sources")
    with pytest.raises(pp.SourceError, match="simbolici"):
        pp.read_file(other, "doc.txt")


# ---------- rete: codifiche, indirizzi, tempo, indirizzo successivo ----------

@pytest.mark.parametrize("charset", ["utf-8", "UTF8", "us-ascii", "ascii", "iso-8859-1", "latin1", "iso-8859-15",
                                     "latin9", "windows-1250", "cp1252", "utf-16"])
def test_accepted_charsets(charset):
    assert pp._decode("24 MW".encode(charset), f"text/plain; charset={charset}") == "24 MW"


@pytest.mark.parametrize("charset", ["punycode", "idna", "undefined", "unicode_escape", "utf-7", "cp037", "hex", "boh"])
def test_other_charsets_are_refused(charset):
    with pytest.raises(pp.SourceError, match="codifica"):
        pp._decode(b"abc-def", f"text/plain; charset={charset}")


@pytest.mark.parametrize("ip", ["fec0::1", "feff::1", "2606:4700::5efe:7f00:1", "2606:4700::200:5efe:a00:1",
                                "2606:4700::5efe:808:808", "192.88.99.1", "::ffff:192.88.99.1"])
def test_more_addresses_that_are_not_public(ip):
    assert not pp.public_ip(ip)


class Slow(Response):
    """Legge solo quando lo dice il test: fino all'interruzione, oppure oltre il tempo totale."""

    def __init__(self, wait):
        super().__init__(body=b"24 MW")
        self.stopped, self.wait = threading.Event(), wait

    def read1(self, n):
        if not self.stopped.wait(self.wait) or not self.stopped.is_set():
            return super().read1(n)
        raise OSError("connessione chiusa")


def slow_web(web, monkeypatch, response, obeys):
    web.pages["https://example.org/a"] = response
    fake = pp.open_connection
    aborted = []

    def connect(host, ip, timeout):
        conn = fake(host, ip, timeout)
        conn.abort = lambda: (aborted.append(True), response.stopped.set()) if obeys else None
        return conn

    monkeypatch.setattr(pp, "open_connection", connect)
    return aborted


def test_total_time_interrupts_a_stalled_read(web, monkeypatch):
    aborted = slow_web(web, monkeypatch, Slow(2), obeys=True)
    started = time.monotonic()
    with pytest.raises(pp.SourceError, match="tempo scaduto"):
        pp.fetch_source("https://example.org/a", {**ASSISTED, "source_timeout_s": 0.05})
    assert aborted and time.monotonic() - started < 1


def test_total_time_is_checked_even_if_the_read_ends(web, monkeypatch):
    slow_web(web, monkeypatch, Slow(0.1), obeys=False)
    with pytest.raises(pp.SourceError, match="tempo scaduto"):
        pp.fetch_source("https://example.org/a", {**ASSISTED, "source_timeout_s": 0.05})


def test_the_next_address_is_tried(web, monkeypatch):
    web.dns["example.org"] = ["2606:4700::1111", "93.184.215.14"]
    web.pages["https://example.org/a"] = Response(body=b"ok")
    fake = pp.open_connection

    def connect(host, ip, timeout):
        conn = fake(host, ip, timeout)
        if ":" in ip:
            def refuse():
                raise OSError("senza rotta")
            conn.connect = refuse
        return conn

    monkeypatch.setattr(pp, "open_connection", connect)
    assert pp.fetch_source("https://example.org/a")[0] == "ok"
    assert web.seen == [("example.org", "93.184.215.14", "/a")]
