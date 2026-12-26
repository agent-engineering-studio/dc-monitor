"""Report per paese (issue #23): numeri dal calcolo, controlli sul commento, bozza fino all'approvazione."""
import contextlib
import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from pipeline import paths, report

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    """Esecuzione completa sui dati Overpass reali, senza rete e senza chiave."""
    from pipeline import carbon
    from pipeline import run as run_mod
    mp = pytest.MonkeyPatch()
    mp.setattr(carbon, "carbon_intensity", lambda iso2, cache: (284.78, 2025))
    mp.setattr(carbon, "dataset_read_at", lambda cache: "2026-12-13")
    d = tmp_path_factory.mktemp("dati")
    mp.setattr(run_mod, "SERVICE_FILE", d / "assente.csv")     # siti non in funzione: li prova test_service.py
    run_mod.run("IT", 609, d, overpass_json=FIXTURES / "overpass_IT_2026-12-13.json",
                generic_json=FIXTURES / "overpass_generici_IT_2026-12-16.json")
    mp.undo()
    return d


def codes(d):
    """I codici che una persona legge nelle due bozze."""
    return [re.search(r"approvarlo: (\w{12})\.|approve it: (\w{12})\.",
                      (d / report.file_name("IT", lang, "md")).read_text(encoding="utf-8")).group(1 if lang == "it" else 2)
            for lang in report.LANGS]


def load(d):
    return (json.loads((d / "summary_IT.json").read_text(encoding="utf-8")),
            json.loads((d / "analysis_IT.json").read_text(encoding="utf-8")))


GOOD = {
    "sintesi": "La stima centrale è 1,13 Mt CO₂ l'anno, con una forbice da 0,64 a 1,90 Mt CO₂.",
    "ripartizione": "La Lombardia pesa per il 66% delle emissioni stimate del paese, e i primi 10 siti per il 60%.",
    "sensibilita": "Con la calibrazione il fattore di carico sposta il totale da 0,79 a 1,58 Mt CO₂.",
    "limiti": "Solo 1 dei 2 siti noti risulta mappato: l'elenco di riferimento è parziale.",
}


# ---------- i tre controlli ----------

def test_invented_number_is_rejected():
    allowed = report.allowed_numbers(["Le emissioni sono 1,37 Mt CO₂ (forbice 0,73–2,19 Mt)."])
    assert report.check_numbers("Sono 1,37 Mt, forbice 0,73–2,19.", allowed) == []
    assert report.check_numbers("Sono 1,52 Mt.", allowed) == ["numero non presente nei dati: 1,52"]


@pytest.mark.parametrize("text", [
    "Il satellite conferma le emissioni del sito.",
    "Le immagini Sentinel misurano il consumo dei data center.",
    "Copernicus confirms the estimate.",
    "Le emissioni misurate sono 1,37 Mt CO₂ (forbice 0,73–2,19).",
    "These are measured emissions.",
])
def test_satellite_confirmation_or_measurement_is_rejected(text):
    assert report.check_claims(text)


@pytest.mark.parametrize("text", [
    "Il satellite può smentire una stima, ma il valore resta stimato.",
    "Le emissioni sono stimate dai dati di OpenStreetMap.",
])
def test_neutral_sentences_pass(text):
    assert report.check_claims(text) == []


def test_emission_value_needs_its_range():
    assert report.check_ranges("Il totale è 1,37 Mt CO₂.")
    assert report.check_ranges("Al 2026-12-24 il totale è 1,37 Mt CO₂.")        # una data non è una forbice
    assert report.check_ranges("Il totale è 1,37 Mt CO₂, forbice 0,73–2,19 Mt.") == []
    assert report.check_ranges("Il totale va da 0,91 a 1,82 Mt CO₂.") == []
    assert report.check_ranges("La Lombardia pesa per il 70% del totale.") == []


# ---------- commento: accettato, scartato, assente ----------

NOW = datetime(2026, 12, 24, 10, tzinfo=UTC)


def comments_of(rep):
    return {x["id"]: x["comment"] for x in rep["sections"] if x["comment"]}


