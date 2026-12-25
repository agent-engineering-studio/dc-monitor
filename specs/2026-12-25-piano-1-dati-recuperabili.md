# Dati recuperabili: piano della pull request 1

> Nota del 25 dicembre 2026: gestori e aperture sono poi entrati con la #132, in `pipeline/cited.py` e `calibration_sites.csv`. `site_facts.py` e `site_facts.csv`, nominati sotto, non esistono.

> **Per chi esegue:** SUB-SKILL RICHIESTA: superpowers:subagent-driven-development oppure superpowers:executing-plans. I passi usano caselle `- [ ]`.

**Obiettivo:** portare nei dati pubblicati ciò che è già pubblico: gestori, aperture, potenze e consumi citati, aria al suolo in Lombardia, registro delle ricerche.

**Architettura:** ogni fonte ha un CSV in `data_reference/` e funzioni pure che lo leggono; `pipeline/run.py` attacca i campi ai siti senza toccare la stima. Solo `pipeline/air_stations.py` usa la rete, in una funzione separata.

**Tecnologie:** Python 3.13, `requests`, `csv`, pytest.

**Issue:** #126

**Documento:** `specs/2026-12-25-dati-aperti-lacune-manifesto.md`

I piani delle parti 2 (Lacune), 3 (Manifesto) e 4 (Excel) si scrivono quando la parte 1 è unita: dipendono dai campi qui sotto e da ciò che la ricerca trova.

## Vincoli globali

- Ramo nuovo da `origin/main`, in un worktree. Una issue, una pull request; il merge spetta a una persona.
- Test senza rete. Righe fino a 140 caratteri, `ruff` pulito. Commenti in italiano.
- Testi mostrati: campo italiano e gemello `_en`. Documenti in `docs/` e `docs/en/` insieme. Niente tabelle.
- Nessun valore senza `source_url` https, `quote` alla lettera e `read_at`.
- L'aria al suolo è l'aria della zona, mai l'emissione di un sito. «Non trovato» non diventa «non esiste».
- Fonti con `source_kind=elenco` (Baxtel, datacentermap) non si importano.

## Punti da sorvegliare

- Servizio ARPA lento o in errore: la pipeline finisce e il campo manca (compito 4).
- Valori ARPA `-9999` con stato `NA`: non entrano nella media (compito 4).
- Riga CSV per un sito non più in OSM: finisce in `unmatched`, non ferma nulla (compiti 1 e 2).
- OSM aggiunge un gestore dopo di noi: vince OSM e il citato sparisce (compito 1).
- Consumo di un anno parziale o futuro: escluso con il motivo (compito 2).

---

### Compito 1: gestore e data di apertura citati

**File:** creare `pipeline/site_facts.py`, `data_reference/site_facts.csv`, `tests/test_cited_facts.py`.

**Interfacce, produce:**
- `parse(text: str) -> list[dict]`; colonne `osm_id, field, value, source_url, source_title, quote, read_at`.
- `attach(features: list[dict], rows: list[dict]) -> list[dict]`: scrive `operator_cited` e `opening_cited` nelle proprietà, ciascuno `{"value", "source_url", "source_title", "quote", "read_at"}`; restituisce le righe senza sito.

- [ ] Scrivere i test:

```python
def f(i, operator=""): return {"properties": {"id": i, "operator": operator}}
def r(**kw): return {"osm_id": "w1", "field": "operator", "value": "Eni", "source_url": "https://e.org/x",
                     "source_title": "t", "quote": "q", "read_at": "2026-12-25", **kw}

def test_a_cited_operator_does_not_replace_osm():
    a, b = f("w1"), f("w2", "TIM")
    left = site_facts.attach([a, b], [r(), r(osm_id="w2"), r(osm_id="w9")])
    assert a["properties"]["operator"] == "" and a["properties"]["operator_cited"]["value"] == "Eni"
    assert "operator_cited" not in b["properties"]
    assert [x["osm_id"] for x in left] == ["w9"]

@pytest.mark.parametrize("bad", [{"field": "it_mw"}, {"source_url": "http://e.org"}, {"quote": ""}, {"value": ""},
                                 {"field": "opening", "value": "2022"}])
def test_a_row_without_source_or_with_a_wrong_field_is_refused(bad):
    with pytest.raises(ValueError):
        site_facts.attach([f("w1")], [r(**bad)])

def test_the_repository_file_names_eni_at_ferrera():
    rows = site_facts.parse(FILE.read_text(encoding="utf-8"))
    assert any(x["osm_id"] == "w1361440709" and x["field"] == "operator" and x["value"] == "Eni" for x in rows)
```

