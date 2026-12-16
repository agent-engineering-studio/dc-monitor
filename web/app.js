/* Mappa dei data center. I testi che arrivano da OpenStreetMap (nome, operatore)
   sono scritti da chiunque: entrano nella pagina solo come testo, mai come HTML.
   Sfondo: MapLibre con tile vettoriali PMTiles serviti in proprio, oppure i tile OSM in sviluppo.
   I colori non sono scritti qui: si leggono dalle proprietà CSS di style.css. */
import * as maplibregl from "./vendor/maplibre/maplibre-gl.mjs";

(function () {
  "use strict";
  const n0 = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 });
  const n1 = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 1 });
  const n2 = new Intl.NumberFormat("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const KIND = { building: "Edificio", campus: "Campus", point: "Punto" };
  const SVG = "http://www.w3.org/2000/svg";
  const dark = window.matchMedia("(prefers-color-scheme: dark)");

  // Forma del marcatore: ogni classe resta distinguibile anche in scala di grigi.
  // fo = opacità del riempimento, sw = spessore del tratto, halo = anello esterno.
  const MARKS = {
    pieno: { fo: 0.6, sw: 1.5, halo: false },
    tenue: { fo: 0.3, sw: 1, halo: false },
    vuoto: { fo: 0, sw: 2.5, halo: false },
    alone: { fo: 0.6, sw: 1.5, halo: true },
  };

  // Due letture della stessa mappa: quanto è solida la stima, e che cosa ha visto il satellite.
  // Ogni voce: chiave, proprietà CSS del colore, forma, testo della legenda.
  const SCHEMES = {
    confidence: {
      key: (p) => p.confidence,
      items: [
        ["media", "--cf-media", "pieno", "Edificio mappato: affidabilità media"],
        ["bassa", "--cf-bassa", "tenue", "Solo area del campus: affidabilità bassa"],
        ["molto bassa", "--cf-molto-bassa", "vuoto", "Solo un punto: affidabilità molto bassa"],
      ],
    },
    verification: {
      key: (p) => (p.verification ? p.verification.status : "non verificabile"),
      items: [
        ["coerente", "--st-coerente", "pieno", "Coerente: impronta costruita, nessuna anomalia NO₂ misurabile"],
        ["sottostimato", "--st-sottostimato", "alone", "Sottostimato: NO₂ in aumento dopo l'apertura"],
        ["smentito", "--st-smentito", "vuoto", "Smentito: l'impronta è ancora terreno vegetato"],
        ["non verificabile", "--st-non-verificabile", "tenue", "Non verificabile dal satellite"],
      ],
    },
  };
  const FALLBACK = ["", "--st-non-verificabile", "tenue", ""];
  const BUILDING = { compatibile: "impronta costruita", non_costruito: "terreno vegetato", non_verificabile: "non verificabile" };
  const NO2 = { nessuna_anomalia: "nessuna anomalia", anomalia: "in aumento dopo l'apertura", non_verificabile: "non verificabile" };
  const $ = (id) => document.getElementById(id);
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  let current = null;

  // Attribuzioni: testo fisso scritto qui, non dati esterni.
  const OSM_ATTR = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>';

  let protocolAdded = false;
  function basemapStyle(cfg) {
    const origin = window.location.origin;
    if (cfg.basemap === "pmtiles") {
      if (!protocolAdded) {
        const protocol = new window.pmtiles.Protocol();
        maplibregl.addProtocol("pmtiles", protocol.tile);
        protocolAdded = true;
      }
      return {
        version: 8,
        glyphs: origin + "/vendor/basemaps/fonts/{fontstack}/{range}.pbf",
        sprite: origin + "/vendor/basemaps/sprites/grayscale",
        sources: {
          protomaps: {
            type: "vector", url: "pmtiles://" + origin + cfg.pmtiles_url,
            attribution: '<a href="https://protomaps.com" target="_blank" rel="noopener">Protomaps</a> ' + OSM_ATTR,
          },
        },
        // Varianti in scala di grigi di Protomaps: chiara di giorno, scura con il tema scuro.
        layers: window.basemaps.layers("protomaps", window.basemaps.namedFlavor(dark.matches ? "black" : "grayscale"), { lang: "it" }),
      };
    }
    return {
      version: 8,
      sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19, attribution: OSM_ATTR } },
      layers: [{ id: "osm", type: "raster", source: "osm" }],
    };
  }

  let map = null, mapReady = null, cfg = { basemap: "osm" };
  const byId = new Map();
  const EMPTY = { type: "FeatureCollection", features: [] };

  // Sorgente e strati dei siti. Vanno rimessi a ogni cambio di stile (cambio di tema).
  function addSiteLayers() {
    map.addSource("sites", { type: "geojson", data: EMPTY });
    map.addLayer({
      id: "sites-halo", type: "circle", source: "sites", filter: ["==", ["get", "_halo"], true],
      paint: {
        "circle-radius": ["+", ["get", "_r"], 4], "circle-opacity": 0,
        "circle-stroke-color": ["get", "_color"], "circle-stroke-width": 2,
      },
    });
    map.addLayer({
      id: "sites", type: "circle", source: "sites",
      layout: { "circle-sort-key": ["-", 0, ["get", "_t"]] },   // i cerchi grandi sotto, i piccoli sopra
      paint: {
        "circle-radius": ["get", "_r"], "circle-color": ["get", "_color"], "circle-opacity": ["get", "_fo"],
        "circle-stroke-color": ["get", "_color"], "circle-stroke-width": ["get", "_sw"],
      },
    });
  }

  async function createMap() {
    try { cfg = await getJson("/api/config"); } catch (e) { /* in assenza di configurazione: tile OSM */ }
    map = new maplibregl.Map({
      container: "map", style: basemapStyle(cfg), center: [12.5, 42.5], zoom: 5, attributionControl: false,
    });
    // Attribuzione sempre aperta, a ogni livello di zoom.
    map.addControl(new maplibregl.AttributionControl({ compact: false }), "bottom-right");
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    mapReady = new Promise((resolve) => map.once("load", resolve)).then(() => {
      addSiteLayers();
      map.on("click", "sites", (e) => {
        const f = e.features && e.features[0];
        const p = f && byId.get(f.properties.id);
        if (!p) return;
        new maplibregl.Popup({ maxWidth: "340px" }).setLngLat(f.geometry.coordinates).setDOMContent(popup(p)).addTo(map);
      });
      map.on("mouseenter", "sites", () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", "sites", () => { map.getCanvas().style.cursor = ""; });
    });
    // Cambio di tema del sistema: nuovo sfondo, colori dei siti riletti dal CSS.
    dark.addEventListener("change", async () => {
      await mapReady;
      map.once("style.load", () => { addSiteLayers(); if (current) draw(false); });
      map.setStyle(basemapStyle(cfg), { diff: false });
      legend();
    });
  }

  function el(tag, text, cls) {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  // Link solo verso https, con testo inserito come testo.
  function safeLink(url, text) {
    if (!/^https:\/\/[^\s"<>]+$/.test(url || "")) return null;
    const a = el("a", text);
    a.href = url; a.target = "_blank"; a.rel = "noopener";
    return a;
  }
  const range = (r, f) => f.format(r.low) + " – " + f.format(r.high);
  const scheme = () => SCHEMES[$("colorby").value] || SCHEMES.confidence;
  const itemOf = (p) => scheme().items.find((i) => i[0] === scheme().key(p)) || FALLBACK;

  // Simbolo della legenda: stesso colore e stessa forma del marcatore sulla mappa.
  function markSvg(cssVar, mark) {
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("class", "mark");
    svg.setAttribute("aria-hidden", "true");
    svg.dataset.mark = mark;
    svg.style.color = "var(" + cssVar + ")";
    [["m-halo", 10.5], ["m-body", 6.5]].forEach(([cls, r]) => {
      const c = document.createElementNS(SVG, "circle");
      c.setAttribute("class", cls); c.setAttribute("cx", "12"); c.setAttribute("cy", "12"); c.setAttribute("r", String(r));
      svg.append(c);
    });
    return svg;
  }

  const CLASS = { combustione: "a combustione", rinnovabile: "rinnovabili", altro: "altre fonti", "non indicata": "fonte non indicata" };
  const onsiteText = (g) => {
    const parts = Object.entries(g.by_class).map(([c, n]) => n + " " + (CLASS[c] || c));
    if (g.nearby_grid_plants) parts.push(g.nearby_grid_plants.length + " centrale di rete accanto");
    return parts.join(", ");
  };

  function popup(p) {
    const box = el("div", undefined, "popup");
    box.append(el("h3", p.name || "Data center senza nome"));
    box.append(el("p", p.operator || "Operatore non indicato in OSM", "op"));
    const rows = [
      ["Emissioni stimate", n0.format(p.tco2_y.central) + " t CO₂/anno"],
      ["Forbice", range(p.tco2_y, n0) + " t"],
      ["Potenza IT stimata", n1.format(p.it_mw.central) + " MW"],
      ["Consumo stimato", n0.format(p.mwh_y.central) + " MWh/anno"],
      ["Mappato come", KIND[p.kind] + (p.footprint_m2 ? ", " + n0.format(p.footprint_m2) + " m²" : "")],
      ["Affidabilità della stima", p.confidence],
    ];
    const g = p.onsite_generation;
    rows.push(["Generazione in loco (OSM)", g ? onsiteText(g) : "nessun generatore mappato"]);
    const v = p.verification;
    if (v) {
      rows.push(["Stato di verifica", v.status]);
      rows.push(["Sentinel-2, edificio", BUILDING[v.building.result] || v.building.result]);
      rows.push(["Sentinel-5P, NO₂", NO2[v.no2.result] || v.no2.result]);
    }
    const table = el("table");
    rows.forEach(([k, val]) => { const tr = el("tr"); tr.append(el("td", k), el("td", val)); table.append(tr); });
    box.append(table);
    if (g && g.combustion) {
      box.append(el("p", "Generatori a combustione mappati in OSM: la stima da rete non contiene le loro emissioni dirette. " +
        "OSM di solito non distingue i gruppi di emergenza, che funzionano poche ore l'anno, dalla generazione continua.", "note"));
    }
    if (g && g.nearby_grid_plants) {
      box.append(el("p", "Accanto al sito c'è una centrale che alimenta la rete (" + g.nearby_grid_plants.map((c) => c.output || c.source).join(", ") +
        "): non è contata come generazione del data center.", "note"));
    }
    if (!g) box.append(el("p", "L'assenza di generatori in OSM non prova l'assenza di generazione in loco.", "note"));
    if (v && v.note) box.append(el("p", "Attenzione: " + v.note + ".", "note"));
    if (v) {
      box.append(el("p", "Edificio: " + v.building.reason + ". NO₂: " + v.no2.reason + ".", "note"));
      box.append(el("p", "Il satellite controlla gli ingredienti della stima, non misura le emissioni del sito.", "note"));
    }
    if (/^https:\/\/www\.openstreetmap\.org\/(node|way|relation)\/\d+$/.test(p.osm_url)) {
      const link = el("a", "Vedi su OpenStreetMap");
      link.href = p.osm_url; link.target = "_blank"; link.rel = "noopener";
      const note = el("p", undefined, "note"); note.append(link); box.append(note);
    }
    return box;
  }

  function legend() {
    const ul = $("legend");
    ul.replaceChildren();
    const feats = current ? current.sites.features : [];
    scheme().items.forEach(([key, cssVar, mark, label]) => {
      const li = el("li"), text = el("span", label + " ");
      text.append(el("span", "(" + n0.format(feats.filter((f) => scheme().key(f.properties) === key).length) + ")", "count"));
      li.append(markSvg(cssVar, mark), text);
      ul.append(li);
    });
  }

  async function draw(fit) {
    await mapReady;
    const feats = current.sites.features.slice().sort((a, b) => b.properties.tco2_y.central - a.properties.tco2_y.central);
    const max = feats.length && feats[0].properties.tco2_y.central > 0 ? feats[0].properties.tco2_y.central : 1;
    byId.clear();
    const colors = {};
    const colorOf = (v) => colors[v] || (colors[v] = css(v));
    const bounds = new maplibregl.LngLatBounds();
    // Le proprietà annidate non sopravvivono al motore della mappa: si passano valori piatti e si tiene l'originale per id.
    const flat = feats.map((f) => {
      const p = f.properties;
      const [, cssVar, mark] = itemOf(p);
      const m = MARKS[mark];
      byId.set(p.id, p);
      bounds.extend(f.geometry.coordinates);
      return {
        type: "Feature", geometry: f.geometry,
        properties: {
          id: p.id, _t: p.tco2_y.central, _r: 4 + 22 * Math.sqrt(p.tco2_y.central / max),
          _color: colorOf(cssVar), _fo: m.fo, _sw: m.sw, _halo: m.halo,
        },
      };
    });
    map.getSource("sites").setData({ type: "FeatureCollection", features: flat });
    if (fit && flat.length) map.fitBounds(bounds, { padding: 40, maxZoom: 12 });
    legend();
  }

  // Forbice accanto a un totale. Se basso e alto coincidono il valore è un riferimento fissato, non una stima.
  const spread = (r, f, unit) => (r.low === r.high ? "" : "forbice " + range(r, f) + " " + unit);

  function describe(s) {
    $("mt").textContent = n2.format(s.total_mtco2_y.central);
    $("mt-range").textContent = range(s.total_mtco2_y, n2) + " Mt";
    const k = s.sites_by_kind || {};
    $("mt-reliability").textContent = "Stima, non misura. " + (s.national_it_mw_reference
      ? "Il totale segue il dato nazionale di potenza; la forbice viene dalle ipotesi sull'utilizzo dei server e sui consumi di raffreddamento (PUE)."
      : "Senza totale nazionale: il valore dipende dalle densità ipotizzate per la superficie mappata.");
    $("f-sites").textContent = n0.format(s.sites);
    $("f-kinds").textContent = [
      [k.building, "edifici (affidabilità media)"], [k.campus, "campus (bassa)"], [k.point, "punti (molto bassa)"],
    ].filter(([n]) => n).map(([n, t]) => n0.format(n) + " " + t).join(" · ");
    $("f-mw").textContent = n0.format(s.total_it_mw.central) + " MW";
    $("f-mw-range").textContent = spread(s.total_it_mw, n0, "MW") ||
      (s.national_it_mw_reference ? "valore nazionale di riferimento" : "");
    $("f-twh").textContent = n2.format(s.total_twh_y.central) + " TWh/anno";
    $("f-twh-range").textContent = spread(s.total_twh_y, n2, "TWh");
    $("f-ci").textContent = n0.format(s.carbon_intensity_g_kwh) + " g CO₂/kWh";
    $("f-ci-note").textContent = "media annua nazionale " + s.carbon_intensity_year;
    $("method").textContent = s.method_note;
    $("calibration").textContent = s.national_it_mw_reference
      ? "Il totale è calibrato su " + n0.format(s.national_it_mw_reference) + " MW IT installati nel paese: la geometria OSM da sola ne darebbe " +
        n0.format(s.raw_it_mw_from_geometry) + " (fattore di correzione " + n2.format(s.calibration_factor_k) + "). I valori dei singoli siti sono ripartizioni di quel totale, non misure."
      : "Nessun totale nazionale di riferimento: i valori derivano solo dalla superficie mappata in OSM e da densità ipotizzate.";
    const v = s.verification || { performed: false };
    $("colorby").value = v.performed ? "verification" : "confidence";
    $("colorby-box").hidden = !v.performed;
    $("verification").textContent = v.performed
      ? "Verifica satellitare eseguita su osservazioni dal " + new Date(v.from).toLocaleDateString("it-IT") + " al " +
        new Date(v.to).toLocaleDateString("it-IT") + ". Il satellite può smentire una stima o segnalarla come incompleta, non confermarne il valore."
      : "Verifica satellitare non ancora eseguita: i cerchi mostrano solo l'affidabilità della stima.";
    $("updated").textContent = "Elaborato il " + new Date(s.generated_at).toLocaleDateString("it-IT") +
      (s.osm_timestamp ? " su dati OSM del " + new Date(s.osm_timestamp).toLocaleDateString("it-IT") : "") + ".";
    const ul = $("sources");
    ul.replaceChildren();
    (s.sources || []).forEach((src) => {
      const li = el("li", src.attribution + ". " + src.name + ". Licenza: ");
      li.append(safeLink(src.license_url, src.license) || el("span", src.license));
      if (src.read_at) li.append(el("span", ", letta il " + new Date(src.read_at).toLocaleDateString("it-IT")));
      li.append(el("span", "."));
      ul.append(li);
    });
    $("download").href = "/api/countries/" + encodeURIComponent(s.country) + "/download";
  }

  // Stati della pagina: "loading", "empty", "error", oppure null quando i dati sono mostrati.
  function setState(kind, title, text, retry) {
    const box = $("state");
    document.body.classList.toggle("is-loading", kind === "loading");
    box.hidden = kind === null;
    if (kind === null) return;
    box.dataset.kind = kind;
    $("state-title").textContent = title;
    $("state-text").textContent = text || "";
    const btn = $("state-retry");
    btn.hidden = !retry;
    btn.onclick = retry || null;
  }

  async function getJson(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }

  async function load(country) {
    setState("loading", "Carico i dati…", "");
    try {
      const base = "/api/countries/" + encodeURIComponent(country);
      const [summary, sites] = await Promise.all([getJson(base + "/summary"), getJson(base + "/sites")]);
      current = { summary, sites };
      describe(summary); draw(true);
      setState(null);
      if (!summary.sites) setState("empty", "Nessun data center mappato", "OpenStreetMap non contiene siti con i tag dei data center per questo paese.");
    } catch (e) {
      current = null;
      setState("error", "Dati non disponibili", "Non riesco a leggere i dati di questo paese dall'API.", () => load(country));
    }
  }

  // Se i dati mancano, l'API li sta forse caricando da OpenStreetMap: si aspetta e si riprova.
  async function waitForData() {
    for (;;) {
      let st = { state: "fermo" };
      try { st = await getJson("/api/status"); } catch (e) { /* API non raggiungibile: gestito sotto */ }
      if (st.state !== "in corso") return st;
      setState("loading", "Carico i dati da OpenStreetMap", "Al primo avvio può volerci qualche minuto.");
      await new Promise((r) => setTimeout(r, 3000));
    }
  }

  // Foglio dal basso su schermo stretto: si apre e si chiude, e i controlli della mappa restano sopra.
  function setupSheet() {
    const panel = $("panel"), toggle = $("sheet-toggle");
    toggle.addEventListener("click", () => {
      const open = panel.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
      toggle.querySelector(".sheet-label").textContent = open ? "Nascondi i dettagli" : "Mostra i dettagli";
      if (!open) panel.scrollTop = 0;
    });
    const sync = () => document.documentElement.style.setProperty("--sheet-h", panel.getBoundingClientRect().height + "px");
    new ResizeObserver(sync).observe(panel);
    panel.addEventListener("transitionend", sync);
  }

  (async function init() {
    setupSheet();
    setState("loading", "Carico la mappa…", "");
    await createMap();
    const select = $("country");
    $("colorby").addEventListener("change", () => { if (current) draw(false); });
    let list = [];
    try { list = await getJson("/api/countries"); } catch (e) { /* gestito sotto */ }
    if (!list.length) {
      const st = await waitForData();
      try { list = await getJson("/api/countries"); } catch (e) { /* gestito sotto */ }
      if (!list.length) {
        select.disabled = true;
        if (st.state === "errore") {
          setState("error", "Caricamento da OpenStreetMap non riuscito", "Riprova più tardi, oppure esegui la pipeline (vedi README).",
            () => window.location.reload());
        } else {
          setState("empty", "Nessun dato da mostrare", "Esegui prima la pipeline per un paese (vedi README).");
        }
        return;
      }
    }
    const names = new Intl.DisplayNames(["it"], { type: "region" });
    list.forEach((c) => { const o = el("option", names.of(c) || c); o.value = c; select.append(o); });
    select.addEventListener("change", () => load(select.value));
    load(list.includes("IT") ? (select.value = "IT") : list[0]);
  })();
})();
