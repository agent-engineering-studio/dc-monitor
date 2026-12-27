"""Esecuzione della pipeline per un paese.

    python -m pipeline.run --country IT --national-mw 609
    python -m pipeline.run --country IT --national-mw 609 --verify --verify-from 2018-07-01 --verify-to 2026-12-01
    python -m pipeline.run --country IT --overpass-json dump.json     # senza rete, da un export Overpass
    python -m pipeline.run --country IT --osm-geojson dc.geojson --osm-date 2026-12-15   # da un estratto filtrato con osmium
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import requests

from . import (
    air_stations,
    analysis,
    areas,
    built,
    calibration,
    carbon,
    cited,
    coverage,
    criticality,
    declared,
    national,
    osm,
    osm_gaps,
    paths,
    places,
    s5p,
    searches,
    service,
    store,
    verify,
    views,
    zonal,
)
from . import no2_layer as no2_layer_mod
from . import verification_bundle as verification_bundle_mod
from .config import (
    COMBUSTION_SOURCES,
    COVERAGE,
    DATA_LICENSE,
    DECLARED,
    MAINLAND,
    NO2_LAYER,
    ONSITE_MAX_DISTANCE_M,
    REGIONAL_CI,
    RENEWABLE_SOURCES,
    SCENARIOS,
    SOURCES,
    ZONAL,
    Assumptions,
)
from .declared import refute
from .estimate import estimate

ROOT = Path(__file__).resolve().parent.parent
BOUNDARIES = Path(__file__).resolve().parent / "boundaries"
DECLARED_FILE = ROOT / "data_reference" / "declared_power.csv"
# Consumi e ricerche (issue #126): solo un consumo idoneo entra nella stima.
ENERGY_FILE = ROOT / "data_reference" / "declared_energy.csv"
SEARCHES_FILE = ROOT / "data_reference" / "source_searches.csv"
# Date di entrata in esercizio documentate (issue #4): nel controllo NO2 sostituiscono la data ricavata da Sentinel-2.
OPENINGS_FILE = ROOT / "data_reference" / "calibration_sites.csv"
# Siti non ancora in funzione alla data dello scenario (issue #140): valgono zero, con una fonte e il sì di una persona.
SERVICE_FILE = ROOT / "data_reference" / "service_status.csv"
AREAS_FILE = ROOT / "data_reference" / "site_areas.csv"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STATUSES = ("coerente", "sottostimato", "smentito", "non verificabile")


BUNDLE_URL_ENV = "DC_MONITOR_VERIFICATION_URL"


def cdse_credentials_present(env=None) -> bool:
    env = os.environ if env is None else env
    return bool(env.get("CDSE_CLIENT_ID", "").strip() and env.get("CDSE_CLIENT_SECRET", "").strip())


def load_bundle(country: str, cache, source: str | None, own: bool, env=None) -> dict | None:
    """Carica nel registro il pacchetto indicato oppure, senza credenziali, quello di DC_MONITOR_VERIFICATION_URL.

    Con le credenziali il pacchetto si carica solo se indicato esplicitamente: i mesi che contiene non si
    richiedono più al servizio.
    """
    env = os.environ if env is None else env
    if not source and not own and env.get(BUNDLE_URL_ENV, "").strip():
        source = verification_bundle_mod.url_for(env[BUNDLE_URL_ENV].strip(), country)
    if not source:
        return None
    if source.startswith("https://"):
        raw = verification_bundle_mod.fetch(source)
    else:
        raw = json.loads(Path(source).read_text(encoding="utf-8"))
    bundle = verification_bundle_mod.validate(raw, country)
    verification_bundle_mod.load_into(bundle, cache)
    return verification_bundle_mod.info(bundle, source if source.startswith("https://") else None)


def run(country: str, national_mw: float | None, out_dir: Path, overpass_json: Path | None = None,
        with_verify: bool = False, verify_from: str | None = None, verify_to: str | None = None,
        no2_top: int = 25, rules: verify.Rules | None = None, verification_bundle: str | None = None,
        osm_geojson: Path | None = None, osm_date: str | None = None,
        declared_file: Path | None = DECLARED_FILE, known_file: Path | None = coverage.KNOWN_FILE,
        generic_json: Path | None = None, db=None, export_files: bool = False, no2_layer: bool = False) -> dict:
    """Esegue la pipeline per un paese. Con DC_MONITOR_DATABASE_URL (o `db`) scrive l'esecuzione su PostGIS e
    i file sites/summary solo con export_files; senza database scrive i file come sempre (issue #10)."""
    own_db = db is None and store.dsn_from_env() is not None
    if own_db:
        db = store.Store(store.dsn_from_env())
    locked = None
    try:
        if db is not None:
            # web al primo avvio, comando a mano e worker: sullo stesso paese uno alla volta (issue #89)
            db.lock_country(country.upper())
            locked = country.upper()
        return _run(country, national_mw, out_dir, overpass_json, with_verify, verify_from, verify_to, no2_top, rules,
                    verification_bundle,
                    osm_geojson, osm_date, declared_file, known_file, generic_json, db, export_files, no2_layer)
    finally:
        if locked:
            with contextlib.suppress(Exception):      # a connessione caduta il blocco è già libero
                db.unlock_country(locked)
        if own_db:
            db.close()


def _run(country, national_mw, out_dir, overpass_json, with_verify, verify_from, verify_to, no2_top, rules, verification_bundle,
         osm_geojson, osm_date, declared_file, known_file, generic_json, db, export_files, no2_layer=False) -> dict:
    country = country.upper()
    if not osm.ISO2_RE.match(country):
        raise SystemExit("--country richiede un codice ISO a due lettere, es. IT")
    a, rules = Assumptions(), rules or verify.Rules()
    if overpass_json and osm_geojson:
        raise SystemExit("--overpass-json e --osm-geojson sono alternativi: indicane uno solo")
    if osm_geojson:
        raw = json.loads(osm_geojson.read_text(encoding="utf-8"))
        sites, meta = osm.parse_geojson(raw)
        generators = osm.parse_generators_geojson(raw)
        meta["osm_timestamp"] = osm_date  # data dell'estratto, osmium non la scrive nel GeoJSON
    else:
        raw = json.loads(overpass_json.read_text(encoding="utf-8")) if overpass_json else osm.fetch(country)
        sites, meta = osm.parse(raw)
        generators = osm.parse_generators(raw)
    if country in MAINLAND:
        sites, left_out = osm.mainland(sites, country)
        meta["sites"], meta["outside_mainland"] = len(sites), left_out      # altra rete: l'intensità nazionale non vale
    meta["onsite_generators"] = {
        "osm_objects": len(generators),
        "attached": osm.attach_generation(sites, generators, ONSITE_MAX_DISTANCE_M, COMBUSTION_SOURCES, RENEWABLE_SOURCES),
        "sites_with_combustion": sum(1 for s in sites if s.onsite and s.onsite["combustion"]),
        "sites_next_to_grid_plant": sum(1 for s in sites if s.onsite and s.onsite.get("nearby_grid_plants")),
        "max_distance_m": ONSITE_MAX_DISTANCE_M,
    }
    if not sites:
        print(f"ATTENZIONE: nessun data center trovato in OSM per {country}: la mappa sarà vuota.")
    ci, ci_year = carbon.carbon_intensity(country, out_dir / "cache")

    # Confini delle regioni: servono all'intensità regionale e agli aggregati per regione (vedi pipeline/boundaries).
    regions_file = BOUNDARIES / f"regions_{country}.geojson"
    regions = json.loads(regions_file.read_text(encoding="utf-8")) if regions_file.is_file() else None
    # Intensità per regione (issue #14, metodo A): nazionale Ember × rapporto regione/Italia dei fattori ISPRA.
    reg_file = carbon.regional_file(country)
    ratios = carbon.regional_ratios(reg_file.read_text(encoding="utf-8")) if reg_file and regions else {}
    site_regions = {s.osm_id: analysis.region_code_of(s.lon, s.lat, regions) for s in sites} if ratios else {}
    site_ci = carbon.site_intensities(ci, ratios, site_regions)
    # Modalità personale (issue #73): intensità per zona da ENTSO-E, scritta in un file separato e mai nei file pubblici.
    if zonal.enabled() and country == "IT" and regions:
        codes = site_regions or {s.osm_id: analysis.region_code_of(s.lon, s.lat, regions) for s in sites}
        zdata = zonal.compute(codes, ZONAL["year"] or zonal.last_full_year(), os.environ[zonal.TOKEN_ENV],
                              zonal.load_zones(zonal.ZONES_FILE.read_text(encoding="utf-8")))
        zpath = zonal.write(Path(out_dir), country, zdata)
        print(f"Modalità personale: intensità per zona in {zpath} ({len(zdata['zones'])} zone, "
              f"{len(zdata['errors'])} errori). Uso personale: non pubblicare questo file.")
    # Medie annue per zona pubblicabili (issue #81), dal file di riferimento generato in locale: nessun token serve qui.
    zref = zonal.latest_reference(country) if country == "IT" and regions else None
    zone_codes = site_regions or ({s.osm_id: analysis.region_code_of(s.lon, s.lat, regions) for s in sites} if zref else {})
    site_zone = zonal.site_zones(zref, zone_codes, zonal.load_zones(zonal.ZONES_FILE.read_text(encoding="utf-8"))) if zref else {}
    zones_summary = {"published": True, "year": zref["year"], "attribution": zref["attribution"],
                     "attribution_en": zref["attribution_en"], "method": zref["method"], "method_en": zref["method_en"],
                     "zones": {z: {"mean_g_kwh": v["mean_g_kwh"], "monthly": v["monthly"]} for z, v in zref["zones"].items()},
                     "note": "medie calcolate da dc-monitor; serie orarie e dati di produzione non pubblicati",
                     "note_en": "means computed by dc-monitor; hourly series and generation data not published"} \
        if zref else {"published": False}
    regional_ci = {"performed": bool(site_ci), "sites": len(site_ci), "outside_regions": len(site_regions) - len(site_ci),
                   "method": "nazionale Ember × fattore ISPRA della regione / fattore ISPRA nazionale",
                   "method_en": "national Ember × ISPRA regional factor / ISPRA national factor",
                   "reference_year": REGIONAL_CI["year"], "ratios": ratios} if ratios else {"performed": False}

    # Superficie documentata dove il contorno è più grande del data center (issue #199): prima di ogni stima.
    area_site, area_unmatched = areas.attach(sites, areas.parse(AREAS_FILE.read_text(encoding="utf-8")) if AREAS_FILE.is_file() else [])
    areas.apply(sites, area_site)
    if area_unmatched and country == "IT":
        print(f"Superfici documentate senza un sito su OpenStreetMap: {', '.join(area_unmatched)}")

    # Potenze dichiarate (issue #5): solo i dati idonei sostituiscono la stima, gli altri restano con il motivo.
    rows = declared.parse(declared_file.read_text(encoding="utf-8")) if declared_file and declared_file.is_file() else []
    per_site, unmatched = declared.attach({s.osm_id: s.kind for s in sites}, rows, DECLARED["reference_date"],
                                          DECLARED["max_age_days"])
    dec_read_at = declared_read_at(rows)
    # Consumi dichiarati (issue #126): quelli idonei prendono il posto dell'energia calcolata.
    energy_rows = declared.parse_energy(ENERGY_FILE.read_text(encoding="utf-8")) if ENERGY_FILE.is_file() else []
    energy_site, energy_unmatched = declared.attach_energy({s.osm_id: s.kind for s in sites}, energy_rows, DECLARED["reference_date"])
    energy = {i: d["energy_mwh"] for i, d in energy_site.items() if d["status"] == "used"}

    # Siti non ancora in funzione alla data dello scenario (issue #140): la loro potenza resta non attribuita.
    idle_site, service_unused = service.attach([s.osm_id for s in sites], service.parse(
        SERVICE_FILE.read_text(encoding="utf-8")) if SERVICE_FILE.is_file() else [], DECLARED["reference_date"])
    idle = frozenset(idle_site)
    energy_site = declared.refute_energy(energy_site, idle, declared.IDLE)
    energy = {i: d["energy_mwh"] for i, d in energy_site.items() if d["status"] == "used"}

    verification, refuted = {"performed": False}, set()
    criticality_summary = {"performed": False}
    if with_verify:
        # Serie già lette: nell'archivio PostGIS se c'è, altrimenti su disco, così una riesecuzione non riconsuma quota.
        cache = db or verify.FileCache(Path(out_dir) / "cache" / "cdse")
        # Due modalità (issue #56): con le credenziali si chiede al servizio ciò che manca; senza, si usa un pacchetto
        # pubblicato da chi le ha, e si lavora solo sul registro.
        own = cdse_credentials_present()
        bundle_meta = load_bundle(country, cache, verification_bundle, own)
        if not own and bundle_meta is None:
            raise SystemExit("--verify richiede le credenziali CDSE oppure un pacchetto dei risultati "
                             "(--verification-bundle o DC_MONITOR_VERIFICATION_URL)")
        if not own:
            verify_from = verify_from or bundle_meta["period"]["from"]
            verify_to = verify_to or bundle_meta["period"]["to"]
        if not (verify_from and verify_to):
            raise SystemExit("--verify richiede --verify-from e --verify-to (AAAA-MM-GG)")
        token, offline = (s5p.TokenSource(), False) if own else (None, True)
        # 1. Sentinel-2 prima della stima: un sito smentito non deve ricevere potenza.
        buildings = verify.check_buildings(token, sites, verify_from, verify_to, rules, cache=cache, offline=offline)
        refuted = {i for i, b in buildings.items() if b["result"] == "non_costruito"}
        per_site = refute(per_site, refuted)
        energy_site = declared.refute_energy(energy_site, refuted)
        features, summary = estimate(sites, ci, a, national_mw, excluded=refuted, declared=per_site, site_ci=site_ci,
                                     energy=energy, idle=idle)
        # 2. Sentinel-5P dopo la stima: serve la potenza per sapere dove il segnale è misurabile.
        openings = calibration.declared_openings(OPENINGS_FILE.read_text(encoding="utf-8")) if OPENINGS_FILE.is_file() else {}
        # Un sito aperto dopo la data dello scenario emette comunque da quando ha aperto: qui conta la potenza che la
        # ripartizione gli dava, non lo zero della stima.
        no2 = verify.check_no2(token, service.with_power([f for f in features if f["properties"]["id"] not in refuted],
                                                         summary["not_in_service_it_mw"]),
                               buildings, verify_from, verify_to, rules, top=no2_top, cache=cache, offline=offline,
                               opened_dates=openings)
        for f in features:
            b = buildings[f["properties"]["id"]]
            n = no2.get(f["properties"]["id"], {"result": "non_verificabile", "reason": "sito smentito", "reason_en": "site refuted"})
            st = verify.status(b, n)
            og = f["properties"]["onsite_generation"]
            f["properties"]["verification"] = {"status": st, "building": b, "no2": n, "note": verify.onsite_note(st, og),
                                               "note_en": verify.onsite_note(st, og, lang="en")}
        counts = {st: sum(1 for f in features if f["properties"]["verification"]["status"] == st) for st in STATUSES}
        # Criticità (issue #82): segnali per la mappa, più l'NO2 dell'aria attorno ai siti. Non toccano la stima.
        airs = criticality.air_levels(token, features, verify_to, cache, rules.no2_min_days, offline=offline)
        criticality_summary = criticality.assess(features, airs, rules.no2_min_it_mw, rules.min_footprint_m2)
        ids = [f["properties"]["id"] for f in features]
        verification = {"performed": True, "from": verify_from, "to": verify_to, "by_status": counts, "rules": rules.to_dict(),
                        "mode": "cdse" if own else "bundle", "bundle": bundle_meta,
                        "last_month": verify.last_observed_month(cache, ids, verify_from, verify_to),
                        # siti il cui confronto NO2 usa la data di esercizio documentata (issue #4)
                        "openings_used": sorted(i for i, n in no2.items() if n.get("opened_source") == "dichiarata"),
                        "openings_read_at": calibration.reference_read_at(OPENINGS_FILE.read_text(encoding="utf-8"))
                        if OPENINGS_FILE.is_file() else None,
                        # consumo della quota Copernicus in questa esecuzione (le serie in cache non costano)
                        "cdse_usage": token.usage() if token else None}
        if own:
            # chi verifica in proprio pubblica il pacchetto, servito dall'API a chi non ha credenziali
            bundle = verification_bundle_mod.build(country, ids, cache, {"from": verify_from, "to": verify_to})
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            (Path(out_dir) / f"verification_{country}.json").write_text(json.dumps(bundle, ensure_ascii=False), encoding="utf-8")
            verification["published_sha256"] = bundle["sha256"]
        # serie per i grafici della scheda del sito (issue #57), servite da /api/countries/XX/sites/ID/observations
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        (Path(out_dir) / f"observations_{country}.json").write_text(json.dumps(
            {"country": country, "period": {"from": verify_from, "to": verify_to}, "last_month": verification["last_month"],
             "sites": verify.site_charts(cache, features, rules, verify_from, verify_to)}, ensure_ascii=False), encoding="utf-8")
    else:
        features, summary = estimate(sites, ci, a, national_mw, declared=per_site, site_ci=site_ci, energy=energy, idle=idle)
    # un sito smentito vale già zero per un altro motivo, e la scheda dice quello
    idle_site = {i: d for i, d in idle_site.items() if i not in refuted}
    areas.write(features, area_site)
    service.write(features, idle_site, summary["not_in_service_it_mw"] if national_mw else {})

    # media annua della zona di ogni sito (issue #81): informazione in più, la stima resta quella regionale
    for f in features:
        z = site_zone.get(f["properties"]["id"])
        if z:
            f["properties"]["ci_zone"] = z

    # Consumo dichiarato, ricerche e aria al suolo (issue #126). Solo un consumo idoneo entra nella stima, già fatta sopra.
    open_facts, open_sources = attach_open_facts(country, features, energy_site, energy_unmatched,
                                                 live=not (overpass_json or osm_geojson))
    # Gestore e data di apertura da fonti citate (issue #126): accanto al dato di OSM, mai al suo posto.
    cited_summary = cited.attach(features, OPENINGS_FILE.read_text(encoding="utf-8") if OPENINGS_FILE.is_file() else "")

    # Scenari di sensibilità (issue #103): ipotesi separate, la stima principale resta quella calcolata sopra.
    scenario_rows = analysis.scenarios(SCENARIOS.get(country, ()), sites, features, summary, ci, a, national_mw,
                                       frozenset(refuted), per_site, site_ci, rules.no2_min_it_mw, rules.min_footprint_m2,
                                       energy=energy, idle=idle)

    # Che cosa direbbe il modello dei siti con un dato dichiarato (issue #167). Solo l'Italia: per gli altri paesi quei
    # dati non si sono cercati, e la pagina non deve dire «non trovati».
    if country == "IT":
        analysis.without_declared(sites, features, ci, a, national_mw, frozenset(refuted), per_site, site_ci, energy, idle)

    # Livello visivo NO2 sulla mappa (issue #7): immagini mensili, solo con le credenziali CDSE. Non tocca la stima.
    no2_summary = {"performed": False}
    if no2_layer:
        no2_summary = make_no2_layer(country, regions, features, Path(out_dir))

    # Copertura di OSM (issue #21): confronto con i data center noti da fonti pubbliche. Non tocca la stima.
    known = coverage.parse_known(known_file.read_text(encoding="utf-8"), country) if known_file and known_file.is_file() else []
    candidates, coverage_summary = None, None
    if known:
        generic = None
        if generic_json:
            generic = coverage.parse_generic(json.loads(generic_json.read_text(encoding="utf-8")))
        elif not (overpass_json or osm_geojson):      # solo quando si legge OSM dal vivo
            try:
                generic = coverage.parse_generic(osm.fetch_query(coverage.generic_query(known, COVERAGE["generic_m"])))
            except osm.OverpassError as e:
                print(f"Copertura: oggetti OSM generici non letti ({str(e)[:120]})")
        cov_rows = coverage.assess(known, features, generic)
        coverage_summary = {**coverage.summarize(cov_rows), "sources": coverage.sources_of(known), "limits": dict(COVERAGE)}
        candidates = {"country": country, "coverage": coverage_summary, "sites": cov_rows,
                      "mislabeled_nearby": coverage.mislabeled(generic),
                      "note": "Candidati da verificare a mano in OpenStreetMap: non entrano nella stima e non si "
                              "copiano in OSM da fonti con licenza incompatibile."}

    summary = {
        "country": country,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "carbon_intensity_g_kwh": ci, "carbon_intensity_year": ci_year,
        "carbon_intensity_regional": regional_ci,
        "carbon_intensity_zones": zones_summary,
        **meta, **summary,
        "verification": verification,
        "no2_layer": no2_summary,
        "criticality": criticality_summary,
        "declared_power": {**summary["declared_power"],
                           **cited.declared_summary(refute(per_site, frozenset(idle_site), declared.IDLE), unmatched, len(rows))},
        "cited": cited_summary,
        **({"declared_comparison": {"performed": True}} if country == "IT" else {}),
        "service": service.summary(idle_site, service_unused, DECLARED["reference_date"]),
        **open_facts,
        "assumptions": a.to_dict(),
        "sources": sources_used(meta.get("osm_timestamp"), carbon.dataset_read_at(out_dir / "cache"),
                                national_source(country, national_mw), verification, meta.get("osm_input", "overpass"),
                                regions=regions is not None, regional_ci=regional_ci["performed"],
                                zones_published=zones_summary,
                                # la scheda mostra ogni dato abbinato a un sito, anche quando non cambia la stima
                                declared_read_at=dec_read_at if per_site else None,
                                known=coverage.sources_of(known), no2=no2_summary,
                                cited_read_at=cited_summary["read_at"]) + open_sources
        + service.sources(idle_site)
        + areas.sources(area_site),
        "license": DATA_LICENSE,
        "coverage": coverage_summary,
        # consumo nazionale di fonte ufficiale (issue #158): si mostra accanto alla stima, che non lo legge
        **({"national_consumption": official} if (official := national.consumption(country)) else {}),
        "method_note": "Stima location-based delle emissioni da consumo elettrico (Scope 2). "
                       "Non include generatori in loco, PPA rinnovabili, acqua, emissioni incorporate.",
        "method_note_en": "Location-based estimate of emissions from electricity use (Scope 2). "
                          "Does not include on-site generators, renewable PPAs, water or embodied emissions.",
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    # Analisi dei risultati (issue #22), con il confronto con i siti dell'esecuzione precedente se il file c'è.
    previous_file = out_dir / f"sites_{country}.geojson"
    if db is not None:
        previous, previous_at = db.previous_sites(country)
    else:
        previous = json.loads(previous_file.read_text(encoding="utf-8")) if previous_file.is_file() else None
        previous_at = None
        if previous and (out_dir / f"summary_{country}.json").is_file():
            previous_at = json.loads((out_dir / f"summary_{country}.json").read_text(encoding="utf-8")).get("generated_at")
    # Regione, provincia e comune di ogni sito (issue #113), solo quando si legge OSM dal vivo. Non toccano la stima.
    summary["places"] = {"performed": False} if overpass_json or osm_geojson else places.attach(features, country, previous)
    # Il costruito attorno ai siti non controllabili e che cosa manca su OpenStreetMap (issue #183). Non toccano la stima.
    live = not (overpass_json or osm_geojson)
    summary["built"] = {"performed": False}
    if live and with_verify:
        summary["built"] = built.attach(features, token, previous)
        verification["cdse_usage"] = token.usage() if token else None
        summary["sources"] += [{**SOURCES[k], "read_at": d} for k, d in built.read_dates(features).items()]
    # Immagini prima e dopo i lavori (issue #185): si vedono nella scheda, la stima non le legge.
    summary["views"] = {"performed": False}
    if with_verify and country == "IT":        # solo l'Italia; anche da un estratto OSM, per non perdere le immagini già lette
        summary["views"] = views.attach(country, features, {s.osm_id: s.rings for s in sites}, token, previous, out_dir)
        verification["cdse_usage"] = token.usage() if token else None
    summary["osm_gaps"] = osm_gaps.attach(features, live, {s.osm_id: s.tagged for s in sites})
    # Cambi rispetto all'esecuzione precedente, mostrati sulla mappa (issue #10).
    summary["changes"] = analysis.changes(previous, features, previous_at)
    report = analysis.analyse(sites, features, summary, a, ci, national_mw, excluded=frozenset(refuted),
                              declared=per_site, regions=regions, previous=previous, site_ci=site_ci,
                              scenario_rows=scenario_rows, energy=energy, idle=idle)
    report = {**report, "sources": summary["sources"], "license": DATA_LICENSE}
    (out_dir / f"analysis_{country}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"osm_tasks_{country}.geojson").write_text(json.dumps(
        osm_gaps.tasks(country, features, summary["generated_at"], DATA_LICENSE), ensure_ascii=False), encoding="utf-8")
    if candidates is not None:
        candidates = {**candidates, "generated_at": summary["generated_at"]}
        (out_dir / f"candidates_{country}.json").write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    if db is not None:
        summary["run_id"] = db.save_run(summary, features, {s.osm_id: s.rings for s in sites})
    if db is None or export_files:
        collection = {"type": "FeatureCollection", "generated_at": summary["generated_at"], "license": DATA_LICENSE,
                      "sources": summary["sources"], "features": features}
        (out_dir / f"sites_{country}.geojson").write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")
        (out_dir / f"summary_{country}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def attach_open_facts(country: str, features: list[dict], energy: dict, no_site: list[dict], live: bool) -> tuple[dict, list[dict]]:
    """Scrive nei siti consumo dichiarato e centralina vicina (issue #126); gestore e apertura stanno in cited.py.

    Restituisce le voci del riepilogo e le fonti usate. Qui la stima non si tocca: il consumo idoneo
    è già entrato in `estimate`."""
    def text(path: Path) -> str:
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    props = {f["properties"]["id"]: f["properties"] for f in features}
    sources = []
    for i, d in energy.items():
        props[i]["declared_energy"] = d
    if energy:
        sources.append({**SOURCES["declared_energy"], "read_at": max(d["read_at"] for d in energy.values())})

    air = {"performed": False}
    if live and country == "IT":
        year = int(DECLARED["reference_date"][:4])
        try:
            n = air_stations.attach(features, *air_stations.fetch(year), year)
            air = {"performed": True, "year": year, "sites": n}
        except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError) as e:  # servizio in più: non ferma il calcolo
            for p in props.values():
                p.pop("air_station", None)
            print(f"Aria al suolo: centraline non lette ({type(e).__name__}: {str(e)[:120]})")
        if air["performed"] and air["sites"]:
            sources.append({**SOURCES["air_stations"], "read_at": datetime.now(UTC).date().isoformat()})
    summary = {"source_searches": searches.load(text(SEARCHES_FILE), country), "air_stations": air,
               "declared_energy": {"sites": len(energy), "used": sum(d["status"] == "used" for d in energy.values()),
                                   "unmatched": sorted({r["osm_id"] for r in no_site})}}
    return summary, sources


def national_source(country: str, national_mw: float | None) -> dict | None:
    """Fonte del totale nazionale: la riga di data_reference/national_it_mw.csv se il valore coincide,
    altrimenti un valore fornito a mano sulla riga di comando."""
    if national_mw is None:
        return None
    row = national.load().get(country)
    if row and row["it_mw"] == national_mw:
        return national.source(row)
    return {**SOURCES["national_it_mw"], "name": f"{SOURCES['national_it_mw']['name']}: {national_mw:g} MW"}


def make_no2_layer(country: str, regions: dict | None, features: list[dict], out_dir: Path, token=None, fetch=None) -> dict:
    """Scrive le immagini mensili del livello NO2 e restituisce il riepilogo. Senza credenziali non fa nulla."""
    if token is None and fetch is None and not cdse_credentials_present():
        print("Livello NO2 saltato: servono le credenziali CDSE.")
        return {"performed": False, "reason": "credenziali CDSE assenti", "reason_en": "CDSE credentials missing"}
    bbox = no2_layer_mod.country_bbox(regions, features, NO2_LAYER["pad_deg"])
    if bbox is None:
        return {"performed": False, "reason": "nessun riquadro per il paese", "reason_en": "no bounding box for the country"}
    token = token or (s5p.TokenSource() if fetch is None else None)
    months = no2_layer_mod.last_months(datetime.now(UTC).date().isoformat(), NO2_LAYER["months"])
    index = no2_layer_mod.render(token, country, bbox, months, out_dir, fetch=fetch)
    return {"performed": bool(index["months"]), "months": len(index["months"]),
            "last_month": index["months"][-1]["month"] if index["months"] else None,
            "failed": index["failed"], "attribution": index["attribution"],
            "cdse_usage": token.usage() if hasattr(token, "usage") else None}


def declared_read_at(rows: list[dict]) -> str | None:
    """Data di lettura più recente delle fonti dichiarate, per il riepilogo delle fonti."""
    dates = [r["read_at"] for r in rows if r.get("read_at")]
    return max(dates) if dates else None


def sources_used(osm_timestamp: str | None, carbon_read_at: str | None, national: dict | None, verification: dict,
                 osm_input: str = "overpass", regions: bool = False, regional_ci: bool = False, zones_published=None,
                 declared_read_at: str | None = None, known: list[dict] | None = None,
                 no2: dict | None = None, cited_read_at: str | None = None) -> list[dict]:
    """Fonti effettivamente usate in questa esecuzione, ciascuna con la sua data di lettura."""
    osm_src = {**SOURCES["osm"], "read_at": (osm_timestamp or "")[:10] or None}
    if osm_input == "osmium":
        osm_src["name"] = "OpenStreetMap, estratto filtrato con osmium"
        osm_src["name_en"] = "OpenStreetMap, extract filtered with osmium"
    out = [osm_src,
           {**SOURCES["carbon_intensity"], "read_at": carbon_read_at}]
    if national:
        out.append(dict(national))
    if verification.get("performed"):
        out.append({**SOURCES["copernicus"], "read_at": datetime.now(UTC).date().isoformat(),
                    "attribution": f'{SOURCES["copernicus"]["attribution"]} ({verification["from"][:4]}-{verification["to"][:4]})',
                    "attribution_en": f'{SOURCES["copernicus"]["attribution_en"]} ({verification["from"][:4]}-{verification["to"][:4]})'})
    elif no2 and no2.get("performed"):    # solo il livello visivo NO2 (issue #7)
        out.append({**SOURCES["copernicus"], "read_at": datetime.now(UTC).date().isoformat(),
                    "attribution": no2["attribution"], "attribution_en": no2["attribution"]})
    if verification.get("openings_used") or cited_read_at:
        read = max(filter(None, (verification.get("openings_read_at"), cited_read_at)), default=None)
        out.append({**SOURCES["calibration_sites"], "read_at": read})
    if regions:
        out.append(dict(SOURCES["boundaries"]))
    if regional_ci:
        out.append(dict(SOURCES["regional_ci"]))
    if zones_published and zones_published.get("published"):
        out.append({**SOURCES["entsoe_zones"], "attribution": zones_published["attribution"],
                    "attribution_en": zones_published["attribution_en"], "year": zones_published["year"]})
    if declared_read_at:
        out.append({**SOURCES["declared_power"], "read_at": declared_read_at})
    for k in known or []:      # elenchi di riferimento della copertura (issue #21)
        src = SOURCES["known_sites"].get(k["name"], {})
        out.append({**src, "license": k["license"], "read_at": k["read_at"]})
    return out


def main() -> None:
    p = argparse.ArgumentParser(description="Stima le emissioni dei data center di un paese")
    p.add_argument("--country", required=True, help="ISO 3166-1 alpha-2, es. IT")
    p.add_argument("--national-mw", type=float, help="Potenza IT installata nazionale (MW) per la calibrazione")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--overpass-json", type=Path, help="Risposta Overpass già salvata, per lavorare senza rete")
    src.add_argument("--osm-geojson", type=Path, help="GeoJSON esportato da osmium da un estratto OSM (vedi docs/riferimenti)")
    p.add_argument("--osm-date", help="Data dell'estratto OSM letto con --osm-geojson, es. 2026-12-15")
    p.add_argument("--out", type=Path, help="cartella dei risultati (predefinita: quella dei dati, vedi pipeline/paths.py)")
    p.add_argument("--verify", action="store_true", help="Verifica satellitare Sentinel-2 e Sentinel-5P (richiede credenziali CDSE)")
    p.add_argument("--verify-from", help="Inizio del periodo osservato, es. 2018-07-01")
    p.add_argument("--verify-to", help="Fine del periodo osservato")
    p.add_argument("--export-files", action="store_true",
                   help="con il database (DC_MONITOR_DATABASE_URL) scrive anche sites_XX.geojson e summary_XX.json")
    p.add_argument("--coverage-generic-json", type=Path, help="Risposta Overpass degli oggetti vicini ai siti noti, senza rete")
    p.add_argument("--no2-layer", action="store_true",
                   help="Immagini mensili NO2 Sentinel-5P per il livello della mappa (richiede credenziali CDSE)")
    p.add_argument("--no2-top", type=int, default=25, help="Numero massimo di siti osservati con Sentinel-5P")
    p.add_argument("--verification-bundle", help="Pacchetto dei risultati della verifica (file o https://), per --verify senza credenziali")
    args = p.parse_args()
    if args.osm_date and not DATE_RE.match(args.osm_date):
        raise SystemExit("--osm-date va scritta AAAA-MM-GG")
    s = run(args.country, args.national_mw, args.out or paths.data_dir(), args.overpass_json, args.verify, args.verify_from, args.verify_to,
            args.no2_top, verification_bundle=args.verification_bundle, osm_geojson=args.osm_geojson, osm_date=args.osm_date,
            generic_json=args.coverage_generic_json, export_files=args.export_files, no2_layer=args.no2_layer)
    t = s["total_mtco2_y"]
    print(f'{s["country"]}: {s["sites"]} siti, {s["total_it_mw"]["central"]} MW IT, '
          f'{t["central"]} MtCO2/anno (forbice {t["low"]}-{t["high"]}), k={s["calibration_factor_k"]}')
    if s["verification"]["performed"]:
        print("Verifica satellitare: " + ", ".join(f"{n} {st}" for st, n in s["verification"]["by_status"].items()))


if __name__ == "__main__":
    main()