- [ ] `python -m pytest tests/test_cited_facts.py -q`: fallisce, modulo assente.
- [ ] Scrivere il modulo. `opening` accetta solo `AAAA-MM`.
- [ ] Compilare il CSV rileggendo ogni fonte: Eni (`w1361440709`, comunicato del 29/10/2013), Vantage (`w1387957696`, Il Giorno 29/04/2025), aperture con `precision=esatta` di `calibration_sites.csv`, esclusi gli elenchi. Una fonte che non si apre o non contiene la frase non entra e si annota nella pull request.
- [ ] Test verdi, `ruff check .`, commit «Gestore e apertura dei siti da fonti citate».

### Compito 2: consumi dichiarati e potenze già citate

**File:** modificare `pipeline/declared.py`, `data_reference/declared_power.csv`; creare `data_reference/declared_energy.csv`, `tests/test_declared_energy.py`.

**Interfacce, produce:**
- `parse_energy(text: str) -> list[dict]`; colonne `osm_id, year, energy_mwh, pue, perimeter, source_url, source_title, quote, read_at, scope_check, scope_note, scope_note_en`.
- `energy_eligibility(row: dict, site_kind: str | None, scenario_date: str) -> str`: motivo o stringa vuota.
- `attach_energy(site_kinds: dict[str, str], rows: list[dict], scenario_date: str) -> tuple[dict, list[dict]]`: per sito, i campi della riga più `status` (`eligible` o `excluded`) e `reason`; poi le righe senza sito.

- [ ] Scrivere i test, con riga base valida per `w1`, edificio, anno 2024, scenario `2025-12-31`:

```python
@pytest.mark.parametrize("changes, kind, reason", [
    ({}, "building", ""), ({"year": 2025}, "building", ""),
    ({"year": 2023}, "building", "anno_troppo_vecchio"), ({"year": 2026}, "building", "anno_successivo"),
    ({"energy_mwh": None}, "building", "valore_non_valido"), ({"source_url": "http://x.org"}, "building", "fonte_non_valida"),
    ({"perimeter": "campus"}, "building", "perimetro_diverso"), ({"perimeter": ""}, "building", "perimetro_non_indicato"),
    ({"pue": 0.9}, "building", "pue_non_valido"), ({"scope_check": ""}, "building", "applicabilita_non_verificata"),
    ({}, None, "sito_non_trovato")])
def test_energy_eligibility(changes, kind, reason):
    assert declared.energy_eligibility(erow(**changes), kind, "2025-12-31") == reason

def test_cineca_is_shown_but_not_eligible_until_a_person_checks_it():
    rows = declared.parse_energy(ENERGY_FILE.read_text(encoding="utf-8"))
    site, _ = declared.attach_energy({"n10648561696": "point"}, rows, "2025-12-31")
    d = site["n10648561696"]
    assert (d["energy_mwh"], d["pue"], d["status"], d["reason"]) == (17631.071, 1.4309, "excluded", "applicabilita_non_verificata")
```

