"""Ipotesi del modello di stima. Ogni valore qui dentro è una SCELTA DICHIARATA,
non un dato misurato: va sostituito con valori reali dove l'operatore li pubblica.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Range:
    """Forbice di incertezza: basso / centrale / alto."""

    low: float
    central: float
    high: float

    def scale(self, k: float) -> Range:
        return Range(self.low * k, self.central * k, self.high * k)

    def round(self, n: int = 3) -> dict:
        return {"low": round(self.low, n), "central": round(self.central, n), "high": round(self.high, n)}


@dataclass(frozen=True)
class Assumptions:
    # kW di potenza IT per m² di superficie lorda di pavimento (impronta × piani).
    density_kw_m2: Range = field(default_factory=lambda: Range(0.3, 0.8, 1.5))
    # Piani da assumere quando OSM non riporta building:levels.
    default_levels: float = 1.0
    # Quota di un campus (terreno) coperta da edifici, usata solo se i singoli edifici non sono mappati.
    campus_coverage: float = 0.30
    # Potenza IT (MW) per i siti mappati come semplice punto, senza geometria.
    point_mw: Range = field(default_factory=lambda: Range(0.1, 0.5, 2.0))
    # Carico IT medio / potenza IT nominale installata. Fino a dicembre 2026 era 0,4 / 0,6 / 0,8 (issue #163). Valori scelti
    # vicino ai rapporti che calcoliamo da dati dichiarati: 0,36 colocation francese (Arcep), 0,52 Italia nel periodo 2025
    # (cruscotto della Commissione europea), 0,72 CINECA. Fonti, conti e limiti in docs/riferimenti/calcolo.md.
    load_factor: Range = field(default_factory=lambda: Range(0.35, 0.5, 0.7))
    # Power Usage Effectiveness: energia totale del sito / energia IT.
    pue: Range = field(default_factory=lambda: Range(1.2, 1.5, 1.8))

    def to_dict(self) -> dict:
        return asdict(self)


HOURS_PER_YEAR = 8760

# Potenze IT dichiarate dagli operatori (issue #5), in data_reference/declared_power.csv.
DECLARED = {
    # Data di riferimento dello scenario: quella del totale nazionale di calibrazione (609 MW installati
    # a fine 2025). Un dato dichiarato vale solo se descrive la potenza installata a questa data.
    "reference_date": "2025-12-31",
    # Un dato riferito a più di un anno prima della data dello scenario non descrive più il sito.
    "max_age_days": 366,
    # Forbice attorno a una potenza dichiarata idonea: ±10%, per arrotondamenti e differenze di
    # definizione fra operatori (per esempio potenza IT nominale o utilizzabile).
    "range": 0.10,
    # Forbice attorno a un consumo annuo dichiarato idoneo (issue #126): ±10%, per la distanza fra l'anno del dato e
    # quello dello scenario e per piccole differenze di perimetro.
    "energy_range": 0.10,
}

# Aria al suolo (issue #126): la centralina NO2 di ARPA Lombardia più vicina a ogni sito. È l'aria della zona, non
# l'emissione del sito, e non entra nella stima.
AIR_STATIONS = {
    # Oltre questa distanza una centralina non dice più nulla sull'aria attorno al sito. È una scelta: 10 km è la scala
    # della cella Sentinel-5P usata per l'aria della zona (circa 11 × 8 km).
    "max_km": 10.0,
    # Quota minima di ore valide nell'anno per pubblicare la media: sotto, la stagione che manca può spostarla.
    "min_valid": 0.75,
    "service": "https://www.dati.lombardia.it",
    "stations": "ib47-atvt",      # anagrafica delle stazioni
    "values": "g2hp-ar79",        # misure orarie dal 2018
}

# Livello visivo NO2 sulla mappa (issue #7), immagini mensili scritte dalla pipeline (pipeline/no2_layer.py).
NO2_LAYER = {
    # Scala di colore fissa, in mol/m² di colonna troposferica: la stessa per tutti i mesi, così due mesi si
    # confrontano a occhio. 2·10⁻⁴ copre il valore più alto osservato attorno a Noviglio d'inverno (1,9·10⁻⁴, issue
    # #3). Colori cividis rovesciati: chiaro per i valori bassi, scuro per gli alti; leggibile con le principali
    # forme di daltonismo e distinto dai verdi e dai rossi dei cerchi.
    "stops": ((0.0, "#fee838"), (4e-5, "#c9b86b"), (8e-5, "#8f8a73"), (1.2e-4, "#5f6070"), (1.6e-4, "#33406c"),
              (2e-4, "#00224e")),
    # Opacità del pixel: min_alpha (0-255) fino a alpha_from, poi cresce fino alla piena opacità da alpha_full_at in su.
    # Il livello è sempre acceso (issue #113): sotto 30 µmol/m², l'aria di gran parte del paese, la mappa resta pulita e
    # risaltano le zone più cariche. È una scelta di resa, non una soglia sulla qualità dell'aria.
    "min_alpha": 0,
    "alpha_from": 3e-5,
    "alpha_full_at": 1.2e-4,
    "res_deg": 0.05,        # lato del pixel in gradi: circa 5 km, vicino alla risoluzione TROPOMI (3,5 × 5,5 km)
    "min_qa": 75,           # qualità minima del pixel, come nella verifica
    "min_orbits": 3,        # orbite valide minime nel mese: sotto, il pixel resta trasparente
    "months": 12,           # mesi interi scritti a ogni esecuzione con le credenziali
    "pad_deg": 0.3,         # margine attorno ai confini del paese
}

# Ripartizione della potenza nazionale fra i siti mappati (Fase A del piano del 22/12/2026).
CALIBRATION = {
    # Massimi documentati (issue #103): un dato limita la stima solo se la fonte lo dà come massimo di potenza IT
    # (bound_kind = superiore), una persona ha verificato perimetro e configurazione (scope_check = verificato) e il
    # valore è di uno di questi tipi. Un obiettivo di progetto non limita mai, nemmeno se è l'unico dato pubblico.
    # La parte oltre il massimo non si ridistribuisce sugli altri siti: resta «non attribuita», perché nessun dato
    # dice dove sia. Il totale nazionale non cambia.
    # Ipotesi (issue #197): il massimo è il valore alto della forbice, e valori basso e centrale scendono in proporzione.
    "cap_value_types": ("a_regime", "autorizzata"),
    # Potenza elettrica totale (issue #195): quella IT ne è una parte, quindi non può superarla. Vale anche se installata
    # e anche come valore puntuale, sempre dopo la verifica di una persona. Non si converte in potenza IT con un PUE.
    "electric_cap_value_types": ("installata", "a_regime", "autorizzata"),
    # Fattore massimo di calibrazione per sito: None = nessun limite. Con k nazionale circa 3,4 (Italia, 609 MW) un
    # limite per esempio a 1,5 lascerebbe circa metà della potenza nazionale non attribuita a siti mappati.
    # Non c'è ancora un dato che giustifichi un valore: resta spento finché non lo si sceglie e documenta.
    "max_site_factor": None,
}

# Scenari di sensibilità (issue #103): «che cosa cambierebbe se questo sito avesse al centro questa potenza?».
# Sono ipotesi nostre, separate dalla stima principale, che non le legge mai. Cambiare un valore richiede una nuova
# `version`. `source_url` è la fonte da cui nasce l'ipotesi: non dice che il valore sia un massimo.
SCENARIOS = {
    "IT": ({
        "id": "noviglio-48", "version": 1, "osm_id": "w945724439", "it_mw": 48.0,
        "name": "Sensibilità: ipotesi di 48 MW", "name_en": "Sensitivity: 48 MW assumption",
        "reason": "Compass ha annunciato nel 2022 un obiettivo di 48 MW o più. Qui si suppone che il sito valga proprio "
                  "48 MW: è un'ipotesi di dc-monitor, non un massimo dell'operatore né una misura.",
        "reason_en": "In 2022 Compass announced a target of 48 MW or more. Here the site is assumed to be exactly 48 MW: "
                     "this is a dc-monitor assumption, not an operator maximum nor a measurement.",
        "source_url": "https://www.compassdatacenters.com/it/news/milan/",
    },),
}

# Riquadro (ovest, sud, est, nord) del territorio stimato, per i paesi con parti lontane su un'altra rete elettrica (issue #158).
# Francia: metropolitana con la Corsica. I siti fuori non entrano nella stima, perché l'intensità nazionale non è la loro:
# il riepilogo dice quanti sono. Il riquadro tocca i paesi vicini, ma i siti letti sono già solo quelli del paese.
MAINLAND = {"FR": (-5.5, 41.2, 9.8, 51.3)}

# Modalità personale (issue #73): intensità oraria per zona di mercato da ENTSO-E, solo in locale, mai pubblicata.
ZONAL = {
    "api_url": "https://web-api.tp.entsoe.eu/api",
    # Fattori di emissione per fonte, g CO2 per kWh di produzione lorda, anno 2024: ISPRA (2026), Rapporti 430/2026,
    # tabella 1.8 («Riproduzione autorizzata citando la fonte»). Abbinamento ai tipi di produzione ENTSO-E (psrType):
    # B02, B05 carbone → «Solidi» 862,4; B03 → «Prodotti petroliferi» 497,2 (vedi sotto); B04 gas naturale 370,6; B06, B07 prodotti
    # petroliferi 497,2; B01 biomassa → «Rifiuti e bioenergie» 188,8; B17 rifiuti → «Rifiuti non rinnovabili» 1592,5
    # (scelta prudente: parte dei rifiuti è rinnovabile, quindi è una sovrastima); B20 altro → «Totale termoelettrico»
    # 370,7. Le altre fonti (idro, solare, eolico, geotermico, nucleare, accumuli) contano 0 emissioni dirette:
    # il geotermico ha emissioni proprie, escluse anche da ISPRA dal totale termoelettrico.
    # B03 «Fossil Coal-derived gas»: nei dati ENTSO-E 2025 per l'Italia è quasi tutto in Sardegna (4,04 TWh su 4,18),
    # cioè il gas di sintesi della gassificazione di Sarroch. ISPRA (tabella 1.1) mette il «gas di sintesi da processi di
    # gassificazione» fra i prodotti petroliferi, non fra i «gas derivati» (altoforno, cokeria, acciaieria, 1326,8).
    # Con 1326,8 la Sardegna risultava 686 g/kWh contro i 429 di ISPRA per la produzione 2024; con 497,2, 394.
    "factors_g_kwh": {"B01": 188.8, "B02": 862.4, "B03": 497.2, "B04": 370.6, "B05": 862.4, "B06": 497.2,
                      "B07": 497.2, "B08": 862.4, "B17": 1592.5, "B20": 370.7},
    "factors_year": 2024,
    # Anno solare osservato: l'ultimo intero. L'API dà al massimo un anno per richiesta di produzione per tipo.
    "year": None,
}

# Generazione in loco (issue #6). Un generatore o un impianto OSM viene associato al data center
# che lo contiene oppure, se è fuori, al sito il cui perimetro è più vicino entro questa distanza.
ONSITE_MAX_DISTANCE_M = 300.0
# Valori di generator:source / plant:source che indicano combustione, cioè emissioni dirette in loco.
COMBUSTION_SOURCES = frozenset({"gas", "diesel", "oil", "gasoline", "biogas", "biomass", "coal", "waste"})
# Un impianto (power=plant) con potenza dichiarata in OSM sopra questa soglia è una centrale che
# alimenta la rete, non generazione al servizio del data center, anche se gli è accanto.
# Caso osservato il 13/12/2026: la centrale a gas Enipower di Ferrera Erbognone (1030 MW).
GRID_PLANT_MIN_MW = 100.0
# Fonti che non emettono in loco.
RENEWABLE_SOURCES = frozenset({"solar", "wind", "hydro"})

# La potenza IT installata per paese, usata per la calibrazione, sta in data_reference/national_it_mw.csv
# con fonte e tipo di valore (issue #9): vedi pipeline/national.py.

# Esecuzione su più paesi (issue #9).
RUN_ALL = {
    # Pausa fra un paese e l'altro quando si legge Overpass dal vivo: le istanze pubbliche sono pensate per
    # uso leggero. Con gli estratti osmium non serve.
    "pause_s": 60.0,
    # Paesi con reti non interconnesse o con intensità molto diverse fra zone: una media nazionale sarebbe un
    # valore inventato. Si saltano con un messaggio finché la issue #14 non porta l'intensità per zona.
    "multi_zone": ("US", "CA", "AU", "BR", "CN", "IN", "RU"),
}

# Aggiornamento della verifica satellitare (issue #56).
VERIFY_UPDATE = {
    # Inizio del periodo osservato nelle esecuzioni pianificate: Sentinel-2 L2A copre l'Europa da allora con
    # continuità, Sentinel-5P NO2 dal maggio 2018.
    "from": "2018-07-01",
    # Mesi recenti da rileggere a ogni esecuzione anche se già chiesti: il mese in corso è incompleto e il
    # servizio può aggiungere osservazioni ai mesi appena chiusi (Sentinel-5P OFFL arriva con alcuni giorni
    # di ritardo). Tre e non due: l'esecuzione mensile del giorno 1 legge il mese appena chiuso quando i suoi ultimi
    # giorni possono mancare, e deve poterlo rileggere il mese dopo. Scelta dichiarata, non misurata.
    "refresh_months": 3,
    # Dimensione massima di un pacchetto dei risultati scaricato: oltre, si rifiuta senza leggerlo.
    "bundle_max_bytes": 50_000_000,
}

# Criticità sulla mappa (issue #82): segnali per sito, letti da chi deve decidere dove guardare. Non cambiano la stima.
CRITICALITY = {
    # Ordine di priorità: il primo segnale presente colora il sito nella lettura «Criticità».
    "order": ("sottostimato", "smentito", "combustione", "aria", "cieco"),
    # Aria già carica: media degli ultimi `air_months` mesi interi di NO2 troposferico Sentinel-5P nella cella di
    # `air_cell_deg` gradi che contiene il sito (circa 11 × 8 km, due pixel TROPOMI per lato); i siti della stessa
    # cella condividono la lettura, così la prima esecuzione resta sotto la mezz'ora. Ipotesi da tarare, non una norma:
    # le serie lette il 23/12/2026 danno 80-125 µmol/m² attorno ai siti dell'area milanese; 70 separa la pianura
    # padana e le grandi città dalle aree meno cariche. È contesto ambientale: non è l'NO2 prodotto dal sito.
    # Prima esecuzione sull'Italia (23/12/2026, 67 siti): da 18 a 116 µmol/m², mediana 77; a 70 si accendeva metà
    # dei siti. 100 tiene il terzo più carico, il nucleo dell'area milanese.
    "air_loaded_mol_m2": 1e-4,
    "air_months": 12,
    "air_cell_deg": 0.1,
    # Mesi validi minimi per dare un valore: con meno, il segnale non si calcola.
    "air_min_months": 6,
    # Punto cieco: sito che Sentinel-2 non può controllare. Un punto lo è sempre, perché la sua dimensione non si
    # conosce (riceve la potenza ipotizzata uguale per tutti); un'impronta piccola solo se la potenza IT stimata
    # centrale arriva a questo valore. Scelta dichiarata: 5 MW è la taglia di un data center di colocation medio.
    "blind_min_mw": 5.0,
}

# Esecuzione pianificata (issue #10): una volta al mese, perché i dati di base cambiano lentamente.
SCHEDULE = {"day": 1, "hour_utc": 3}

# Worker con coda dei lavori (issue #89). Sono scelte operative, non misure.
WORKER = {
    # Secondi di attesa fra un controllo della coda e il successivo quando non c'è nulla da fare.
    "poll_s": 30,
    # Tentativi massimi per un lavoro. Contano anche quelli interrotti bruscamente (processo ucciso, macchina
    # spenta); un arresto ordinato con SIGTERM no.
    "max_attempts": 5,
    # Ore di attesa dopo ciascun tentativo fallito: crescente e fino a due giorni, perché un guasto di Overpass
    # può durare un giorno intero.
    "retry_wait_h": (1, 6, 24, 48),
    # Mese e giorno da cui partono i lavori annuali: Ember e ISPRA pubblicano l'edizione dell'anno prima entro l'estate.
    "annual_month": 10,
    "annual_day": 1,
}

# Anno dei fattori ISPRA regionali in data_reference/regional_ci_IT.csv (issue #14): va aggiornato insieme al file.
REGIONAL_CI = {"year": 2024}

# Riferimento mondiale per il controllo dall'alto (issue #9): IEA, Energy and AI (aprile 2025), stima del
# consumo elettrico dei data center nel 2024. Licenza CC BY 4.0. Il valore del 2025 (485 TWh) citato nella
# issue non compare nelle pagine lette il 16/12/2026: si usa il 2024 e si dichiara la differenza di anno.
WORLD_REFERENCE = {
    "twh": 415.0, "year": 2024, "kind": "stima",
    "source": "IEA (2025), Energy and AI, Executive summary", "license": "CC BY 4.0",
    "url": "https://www.iea.org/reports/energy-and-ai/executive-summary", "read_at": "2026-12-16",
    "quote": "Data centres accounted for around 1.5% of the world's electricity consumption in 2024, or 415 terawatt-hours (TWh).",
}

# Luogo di ogni sito, dai confini amministrativi di OpenStreetMap (issue #113). Livelli di admin_level: vedi
# https://wiki.openstreetmap.org/wiki/Tag:boundary%3Dadministrative. Quelli predefiniti valgono per Italia, Francia,
# Spagna e Germania; un paese diverso si aggiunge con il suo codice, per esempio "XX": {"municipality": 7}.
PLACES = {
    "levels": {"default": {"region": 4, "province": 6, "municipality": 8}},
    # Codice ufficiale dell'ente, il primo che c'è: ISO per regioni e province, poi i registri nazionali.
    "code_tags": ("ISO3166-2", "ref:ISTAT", "ref:INSEE", "de:amtlicher_gemeindeschluessel", "ine:municipio", "ref"),
    "batch": 80,           # siti per richiesta a Overpass: 80 siti, prova del 25/12/2026, 4,5 secondi e 2 MB
}

# Il costruito attorno ai siti che Sentinel-2 non può controllare (issue #183), da due mappe Copernicus a 10 m già pronte.
# Sono informazioni a parte: non cambiano lo stato di verifica né la stima.
BUILT = {
    # Raggio attorno al punto, o al centro di un'impronta piccola: è una scelta. 50 m è la distanza entro cui un punto
    # messo sull'ingresso o sul centro del lotto cade di solito accanto al suo edificio.
    "radius_m": 50.0,
    # La mappa delle altezze copre solo alcune città. Se attorno al sito non ha edifici, si guarda entro questo raggio: se
    # ne ha, la zona è coperta e il sito risulta senza edifici; se non ne ha, la zona vale come non coperta. È una scelta.
    "coverage_m": 1000.0,
    "res_deg": 0.0001,          # circa 10 m, il pixel delle due mappe
    "max_failures": 3,          # errori di fila oltre i quali il servizio si considera fermo
    "layers": {
        # Classe 90 = «Built-up». Comprende strade e parcheggi. Secondo il rapporto di validazione, in Europa il 55,3% dei
        # pixel «Built-up» è giusto (user's accuracy).
        "land_cover": {"collection": "byoc-828f6b20-8ffd-48f8-a1da-fefd271456db", "band": "LCM10", "year": 2020, "built_class": 90},
        # Altezza media degli edifici in metri. Il fornitore la segna «Not yet validated» (letto il 27/12/2026).
        "height": {"collection": "byoc-62887e25-816e-4f4e-be0e-5e0f5a6640c9", "band": "BBH", "year": 2021},
    },
}

# Scrittura del gestore mancante su OpenStreetMap (PR #186). Spenta senza token e discussione.
OSM_BOT = {
    "max_objects_per_run": 50,                   # ipotesi: pochi oggetti per giro, per poterli rileggere tutti
    "countries": ("IT",),                        # solo i paesi di cui parla la discussione con la comunità
}

# Immagini Sentinel-2 prima e dopo i lavori, nella scheda del sito (issue #185). Non cambiano la stima né la verifica.
VIEWS = {
    "half_m": 500.0,            # metà lato del riquadro: 1 km mostra il sito e i dintorni. È una scelta
    "px": 100,                  # pixel per lato: 10 m l'uno, il dettaglio vero di Sentinel-2, senza ingrandire
    "gain": 2.8,                # schiarisce i colori, uguale per le due immagini: è una scelta di resa
    # Sotto questa impronta il cambiamento non si distingue: provato il 27/12/2026 sui 13 siti con lavori visti dal satellite,
    # non si vede a 1081 e 1451 m², si vede da 1820 m² in su.
    "min_footprint_m2": 1500.0,
    "season": (5, 9),           # da maggio a settembre, per confrontare periodi simili dell'anno
    "min_clear": 0.98,          # quota minima del riquadro senza nubi, ombre o neve: è una scelta
    "max_failures": 3,          # errori di fila oltre i quali il servizio si considera fermo
    "max_bytes": 60_000,        # peso massimo di un'immagine: nella prova pesano da 24 a 28 KB
}

# Che cosa manca su OpenStreetMap (issue #183): proposte per chi mappa, mai lette dalla stima.
OSM_GAPS = {
    "nearby_m": 50.0,           # un edificio entro questa distanza dal punto è un candidato da controllare: è una scelta
    # Overpass misura la distanza dai muri: un punto al centro di un edificio largo 100 m non lo trova entro 5 m (osservato
    # il 27/12/2026). Si chiede quindi un raggio più largo e si filtra qui, con la geometria.
    "search_m": 200.0,
    "batch": 80,                # punti per richiesta a Overpass: 24 punti, prova del 27/12/2026, 1,6 secondi e 0,8 MB
    "task_candidates": 5,       # edifici citati al massimo in un'attività
}

# Analisi dei risultati (issue #22). Le soglie dei controlli segnalano valori da guardare a mano:
# non cambiano la stima e non tolgono siti.
ANALYSIS = {
    # Quanti siti contano per la quota di concentrazione (quota delle emissioni dovuta ai primi n).
    "top_n": 10,
    # Potenza IT da sola geometria, prima della calibrazione, oltre cui il valore va controllato:
    # è l'ordine di un grande campus hyperscale, raro in un solo oggetto OSM.
    "raw_mw_max": 60.0,
    # Impronta OSM oltre cui conviene controllare che il poligono sia l'edificio e non un'area più grande: 5 ettari.
    "footprint_m2_max": 50_000,
    # Due siti più vicini di così potrebbero essere lo stesso data center mappato due volte. Sui dati reali
    # del 13/12/2026 gli edifici distinti di uno stesso campus distano 45-100 m fra centroidi; sotto 25 m
    # restano le coppie a pochi metri, che sono quelle da controllare.
    "near_sites_m": 25.0,
    # Variazione relativa delle emissioni centrali di un sito oltre cui il confronto con l'esecuzione precedente la segnala.
    "change_min": 0.25,
    # Forbice della copertura del campus usata solo nell'analisi di sensibilità: la stima usa campus_coverage.
    "campus_coverage_bounds": (0.15, 0.50),
}

# Server MCP locale (issue #90): limiti alle risposte, perché tutto ciò che uno strumento restituisce finisce nel
# contesto del modello. Sono scelte operative, non misure.
MCP = {
    # Siti per risposta: quanti senza un limite esplicito, e il massimo anche se ne vengono chiesti di più.
    "sites_default": 50,
    "sites_max": 200,
    # Voci massime di elenco dei lavori e di storico (cinque anni di esecuzioni mensili).
    "jobs_max": 50,
    "history_max": 60,
    # Operatori nel riepilogo di un paese: i primi per emissioni, come li ordina l'analisi.
    "operators_max": 15,
    # Variazione relativa oltre cui il confronto fra due esecuzioni segnala un sito: la stessa dell'analisi.
    "min_change": ANALYSIS["change_min"],
}

# Passi assistiti (issues #19 e #91): il modello è quello del client MCP, il progetto non ne chiama nessuno. Qui i
# limiti alla lettura di una fonte indicata dall'utente. Sono scelte prudenti, non misure.
ASSISTED = {
    # Byte massimi di un documento, da rete o da file: oltre, si rifiuta.
    "source_max_bytes": 5_000_000,
    # Caratteri di testo per risposta: il resto si chiede con offset.
    "source_chars": 60_000,
    # Reindirizzamenti seguiti al massimo, ognuno con gli stessi controlli del primo indirizzo.
    "source_redirects": 3,
    # Secondi in tutto per leggere una fonte, reindirizzamenti compresi.
    "source_timeout_s": 60,
    # Documenti tenuti in memoria, perché chi propone controlli lo stesso testo che ha letto.
    "source_cache": 8,
    # Espressioni che dicono «potenza IT». Una potenza dichiarata IT dal modello resta «proposta» solo se la frase
    # citata ne contiene una. «IT» si cerca in maiuscolo, per non confonderlo con il pronome inglese.
    "it_phrases": [
        r"(?i:carico|potenza|capacit[àa]|assorbimento)(?: \w+)? IT\b",
        r"(?i:carico|potenza|capacit[àa]) (?i:informatic[oa])",
        r"\bIT(?:[ -](?i:critical))?[ -](?i:load|power|capacity)\b",
        r"(?i:critical)[ -](?:(?i:load|power|capacity)|IT)\b",
        r"(?i:mw|kw|megawatts?)\+? (?:(?i:of|di) )?IT\b",
    ],
}

# Copertura di OSM (issue #21): confronto fra i data center noti da fonti pubbliche e i siti OSM.
COVERAGE = {
    # Un data center OSM entro questa distanza dal punto noto è lo stesso sito, qualunque sia il nome:
    # le coordinate di un elenco pubblico indicano di solito l'ingresso o il centro del lotto.
    "match_near_m": 150.0,
    # Fino a questa distanza è lo stesso sito solo se i nomi hanno parole in comune; oltre non si abbina.
    "match_far_m": 600.0,
    # Quota minima di parole in comune fra nome e operatore dei due record per abbinarli fra 150 e 600 m.
    "name_min_similarity": 0.5,
    # Un edificio o un'area OSM senza tag da data center entro questa distanza rende il sito «generico».
    "generic_m": 80.0,
}

# Controlli sui paragrafi del report scritti da un modello (issue #23). Un paragrafo che ne viola uno si
# scarta e al suo posto va il testo fisso. Le espressioni si cercano frase per frase, in minuscolo.
REPORT = {
    # Espressioni vietate ovunque: le emissioni sono stimate, mai misurate o confermate.
    "forbidden": [
        r"emission\w* (misurat|rilevat|osservat|confermat)", r"(measured|observed|confirmed) emissions",
        r"emissions? (were|was|are|is) (measured|observed|confirmed)",
        r"(conferm|dimostr)\w* (la|le|il|i) (stim|emission)", r"confirms? the (estimate|emissions)",
    ],
    # Una frase che nomina il satellite e insieme un verbo di conferma o misura si scarta.
    "satellite_words": r"satellit|sentinel|copernicus",
    "claim_words": (r"conferm|confirm|misur|measur|quantific|quantif|certific|certif|convalid|validat|verific|"
                    r"verif(y|ies|ied)|\bprov(a|ano|ato|e|es|ed|en)\b|attest|accert|dimostr"),
    # Espressioni dei testi fissi che contengono una di quelle parole senza attribuire nulla al satellite: il nome
    # della sezione, lo stato «non verificabile» e la frase che dice che cosa il satellite non può fare.
    "claim_allowed": [r"verifica satellitare", r"non verificabil[ei]", r"non confermarne il valore",
                      r"not confirm its value"],
    # In un commento: parole che imitano l'approvazione di una persona o dicono che il report si può usare.
    "approval": [
        r"approvat", r"approvazion", r"\bapproved\b", r"\bapproval\b", r"letto e approvato", r"read and approved",
        r"(si può|si possono|può essere|possono essere) (ora )?(citare|citat|pubblicare|pubblicat)", r"\b(citabil|pubblicabil)",
        r"\b(can|may) (now )?be (cited|quoted|published)\b", r"\b(citable|publishable)\b",
    ],
    # In un commento: segni di markup (il testo finisce in un file Markdown) e indirizzi.
    "markup": ["*", "_", "`", "#", "[", "]", "<", ">", "|", "\\", "![", "://", "www."],
}

# Fonti esterne, con licenza e attribuzione richiesta. La data di lettura si aggiunge a ogni esecuzione.
# I campi *_en sono la versione inglese mostrata dalla pagina quando la lingua è l'inglese (issue #38).
# Le formule di attribuzione sono quelle indicate dai titolari; non sono un parere legale (issue #8).
SOURCES = {
    "osm": {
        "name": "OpenStreetMap, via Overpass API", "name_en": "OpenStreetMap, via the Overpass API",
        "license": "ODbL 1.0", "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
        "attribution": "© OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright",
    },
    "carbon_intensity": {
        "name": "Ember, Yearly Electricity Data, via il dataset energia di Our World in Data",
        "name_en": "Ember, Yearly Electricity Data, via the Our World in Data energy dataset",
        "license": "CC BY 4.0", "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "Ember (2025); Our World in Data", "url": "https://github.com/owid/energy-data",
    },
    "national_it_mw": {   # valore passato con --national-mw che non corrisponde a data_reference/national_it_mw.csv
        "name": "Totale nazionale di potenza IT fornito a mano", "name_en": "National IT power total entered by hand",
        "license": "dato fornito a mano", "license_en": "figure entered by hand", "license_url": "",
        "attribution": "", "url": "",
    },
    "entsoe_zones": {
        "name": "Medie annue e mensili dell'intensità per zona di mercato, calcolate da dc-monitor da dati ENTSO-E (Terna)",
        "name_en": "Annual and monthly intensity means per bidding zone, computed by dc-monitor from ENTSO-E (Terna) data",
        "license": "solo cifre aggregate calcolate da noi; i dati di produzione non sono ripubblicati e non sono nello ZIP",
        "license_en": "aggregate figures computed by us only; generation data are not republished and not in the ZIP",
        "license_url": "https://transparencyplatform.zendesk.com/hc/en-us/articles/40921911218961",
        "url": "https://transparency.entsoe.eu",
        "read_at": "2026-12-23",
    },
    "regional_ci": {
        "name": "ISPRA, Settore elettrico: emissioni di CO2 e altri impatti, edizione 2026 (Rapporti 430/2026), tabella 2.3",
        "name_en": "ISPRA, Electricity sector: CO2 emissions and other impacts, 2026 edition (Rapporti 430/2026), table 2.3",
        "license": "riproduzione autorizzata citando la fonte", "license_en": "reproduction authorised with the source cited",
        "license_url": "https://emissioni.sina.isprambiente.it/wp-content/uploads/2026/07/R430-2026_emissioni-CO2-settore-elettrico.pdf",
        "attribution": "ISPRA (2026), Settore elettrico: emissioni di CO2 e altri impatti. Edizione 2026. Rapporti n. 430/26",
        "attribution_en": "ISPRA (2026), Settore elettrico: emissioni di CO2 e altri impatti. Edizione 2026. Rapporti n. 430/26",
        "url": "https://emissioni.sina.isprambiente.it/emissioni-co2-settore-elettrico/",
        "read_at": "2026-12-23",
    },
    "calibration_sites": {
        "name": "Gestori e date di entrata in esercizio documentati, una fonte pubblica per dato (data_reference/calibration_sites.csv)",
        "name_en": "Documented operators and entry-into-service dates, one public source per figure (data_reference/calibration_sites.csv)",
        "license": "dati citati con la loro fonte", "license_en": "figures cited with their source", "license_url": "",
        "attribution": "Fonti indicate sito per sito", "attribution_en": "Sources given site by site",
        "url": "https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/calibration_sites.csv",
    },
    "service_status": {
        "name": "Siti non ancora in funzione alla data della stima, una fonte pubblica per sito (data_reference/service_status.csv)",
        "name_en": "Sites not yet in service at the date of the estimate, one public source per site (data_reference/service_status.csv)",
        "license": "dati citati con la loro fonte", "license_en": "figures cited with their source", "license_url": "",
        "attribution": "Fonti indicate sito per sito", "attribution_en": "Sources given site by site",
        "url": "https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/service_status.csv",
    },
    "site_areas": {
        "name": "Superfici dei data center documentate, una fonte pubblica per sito (data_reference/site_areas.csv)",
        "name_en": "Documented data centre areas, one public source per site (data_reference/site_areas.csv)",
        "license": "dati citati con la loro fonte", "license_en": "figures cited with their source", "license_url": "",
        "attribution": "Fonti indicate sito per sito", "attribution_en": "Sources given site by site",
        "url": "https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/site_areas.csv",
    },
    "declared_power": {
        "name": "Potenze IT dichiarate dagli operatori, una fonte pubblica per sito (data_reference/declared_power.csv)",
        "name_en": "IT power declared by operators, one public source per site (data_reference/declared_power.csv)",
        "license": "dati citati con la loro fonte", "license_en": "figures cited with their source", "license_url": "",
        "attribution": "Fonti indicate sito per sito", "attribution_en": "Sources given site by site",
        "url": "https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/declared_power.csv",
    },
    "declared_energy": {
        "name": "Consumi annui dichiarati dai gestori, una fonte pubblica per sito (data_reference/declared_energy.csv)",
        "name_en": "Yearly consumption declared by operators, one public source per site (data_reference/declared_energy.csv)",
        "license": "dati citati con la loro fonte", "license_en": "figures cited with their source", "license_url": "",
        "attribution": "Fonti indicate sito per sito", "attribution_en": "Sources given site by site",
        "url": "https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/declared_energy.csv",
    },
    "air_stations": {
        "name": "ARPA Lombardia, stazioni e misure orarie di qualità dell'aria (NO2)",
        "name_en": "ARPA Lombardia, air quality stations and hourly measurements (NO2)",
        "license": "CC0 1.0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "attribution": "ARPA Lombardia, Open Data Regione Lombardia", "url": "https://www.dati.lombardia.it/d/ib47-atvt",
    },
    "known_sites": {   # elenchi di riferimento della copertura di OSM (issue #21), per nome della fonte
        "Wikidata": {
            "name": "Wikidata, data center con coordinate (elenco di riferimento per la copertura di OSM)",
            "name_en": "Wikidata, data centers with coordinates (reference list for OSM coverage)",
            "license_url": "https://creativecommons.org/publicdomain/zero/1.0/", "license_en": "CC0 1.0",
            "attribution": "Wikidata", "url": "https://www.wikidata.org/",
        },
    },
    "boundaries": {
        "name": "Natural Earth, Admin 1 – States, Provinces 1:10m, v5.1.2 (confini usati per gli aggregati per regione)",
        "name_en": "Natural Earth, Admin 1 – States, Provinces 1:10m, v5.1.2 (boundaries used for the aggregates by region)",
        "license": "Pubblico dominio", "license_en": "Public domain",
        "license_url": "https://www.naturalearthdata.com/about/terms-of-use/",
        "attribution": "Made with Natural Earth", "url": "https://www.naturalearthdata.com/",
        "read_at": "2026-12-16",
    },
    "copernicus": {
        "name": "Copernicus Sentinel-2 L2A e Sentinel-5P L2, Copernicus Data Space Ecosystem",
        "name_en": "Copernicus Sentinel-2 L2A and Sentinel-5P L2, Copernicus Data Space Ecosystem",
        "license": "Dati Copernicus aperti e gratuiti", "license_en": "Free and open Copernicus data",
        "license_url": "https://dataspace.copernicus.eu/terms-and-conditions",
        "attribution": "Contiene dati Copernicus Sentinel modificati", "attribution_en": "Contains modified Copernicus Sentinel data",
        "url": "https://dataspace.copernicus.eu/",
    },
    "land_cover": {
        "name": "Copernicus Land Monitoring Service, copertura del suolo 2020 a 10 m",
        "name_en": "Copernicus Land Monitoring Service, Land Cover 2020 at 10 m",
        "license": "accesso completo, aperto e gratuito, con attribuzione", "license_en": "full, open and free access, with attribution",
        "license_url": "https://land.copernicus.eu/en/data-policy",
        "attribution": "Unione europea, Copernicus Land Monitoring Service 2020, Agenzia europea dell'ambiente; elaborato da dc-monitor",
        "attribution_en": "European Union's Copernicus Land Monitoring Service information 2020, European Environment Agency (EEA); "
                          "processed by dc-monitor",
        "url": "https://land.copernicus.eu/en/products/global-dynamic-land-cover/land-cover-2020-raster-10-m-global-annual",
    },
    "height": {
        "name": "Copernicus Land Monitoring Service, Urban Atlas, altezza degli edifici 2021 a 10 m",
        "name_en": "Copernicus Land Monitoring Service, Urban Atlas, Building Block Height 2021 at 10 m",
        "license": "accesso completo, aperto e gratuito, con attribuzione", "license_en": "full, open and free access, with attribution",
        "license_url": "https://land.copernicus.eu/en/data-policy",
        "attribution": "Unione europea, Copernicus Land Monitoring Service 2021, Agenzia europea dell'ambiente; elaborato da dc-monitor",
        "attribution_en": "European Union's Copernicus Land Monitoring Service information 2021, European Environment Agency (EEA); "
                          "processed by dc-monitor",
        "url": "https://land.copernicus.eu/en/products/urban-atlas/building-height-2021",
    },
}

# Istantanea pubblica (issue #85): oltre queste differenze rispetto ai dati già pubblicati serve la lettura di una
# persona. Sono scelte prudenti, non valori misurati: fra due letture di OSM a tre giorni di distanza i siti italiani
# sono passati da 71 a 72 e il totale è rimasto uguale.
PUBLISH = {
    "max_sites_change": 0.10,      # variazione relativa del numero di siti
    "max_total_change": 0.15,      # variazione relativa del totale centrale delle emissioni
}

# Età massima, in giorni, dei dati di OpenStreetMap restituiti da un server Overpass: oltre, si passa al server
# successivo. I server in ordine sono indietro di minuti; due giorni tollerano un ritardo, non una copia ferma da mesi.
OVERPASS_MAX_AGE_DAYS = 2

# Licenze di ciò che questo progetto pubblica. Il file dei siti deriva da OpenStreetMap: per la
# clausola share-alike della ODbL va rilasciato sotto ODbL.
DATA_LICENSE = {
    "license": "ODbL 1.0", "license_url": "https://opendatacommons.org/licenses/odbl/1-0/",
    "notice": "Stime di dc-monitor derivate da OpenStreetMap. Le emissioni sono stimate, non misurate.",
}