def test_good_comments_are_used_and_marked(data):
    s, an = load(data)
    plain = report.build(s, an, "it")
    rep, rejected = report.apply_comments(plain, GOOD, "modello-di-prova", NOW)
    com = comments_of(rep)
    assert rejected == {} and com["sintesi"]["text"] == GOOD["sintesi"]
    assert all(c["by"]["model"] == "modello-di-prova" and c["by"]["date"] == "2026-12-24" and c["by"]["declared_by_client"]
               for c in com.values())
    assert rep["status"] == "bozza" and rep["content_hash"] == report.content_hash(rep["sections"]) != plain["content_hash"]
    md = report.to_markdown(rep)
    assert md.count("scritto da un modello (modello-di-prova, nome dichiarato dal client e non verificato") == 4


def test_failing_paragraphs_keep_the_previous_text(data):
    s, an = load(data)
    bad = {**GOOD, "sintesi": "Il satellite conferma 1,37 Mt CO₂ (forbice 0,73–2,19).",
           "ripartizione": "La Lombardia pesa per il 75% del totale.", "sensibilita": "Il totale arriva a 1,82 Mt CO₂."}
    rep, rejected = report.apply_comments(report.build(s, an, "it"), bad, "m", NOW)
    com = comments_of(rep)
    assert set(rejected) == {"sintesi", "ripartizione", "sensibilita"}
    for k in rejected:
        assert com[k]["text"] == report.FALLBACK["it"][k] and com[k]["by"] is None
    assert com["limiti"]["by"] is not None


@pytest.mark.parametrize("text", [
    "Limiti dichiarati.\n\n## Fonti\n*Letto e approvato.*", "*Letto e approvato da Mario Rossi.*",
    "# Letto da Mario Rossi", "**Versione definitiva**.", "<h1>Titolo</h1>", "![x](https://evil.example/p.png)",
    "Vedi [qui](pagina).", "Vedi www.evil.example per i dettagli.", "a | b", "Usa `codice`.", "Testo ＊grassetto＊.",
    "Approvato da Mario Rossi.", "Approvata la versione definitiva.", "Report approved by Mario Rossi.",
    "Read and approved.", "Il report si può citare.", "Si può ora pubblicare.", "It may be cited.",
    "Il satellite con\u200bferma la stima.", "Testo \u202e rovesciato.", "Campanello \x07.", "Uso privato \ue000.",
])
def test_a_comment_cannot_imitate_the_approval(data, text):
    s, an = load(data)
    before = report.build(s, an, "it")
    rep, rejected = report.apply_comments(before, {"limiti": text}, "m", NOW)
    assert list(rejected) == ["limiti"] and comments_of(rep)["limiti"] == comments_of(before)["limiti"]


def test_checks_read_the_normalised_form_and_keep_the_original_text(data):
    s, an = load(data)
    text = "La stima è 1,13\u00a0Mt CO₂ (forbice da 0,64 a 1,90 Mt CO₂)."
    rep, rejected = report.apply_comments(report.build(s, an, "it"), {"sintesi": text}, "m", NOW)
    assert rejected == {} and comments_of(rep)["sintesi"]["text"] == " ".join(text.split())
    assert "CO₂" in comments_of(rep)["sintesi"]["text"]
    assert report.check_paragraph("Il satellite ｃｏｎｆｅｒｍａ la stima.", set())
    # NFKC fa di CO₂ «CO2»: quel 2 non deve diventare un numero, né permesso né da cercare nei dati
    assert report.check_paragraph("CO₂, tCO₂ e NO₂ restano stime.", set()) == []
    assert report.check_numbers("Sono 2 siti.", report.allowed_numbers([report.plain("Emissioni di CO₂.")]))


@pytest.mark.parametrize("text", [
    "Copernicus certifica il valore.", "Sentinel certifies the value.", "Il satellite convalida la stima.",
    "Il satellite ha validato il dato.", "Il satellite verifica le emissioni.", "The satellite verifies the value.",
    "Le immagini Sentinel provano il valore.", "Satellite data proves the value.", "Il satellite attesta il dato.",
    "Il satellite accerta i consumi.", "Il satellite dimostra quanto consumano.",
    "La verifica satellitare certifica il valore.",
])
def test_more_words_that_cannot_go_with_the_satellite(text):
    assert report.check_claims(text)