- [ ] Verificare che falliscano, poi scrivere le funzioni riusando `_num`, `URL_RE` e `SITE_PERIMETER`.
- [ ] Riga CINECA Casalecchio su `n10648561696`, `scope_check` vuoto, nota: il punto si chiama Leonardo ma sta a Casalecchio e il dato esclude la sala F. Il Tecnopolo non si collega ad alcun sito: la botte C2 non risulta in `w149066780`.
- [ ] In `declared_power.csv` aggiungere, rileggendo le fonti: `w524879451` 19, `w86005985` 3,2, `w79191279` 12, `w1269297685` e `w1269297686` 30 (campus, a regime), `w1274052719` 1. `reference_date` e `scope_check` restano vuoti se la fonte non li sostiene; se non dice «IT», `power_kind=elettrica`.
- [ ] Test che blocca un effetto involontario: con il file del repository, `attach` non dà `used` né `cap` ad alcuno dei sei siti. Se una fonte riletta rende idoneo un sito, fermarsi e chiedere al maintainer.
- [ ] Test verdi, commit «Consumi dichiarati e potenze già citate».

### Compito 3: registro delle ricerche

**File:** creare `pipeline/searches.py`, `data_reference/source_searches.csv`, `tests/test_searches.py`.

**Interfacce, produce:** `DATA = ("power", "energy", "operator", "generators", "size", "opening", "ground_air", "list")`; `STATUSES = ("pubblico_non_riusabile", "non_trovato")`; `load(text: str, country: str) -> list[dict]` con `scope, datum, status, url, checked_at, note, note_en`; `ValueError` con il numero di riga se dato, stato, data, indirizzo o una delle due note non sono validi.

- [ ] Scrivere i test: riga valida letta; riga di un altro paese esclusa; una riga rifiutata per ciascun campo non valido; nessuna nota del file del repository contiene «non esiste» o «does not exist».
- [ ] Verificare che falliscano, scrivere il modulo.
- [ ] Prime righe, `scope=*`: `list` non trovato; `energy` pubblico non riusabile (banca dati europea, solo aggregati); `generators` non trovato come elenco nazionale.
- [ ] Test verdi, commit «Registro delle ricerche».

### Compito 4: aria al suolo

**File:** creare `pipeline/air_stations.py`, `tests/test_air_stations.py`, `tests/fixtures/arpa_lombardia_no2_2026-12-25.json`; modificare `pipeline/config.py`.

**Interfacce, produce:**
- `AIR_STATIONS = {"max_km": 10.0, "min_valid": 0.75, "stations": "ib47-atvt", "values": "g2hp-ar79"}`, commentato, e `SOURCES["air_stations"]` (CC0 1.0, ARPA Lombardia).
- `nearest(lon: float, lat: float, stations: list[dict], max_km: float) -> dict | None`.
- `annual_mean(rows: list[dict], year: int, min_valid: float) -> dict | None`: `{"no2_ug_m3", "hours"}`, solo stato `VA`.
- `fetch(year: int, get=requests.get) -> tuple[list[dict], dict[str, list[dict]]]`: stazioni NO₂ senza `datastop`; medie raggruppate per `idsensore, stato` (`n`, `media`) chieste al servizio.
- `attach(features: list[dict], stations, means, year: int) -> int`: scrive `air_station: {"name", "municipality", "distance_km", "year", "no2_ug_m3", "hours", "url"}` e restituisce quanti siti ce l'hanno.

- [ ] Registrare la risposta reale nella fixture: anagrafica delle stazioni entro 15 km da Ferrera e medie 2025 del sensore 9993.
- [ ] Scrivere i test:

```python
def test_ferrera_has_its_station():
    s = air_stations.nearest(8.860874, 45.09925, STATIONS, 10.0)
    assert s["name"] == "Ferrera Erbognone ENI" and s["distance_km"] == pytest.approx(1.9, abs=0.1)
def test_nothing_beyond_the_limit():
    assert air_stations.nearest(12.49, 41.89, STATIONS, 10.0) is None
def test_only_valid_hours_count():
    m = air_stations.annual_mean(MEANS["9993"], 2025, 0.75)
    assert m == {"no2_ug_m3": 14.4, "hours": 8632}
def test_too_few_hours_give_no_mean():
    assert air_stations.annual_mean([{"stato": "VA", "n": "4000", "media": "20"}], 2025, 0.75) is None
```

