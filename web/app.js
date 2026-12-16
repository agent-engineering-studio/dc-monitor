/* Mappa dei data center. I testi che arrivano da OpenStreetMap (nome, operatore)
   sono scritti da chiunque: entrano nella pagina solo come testo, mai come HTML.
   Sfondo: MapLibre con tile vettoriali PMTiles serviti in proprio, oppure i tile OSM in sviluppo.
   I colori non sono scritti qui: si leggono dalle proprietà CSS di style.css.
   Nemmeno i testi: stanno in i18n/it.json e i18n/en.json (vedi i18n.js). */
import * as maplibregl from "./vendor/maplibre/maplibre-gl.mjs";
import { currentLang, locale, pickLang, setLang, t } from "./i18n.js";

(function () {
  "use strict";
  // Formati dei numeri e delle date nella lingua scelta: si rifanno a ogni cambio di lingua.
  let n0, n1, n2;
  function formats() {
    n0 = new Intl.NumberFormat(locale(), { maximumFractionDigits: 0 });
    n1 = new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 });
    n2 = new Intl.NumberFormat(locale(), { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  const day = (d) => new Date(d).toLocaleDateString(locale());
  // Campo dei dati nella lingua scelta: in inglese la versione "_en" se la pipeline l'ha scritta.
  const pick = (o, field) => (o && currentLang() === "en" && o[field + "_en"]) || (o ? o[field] : "");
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
  // Ogni voce: chiave nei dati, proprietà CSS del colore, forma, chiave del testo della legenda.
  const SCHEMES = {
    confidence: {
      key: (p) => p.confidence,
      items: [
        ["media", "--cf-media", "pieno", "legend.confidence.media"],
        ["bassa", "--cf-bassa", "tenue", "legend.confidence.bassa"],
        ["molto bassa", "--cf-molto-bassa", "vuoto", "legend.confidence.molto bassa"],
      ],
    },
    verification: {
      key: (p) => (p.verification ? p.verification.status : "non verificabile"),
      items: [
        ["coerente", "--st-coerente", "pieno", "legend.status.coerente"],
        ["sottostimato", "--st-sottostimato", "alone", "legend.status.sottostimato"],
        ["smentito", "--st-smentito", "vuoto", "legend.status.smentito"],
        ["non verificabile", "--st-non-verificabile", "tenue", "legend.status.non verificabile"],
      ],
    },
  };
  const FALLBACK = ["", "--st-non-verificabile", "tenue", ""];
  // Valore codificato nei dati tradotto con il dizionario; se manca la chiave resta il valore originale.
  const label = (prefix, v) => { const k = prefix + "." + v; const s = t(k); return s === k ? v : s; };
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
        layers: window.basemaps.layers("protomaps", window.basemaps.namedFlavor(dark.matches ? "black" : "grayscale"), { lang: currentLang() }),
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
    dark.addEventListener("change", restyle);
  }

  // Ricarica lo sfondo (tema o lingua delle etichette cambiati) e rimette i siti sopra.
  async function restyle() {
    await mapReady;
    map.once("style.load", () => { addSiteLayers(); if (current) draw(false); });
    map.setStyle(basemapStyle(cfg), { diff: false });
    legend();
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

  const onsiteText = (g) => {
    const parts = Object.entries(g.by_class).map(([c, n]) => {
      const k = "onsite." + c, s = t(k, { n });
      return s === k ? n + " " + c : s;
    });
    if (g.nearby_grid_plants) parts.push(t("onsite.gridPlant", { n: g.nearby_grid_plants.length }));
    return parts.join(", ");
  };

  function popup(p) {
    const box = el("div", undefined, "popup");
    box.append(el("h3", p.name || t("site.noName")));
    box.append(el("p", p.operator || t("site.noOperator"), "op"));
    const rows = [
      [t("site.emissions"), n0.format(p.tco2_y.central) + " " + t("unit.tYear")],
      [t("site.range"), range(p.tco2_y, n0) + " " + t("unit.t")],
      [t("site.power"), n1.format(p.it_mw.central) + " MW"],
      [t("site.energy"), n0.format(p.mwh_y.central) + " " + t("unit.mwhYear")],
      [t("site.mappedAs"), label("kind", p.kind) + (p.footprint_m2 ? ", " + n0.format(p.footprint_m2) + " m²" : "")],
      [t("site.confidence"), label("confidence", p.confidence)],
    ];
    const g = p.onsite_generation;
    rows.push([t("site.onsite"), g ? onsiteText(g) : t("site.onsiteNone")]);
    const v = p.verification;
    if (v) {
      rows.push([t("site.status"), label("status", v.status)]);
      rows.push([t("site.s2"), label("building", v.building.result)]);
      rows.push([t("site.s5p"), label("no2", v.no2.result)]);
    }
    const table = el("table");
    rows.forEach(([k, val]) => { const tr = el("tr"); tr.append(el("td", k), el("td", val)); table.append(tr); });
    box.append(table);
    if (g && g.combustion) box.append(el("p", t("note.combustion"), "note"));
    if (g && g.nearby_grid_plants) {
      box.append(el("p", t("note.gridPlant", { plants: g.nearby_grid_plants.map((c) => c.output || c.source).join(", ") }), "note"));
    }
    if (!g) box.append(el("p", t("note.noGenerators"), "note"));
    if (v && v.note) box.append(el("p", t("note.attention", { note: pick(v, "note") }), "note"));
    if (v) {
      box.append(el("p", t("note.reasons", { building: pick(v.building, "reason"), no2: pick(v.no2, "reason") }), "note"));
      box.append(el("p", t("note.satellite"), "note"));
    }
    if (/^https:\/\/www\.openstreetmap\.org\/(node|way|relation)\/\d+$/.test(p.osm_url)) {
      const link = el("a", t("site.osmLink"));
      link.href = p.osm_url; link.target = "_blank"; link.rel = "noopener";
      const note = el("p", undefined, "note"); note.append(link); box.append(note);
    }
    return box;
  }

  function legend() {
    const ul = $("legend");
    ul.replaceChildren();
    const feats = current ? current.sites.features : [];
    scheme().items.forEach(([key, cssVar, mark, textKey]) => {
      const li = el("li"), text = el("span", t(textKey) + " ");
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
  const spread = (r, f, unit) => (r.low === r.high ? "" : t("range.prefix", { range: range(r, f), unit }));

  function describe(s) {
    $("mt").textContent = n2.format(s.total_mtco2_y.central);
    const k = s.sites_by_kind || {};
    $("mt-range").textContent = range(s.total_mtco2_y, n2) + " Mt";
    $("mt-reliability").textContent = t(s.national_it_mw_reference ? "reliability.calibrated" : "reliability.uncalibrated");
    $("f-sites").textContent = n0.format(s.sites);
    $("f-kinds").textContent = ["building", "campus", "point"]
      .filter((kind) => k[kind]).map((kind) => t("facts.kind." + kind, { n: n0.format(k[kind]) })).join(" · ");
    $("f-mw").textContent = n0.format(s.total_it_mw.central) + " MW";
    $("f-mw-range").textContent = spread(s.total_it_mw, n0, "MW") || (s.national_it_mw_reference ? t("facts.mwReference") : "");
    $("f-twh").textContent = n2.format(s.total_twh_y.central) + " " + t("unit.twhYear");
    $("f-twh-range").textContent = spread(s.total_twh_y, n2, "TWh");
    $("f-ci").textContent = n0.format(s.carbon_intensity_g_kwh) + " g CO₂/kWh";
    $("f-ci-note").textContent = t("facts.ciNote", { year: s.carbon_intensity_year });
    $("method").textContent = pick(s, "method_note");
    $("calibration").textContent = s.national_it_mw_reference
      ? t("calibration.text", { ref: n0.format(s.national_it_mw_reference), raw: n0.format(s.raw_it_mw_from_geometry), k: n2.format(s.calibration_factor_k) })
      : t("calibration.none");
    const v = s.verification || { performed: false };
    if (!colorbyTouched) $("colorby").value = v.performed ? "verification" : "confidence";
    $("colorby-box").hidden = !v.performed;
    $("verification").textContent = v.performed ? t("verification.done", { from: day(v.from), to: day(v.to) }) : t("verification.none");
    $("updated").textContent = s.osm_timestamp
      ? t("updated.withOsm", { date: day(s.generated_at), osm: day(s.osm_timestamp) })
      : t("updated.text", { date: day(s.generated_at) });
    const ul = $("sources");
    ul.replaceChildren();
    (s.sources || []).forEach((src) => {
      const li = el("li", pick(src, "attribution") + ". " + pick(src, "name") + ". " + t("sources.license") + " ");
      li.append(safeLink(src.license_url, pick(src, "license")) || el("span", pick(src, "license")));
      if (src.read_at) li.append(el("span", ", " + t("sources.readAt", { date: day(src.read_at) })));
      li.append(el("span", "."));
      ul.append(li);
    });
    $("download").href = "/api/countries/" + encodeURIComponent(s.country) + "/download";
  }

  // Stati della pagina: "loading", "empty", "error", oppure null quando i dati sono mostrati.
  let lastState = null;
  function setState(kind, title, text, retry) {
    lastState = [kind, title, text, retry];
    const box = $("state");
    document.body.classList.toggle("is-loading", kind === "loading");
    box.hidden = kind === null;
    if (kind === null) return;
    box.dataset.kind = kind;
    $("state-title").textContent = t(title);
    $("state-text").textContent = text ? t(text) : "";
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
    setState("loading", "state.loadingData", "");
    try {
      const base = "/api/countries/" + encodeURIComponent(country);
      const [summary, sites] = await Promise.all([getJson(base + "/summary"), getJson(base + "/sites")]);
      current = { summary, sites };
      describe(summary); draw(true);
      setState(null);
      if (!summary.sites) setState("empty", "state.noSites", "state.noSitesText");
    } catch (e) {
      current = null;
      setState("error", "state.error", "state.errorText", () => load(country));
    }
  }

  // Se i dati mancano, l'API li sta forse caricando da OpenStreetMap: si aspetta e si riprova.
  async function waitForData() {
    for (;;) {
      let st = { state: "fermo" };
      try { st = await getJson("/api/status"); } catch (e) { /* API non raggiungibile: gestito sotto */ }
      if (st.state !== "in corso") return st;
      setState("loading", "state.loadingOsm", "state.loadingOsmText");
      await new Promise((r) => setTimeout(r, 3000));
    }
  }

  // Foglio dal basso su schermo stretto: si apre e si chiude, e i controlli della mappa restano sopra.
  function setupSheet() {
    const panel = $("panel"), toggle = $("sheet-toggle");
    toggle.addEventListener("click", () => {
      const open = panel.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
      const lbl = toggle.querySelector(".sheet-label");
      lbl.dataset.i18n = open ? "sheet.hide" : "sheet.show";
      lbl.textContent = t(lbl.dataset.i18n);
      if (!open) panel.scrollTop = 0;
    });
    const sync = () => document.documentElement.style.setProperty("--sheet-h", panel.getBoundingClientRect().height + "px");
    new ResizeObserver(sync).observe(panel);
    panel.addEventListener("transitionend", sync);
  }

  // Nomi dei paesi nella lingua scelta.
  let countries = [];
  function fillCountries() {
    const select = $("country"), value = select.value;
    const names = new Intl.DisplayNames([currentLang()], { type: "region" });
    select.replaceChildren(...countries.map((c) => { const o = el("option", names.of(c) || c); o.value = c; return o; }));
    if (value) select.value = value;
  }

  // Cambio di lingua: testi fissi (in setLang), formati, testi calcolati, nomi dei paesi, etichette dello sfondo.
  async function changeLang(l) {
    if (l === currentLang()) return;
    try { await setLang(l); } catch (e) { return; }
    formats();
    fillCountries();
    if (lastState && lastState[0] !== null) setState(...lastState);
    if (current) describe(current.summary);
    legend();
    if (map) restyle();
  }

  let colorbyTouched = false;
  (async function init() {
    try { await setLang(pickLang(), { remember: false }); } catch (e) { /* dizionario non raggiungibile: restano i testi italiani dell'HTML */ }
    formats();
    document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => changeLang(b.dataset.lang)));
    setupSheet();
    setState("loading", "state.loadingMap", "");
    await createMap();
    const select = $("country");
    $("colorby").addEventListener("change", () => { colorbyTouched = true; if (current) draw(false); });
    let list = [];
    try { list = await getJson("/api/countries"); } catch (e) { /* gestito sotto */ }
    if (!list.length) {
      const st = await waitForData();
      try { list = await getJson("/api/countries"); } catch (e) { /* gestito sotto */ }
      if (!list.length) {
        select.disabled = true;
        if (st.state === "errore") {
          setState("error", "state.osmError", "state.osmErrorText", () => window.location.reload());
        } else {
          setState("empty", "state.noData", "state.noDataText");
        }
        return;
      }
    }
    countries = list;
    fillCountries();
    select.addEventListener("change", () => { colorbyTouched = false; load(select.value); });
    load(list.includes("IT") ? (select.value = "IT") : list[0]);
  })();
})();