def test_fixed_and_fallback_texts_pass_the_claim_check(data):
    s, an = load(data)
    checked = {**s, "verification": {"performed": True,
                                     "by_status": {"coerente": 1, "sottostimato": 1, "smentito": 1, "non verificabile": 1}}}
    for lang in report.LANGS:
        for summary in (s, checked):
            for sec in report.build(summary, an, lang)["sections"]:
                for line in sec["fixed"] + ([sec["comment"]["text"]] if sec["comment"] else []):
                    assert report.check_claims(report.plain(line)) == [], line


def test_thousands_need_groups_of_three():
    allowed = report.allowed_numbers(["1,36 Mt, 48,5 MW, 1.200 siti, 1,200.5 kW e 1 000 ore."])
    for good in ("1,36", "1.36", "48,5", "1200", "1.200", "1 200", "1'200", "1200,5", "1.200,5", "1000"):
        assert report.check_numbers(good, allowed) == [], good
    for bad in ("136", "485", "12005"):
        assert report.check_numbers(bad, allowed), bad


@pytest.mark.parametrize("value", [
    "136 milioni di tonnellate", "12 tonnellate", "3 million tonnes", "4 tons", "1,36 Mt", "2500 t",
    "1,36 milioni di tonnellate di CO₂", "1,36 Mt CO₂",
])
def test_every_way_of_writing_emissions_needs_a_range(value):
    assert report.check_ranges(f"Il totale è {value}.")
    assert report.check_ranges(f"Il totale è {value}, con ampia forbice.")           # la parola non basta
    assert report.check_ranges(f"The total is {value}, within the range.")


@pytest.mark.parametrize("text", [
    "1,36 Mt CO₂ (forbice 0,73–2,18).", "Si va da 0,73 Mt a 2,18 Mt CO₂.", "From 0.73 to 2.18 million tonnes.",
    "Tra 0,73 e 2,18 Mt.", "Between 0.73 Mt CO₂ and 2.18 Mt CO₂.", "1,36 Mt, forbice 0,73 - 2,18.",
])
def test_a_range_is_two_numbers(text):
    assert report.check_ranges(text) == []


def test_same_numbers_with_and_without_comments(data):
    s, an = load(data)
    plain = report.build(s, an, "it")
    assisted, _ = report.apply_comments(plain, GOOD, "m", NOW)
    assert [x["fixed"] for x in plain["sections"]] == [x["fixed"] for x in assisted["sections"]]
    assert all(c["by"] is None for c in comments_of(plain).values())
    # i numeri dei testi fissi vengono dal riepilogo
    sintesi = plain["sections"][0]["fixed"][0]
    assert "1,13 Mt CO₂ (forbice 0,64–1,90 Mt)" in sintesi and "71 siti mappati" in sintesi
    assert "1.13 Mt CO₂ (range 0.64–1.90 Mt)" in report.build(s, an, "en")["sections"][0]["fixed"][0]


@pytest.mark.parametrize("regional", [True, False])
def test_limits_describe_the_grid_intensity_actually_used(data, regional):
    s, an = load(data)
    s = {**s, "carbon_intensity_regional": {"performed": regional}}
    for lang, word in (("it", "corretta per regione"), ("en", "adjusted by region")):
        limits = next(x for x in report.build(s, an, lang)["sections"] if x["id"] == "limiti")["fixed"]
        assert any(word in x for x in limits) is regional


def test_every_source_has_licence_and_read_date(data):
    s, an = load(data)
    fonti = next(x for x in report.build(s, an, "it")["sections"] if x["id"] == "fonti")["fixed"]
    assert len(fonti) == len(s["sources"]) and all("Licenza: " in f and "Letta il 20" in f for f in fonti)


# ---------- bozza e approvazione ----------