- [ ] Verificare che falliscano, scrivere il modulo (distanza dell'emisenoverso, timeout 60 s, stazione senza media ammessa con `no2_ug_m3: None`).
- [ ] Test verdi, commit «Centraline NO2 di ARPA Lombardia».

### Compito 5: dentro la pipeline

**File:** modificare `pipeline/run.py`, `tests/test_pipeline.py`, `docs/riferimenti/calcolo.md`, `docs/dati/index.md`, `docs/dati/file.md`, `LICENZA_DATI.md`, le gemelle inglesi, `CLAUDE.md`.

**Interfacce, usa** quanto prodotto dai compiti 1-4. **Produce** nelle proprietà `operator_cited`, `opening_cited`, `declared_energy`, `air_station`; in `summary` `source_searches`, `air_stations: {"performed", "year", "sites"}`, `cited_facts: {"rows", "unmatched"}`. Le parti 2 e 4 leggono questi nomi.

- [ ] Test in `test_pipeline.py`: con il dump sintetico i siti hanno `it_mw`, `mwh_y` e `tco2_y` identici con e senza i nuovi CSV; `summary["source_searches"]` c'è; con `overpass_json` la rete non si usa e `air_stations == {"performed": False}`; se `air_stations.fetch` solleva `requests.RequestException` l'esecuzione finisce con `performed: False`.
- [ ] Verificare che falliscano, poi collegare i moduli dopo la stima e prima dell'analisi. Fonte ARPA in `sources` solo se usata.
- [ ] Aggiornare i documenti nelle due lingue: colonne dei CSV, soglie di `AIR_STATIONS`, fonte e licenza ARPA, campi nuovi.
- [ ] `python -m pytest -q` e `ruff check .` puliti; `pipeline.publish --check pages/data` accetta ancora l'istantanea attuale. Commit «Dati citati e aria al suolo nei file dei siti».

### Compito 6: ricerca delle pubblicazioni obbligatorie

**File:** modificare i CSV dei compiti 1-3.

- [ ] Per ogni gestore, dal sito con stima più alta, cercare sul suo sito la sezione dell'articolo 16 (termini: «131/2024», «2023/1791», «EED», «potenza installata», «PUE»). Partire da Data4, Stack, Aruba, Equinix, Noovle/TIM, Microsoft, Vantage, Retelit, Unipol, Lepida, Università di Pisa.
- [ ] Ogni ricerca diventa una riga del registro, con l'indirizzo della pagina letta. Una pagina che rifiuta la lettura automatica non è «non trovato»: non si registra e si elenca nella pull request per un controllo a mano.
- [ ] I valori trovati entrano nei CSV con `scope_check` vuoto. Commit «Ricerca delle pubblicazioni dei gestori».
- [ ] **Punto di decisione del maintainer:** mostrare i valori trovati e chiedere quali sono verificati. Se nessun consumo è idoneo, il compito 7 non si fa.

### Compito 7, solo se c'è un consumo idoneo: il consumo entra nella stima

**File:** modificare `pipeline/config.py`, `estimate.py`, `analysis.py`, `zone.py`, `web/sums.js`, `docs/riferimenti/calcolo.md` e gemella; test in `tests/test_declared_energy.py` e `tests/test_zone.py`.

**Interfacce:** `DECLARED["energy_range"] = 0.10`; `estimate.declared_energy_range(mwh: float) -> Range`; `estimate(..., energy: dict[str, float] | None = None)`.

- [ ] Test: un sito con 1.000 MWh idonei ha `mwh_y` 900/1000/1100 e `tco2_y` coerente con la sua intensità; `it_mw`, `confidence` e gli altri siti non cambiano; il totale è la somma dell'energia usata; la forbice di una zona in Python e in `sums.js` coincide.
- [ ] Verificare che falliscano, implementare, documentare l'ipotesi, test verdi, commit «Consumo dichiarato al posto di quello stimato».

### Chiusura

- [ ] Rilettura del diff completo con l'agente `revisore`, correzioni, pull request che cita la issue.
- [ ] Dopo il merge: ricalcolo dell'Italia e pull request di soli dati con `make site-pr`. Poi si scrive il piano della parte 2.