def test_draft_until_a_person_approves_this_content(data, monkeypatch):
    report.write("IT", data)
    rep = json.loads((data / "report_IT.json").read_text(encoding="utf-8"))
    assert rep["status"] == "bozza" and not report.is_public(rep)
    assert "BOZZA" in (data / "report_IT.md").read_text(encoding="utf-8")
    ok = report.approve(rep, "Revisore di prova")
    assert report.is_public(ok)
    changed = {**ok, "content_hash": "altro"}                 # contenuto rigenerato: l'approvazione non vale più
    assert not report.is_public(changed)
    edited = {**ok, "sections": [{**ok["sections"][0], "fixed": ["Testo cambiato a mano."]}, *ok["sections"][1:]]}
    assert not report.is_public(edited)                       # impronte copiate ma testo diverso: torna una bozza
    with pytest.raises(ValueError):
        report.approve(rep, "  ")

    monkeypatch.setattr(api_main, "DATA", data)
    monkeypatch.setattr(api_main, "AUTOLOAD", "")
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/it/report?lang=en")
        assert r.status_code == 200 and r.json()["public"] is False and r.headers["x-robots-tag"].startswith("noindex")
        assert c.get("/api/countries/it/report?lang=de").status_code == 422
        assert c.get("/report.html").status_code == 200
    assert report.main(["--country", "IT", "--data", str(data), "--approve", "Revisore di prova",
                        "--read", *codes(data)]) == 0
    with TestClient(api_main.app) as c:
        r = c.get("/api/countries/IT/report")
        assert r.json()["public"] is True and "x-robots-tag" not in r.headers


@pytest.fixture
def drafts(data, tmp_path):
    for name in ("summary_IT.json", "analysis_IT.json"):
        shutil.copy(data / name, tmp_path / name)
    report.write("IT", tmp_path)
    return tmp_path


def snapshot(d):
    return {p.name: p.read_bytes() for p in d.glob("report_IT*")}


def approval(d, read):
    return report.main(["--country", "IT", "--data", str(d), "--approve", "Persona di prova", *read])


def comment_on(d, lang, text):
    """Riscrive il commento di una bozza, come fa il server MCP."""
    rep = json.loads((d / report.file_name("IT", lang)).read_text(encoding="utf-8"))
    new, rejected = report.apply_comments(rep, {"limiti": text}, "m", NOW)
    assert rejected == {}
    report.save(new, d)


def test_the_draft_shows_the_code_of_its_text(drafts):
    for lang, code in zip(report.LANGS, codes(drafts), strict=True):
        rep = json.loads((drafts / report.file_name("IT", lang)).read_text(encoding="utf-8"))
        assert code == rep["content_hash"][:12] == report.read_code(rep["sections"])
        md = (drafts / report.file_name("IT", lang, "md")).read_text(encoding="utf-8")
        assert md.index(report.T[lang]["draft"]) < md.index(code)
    assert approval(drafts, ["--read", *codes(drafts)]) == 0
    assert codes_absent(drafts)


def codes_absent(d):
    return all(report.T[lang]["code"].split(":")[0] not in (d / report.file_name("IT", lang, "md")).read_text(encoding="utf-8")
               for lang in report.LANGS)


@pytest.mark.parametrize("read", [
    lambda it, en: [], lambda it, en: ["--read"], lambda it, en: ["--read", it], lambda it, en: ["--read", en, it],
    lambda it, en: ["--read", it, "0" * 12], lambda it, en: ["--read", "0" * 12, en],
    lambda it, en: ["--read", it[:11], en], lambda it, en: ["--read", it, en, en],
])
def test_approval_needs_both_codes(drafts, read, capsys):
    it, en = codes(drafts)
    before = snapshot(drafts)
    with pytest.raises(SystemExit) as e:
        approval(drafts, read(it, en))
    message = str(e.value) + "".join(capsys.readouterr())
    assert "Rileggile" in message and it not in message and en not in message
    assert snapshot(drafts) == before


@pytest.mark.parametrize("changed", ["it", "en"])
def test_approval_refuses_a_text_changed_after_reading(drafts, changed):
    read = codes(drafts)
    comment_on(drafts, changed, "Testo arrivato dopo la lettura.")
    before = snapshot(drafts)
    with pytest.raises(SystemExit):
        approval(drafts, ["--read", *read])
    assert snapshot(drafts) == before
    assert approval(drafts, ["--read", *codes(drafts)]) == 0


def test_approval_does_not_trust_the_saved_hash(drafts):
    read = codes(drafts)
    f = drafts / "report_IT.en.json"
    rep = json.loads(f.read_text(encoding="utf-8"))
    rep["sections"][0]["fixed"] = ["Testo cambiato a mano."]        # l'impronta salvata resta quella di prima
    f.write_text(json.dumps(rep), encoding="utf-8")
    before = snapshot(drafts)
    with pytest.raises(SystemExit):
        approval(drafts, ["--read", *read])
    assert snapshot(drafts) == before


def test_new_comments_put_an_approved_report_back_to_draft(drafts):
    assert approval(drafts, ["--read", *codes(drafts)]) == 0
    rep = json.loads((drafts / "report_IT.json").read_text(encoding="utf-8"))
    assert report.is_public(rep)
    new, _ = report.apply_comments(rep, {"limiti": "Testo nuovo."}, "m", NOW)
    assert new["status"] == "bozza" and new["approval"] is None and not report.is_public(new)


@pytest.fixture
def locks(monkeypatch):
    """Registra quale presa del blocco è attiva a ogni lettura e scrittura dei report (None: nessuna)."""
    real_lock, real_replace, real_read = paths.exclusive, paths.replace_text, Path.read_text
    seen, held = [], []

    @contextlib.contextmanager
    def lock(folder):
        with real_lock(folder):
            held.append(object())
            try:
                yield
            finally:
                held.pop()

    def note(kind, path):
        if path.name.startswith(("report_", "summary_")):
            seen.append((kind, path.name, held[-1] if held else None))

    def replace(path, text):
        note("w", path)
        real_replace(path, text)

    def read(path, *a, **k):
        note("r", path)
        return real_read(path, *a, **k)

    monkeypatch.setattr(paths, "exclusive", lock)
    monkeypatch.setattr(paths, "replace_text", replace)
    monkeypatch.setattr(Path, "read_text", read)
    return seen


def one_lock(seen):
    return bool(seen) and None not in {s[2] for s in seen} and len({s[2] for s in seen}) == 1


def test_writing_and_approving_hold_one_lock(drafts, locks):
    report.write("IT", drafts)
    assert one_lock(locks)
    read = codes(drafts)
    locks.clear()
    assert approval(drafts, ["--read", *read]) == 0
    assert one_lock(locks) and {s[0] for s in locks} == {"r", "w"}


def test_the_worker_archives_and_rewrites_under_one_lock(drafts, locks):
    from pipeline import worker
    assert approval(drafts, ["--read", *codes(drafts)]) == 0
    locks.clear()
    worker.write_draft("IT", drafts)
    assert one_lock(locks) and {s[0] for s in locks} == {"r", "w"}


@pytest.mark.parametrize(("lang", "line"), [
    ("it", "- Consumi dichiarati usati: 1."), ("en", "- Declared electricity use figures used: 1.")])
def test_the_report_says_that_a_declared_consumption_is_in_the_total(data, lang, line):
    s, an = load(data)[:2]
    numbers = next(x for x in report.build(s, an, lang)["sections"] if x["id"] == "numeri")["fixed"]
    assert line in numbers
    old = {k: v for k, v in s.items() if k != "declared_energy"}                     # dati di versioni precedenti
    assert not any("onsumi dichiarati" in x or "electricity use figures" in x
                   for x in next(x for x in report.build(old, an, lang)["sections"] if x["id"] == "numeri")["fixed"])


def test_every_share_in_the_breakdown_is_of_the_whole_country(data):
    """La stessa base della mappa: la quota di una regione comprende al denominatore anche la potenza non attribuita."""
    s, an = load(data)
    whole = an["total"]["tco2_y"]["central"]
    lom = next(g for g in an["by_region"] if g["key"] == "Lombardia")
    want, mapped = lom["tco2_y"]["central"] / whole, sum(g["tco2_y"]["central"] for g in an["by_operator"]) / whole
    assert s["unattributed_it_mw"] > 0 and mapped < 0.99
    for lang, base in (("it", "di tutto il paese"), ("en", "the whole country's")):
        lines = report.fixed_sections(s, an, lang)["ripartizione"]
        assert f"Lombardia {report.pct(want, lang)}, " in lines[0]
        assert lines[-1].startswith(("- Non attribuito", "- Not attributed")) and report.pct(1 - mapped, lang) in lines[-1]
        assert all(base in x for x in lines)          # nessuna percentuale senza dire di che cosa


def test_a_country_without_unattributed_power_has_no_such_line(data):
    s, an = load(data)
    an["total"]["tco2_y"]["central"] = sum(g["tco2_y"]["central"] for g in an["by_operator"])
    assert not any("Non attribuito" in x for x in report.fixed_sections(s, an, "it")["ripartizione"])


def test_the_first_sentence_is_about_the_country_and_says_how_much_is_on_the_map(data):
    """Il totale viene dalla potenza nazionale: attribuirlo ai soli siti mappati sarebbe falso."""
    s, an = load(data)
    rest = round(100 * (1 - report.mapped_part(an)))
    first = report.build(s, an, "it")["sections"][0]["fixed"][0]
    assert "dai data center in Italia sono" in first and f"Il {100 - rest}% è ripartito fra i 71 siti" in first
    assert f"il {rest}% non è attribuito ad alcun sito" in first and "consumata dai 71" not in first
    idle = {**s, "service": {"not_in_service": ["w1", "w2"]}}
    assert "69 dei 71 siti" in report.build(idle, an, "it")["sections"][0]["fixed"][0]
    assert "69 of the 71 sites" in report.build(idle, an, "en")["sections"][0]["fixed"][0]
    both = {**idle, "verification": {"performed": True, "by_status": {"smentito": 1}}}      # forse lo stesso sito
    assert "una parte dei 71 siti" in report.build(both, an, "it")["sections"][0]["fixed"][0]
    plain = {**s, "national_it_mw_reference": None}                                       # qui il totale è dei siti
    assert "consumata dai 71 data center mappati" in report.build(plain, an, "it")["sections"][0]["fixed"][0]


def test_the_satellite_outcomes_use_the_words_of_the_map(data):
    s, an = load(data)
    done = {**s, "verification": {"performed": True, "by_status": dict.fromkeys(report.STATUS["it"], 3)}}
    for lang in report.LANGS:
        texts = json.loads((Path("web/i18n") / f"{lang}.json").read_text(encoding="utf-8"))
        assert report.STATUS[lang] == {k: texts[f"legend.status.{k}"] for k in report.STATUS[lang]}
        lines = next(x for x in report.build(done, an, lang)["sections"] if x["id"] == "verifica")["fixed"]
        assert not any(w in " ".join(lines) for w in ("coerente", "smentito", "non verificabile"))


def test_titles_name_the_country_in_both_languages(data):
    s, an = load(data)
    assert report.build(s, an, "it")["title"].endswith(": Italia") and report.build(s, an, "en")["title"].endswith(": Italy")
    assert report.build({**s, "country": "XX"}, an, "it")["title"].endswith(": XX")
    from pipeline import national
    row = national.load()["IT"]
    assert "installed, 2025" in national.source(row)["name_en"] and "installata, 2025" in national.source(row)["name"]


def test_named_operators_and_regions_carry_their_range(data):
    s, an = load(data)
    for lang, word in (("it", "forbice"), ("en", "range")):
        regions, operators = report.fixed_sections(s, an, lang)["ripartizione"][:2]
        assert regions.count(word) == 3 and operators.count(word) == 3
        assert report.check_ranges(regions) == [] and report.check_ranges(operators) == []


def answers(*given):
    it = iter(given)
    return lambda _question: next(it)


def test_the_guided_approval_asks_for_codes_name_and_consent(drafts, capsys):
    d, (it, en) = drafts, codes(drafts)
    before = (d / "report_IT.json").read_bytes()
    shown = []
    for given in (("x", "x", "x"), (it, "x", "x", "x"), (it, en, " "), (it, en, "Persona di prova", "no")):
        with pytest.raises(SystemExit, match="non approvato"):
            report.approve_guided("IT", d, answers(*given), shown.append)
    assert (d / "report_IT.json").read_bytes() == before
    assert [f.name for f in shown[0]] == ["report_IT.md", "report_IT.en.md"]
    assert it not in capsys.readouterr().out                       # il codice si legge solo nella bozza
    report.approve_guided("IT", d, answers("sbagliato", it + ".", en.upper(), "Persona di prova", "Sì"), shown.append)
    for lang in report.LANGS:
        rep = json.loads((d / report.file_name("IT", lang)).read_text(encoding="utf-8"))
        assert report.is_public(rep) and rep["approval"]["who"] == "Persona di prova"
    assert report.approve_guided("IT", d, answers(), shown.append)      # già approvato: nessuna domanda


def test_the_guided_approval_needs_a_person_at_a_terminal(drafts, monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False, raising=False)
    with pytest.raises(SystemExit, match="Terminale"):
        report.main(["--country", "IT", "--data", str(drafts), "--guided"])
