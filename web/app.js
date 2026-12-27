/* Mappa dei data center. I testi che arrivano da OpenStreetMap (nome, operatore)
   sono scritti da chiunque: entrano nella pagina solo come testo, mai come HTML.
   Sfondo: MapLibre con tile vettoriali PMTiles serviti in proprio, oppure i tile OSM in sviluppo.
   I colori non sono scritti qui: si leggono dalle proprietà CSS di style.css.
   Nemmeno i testi: stanno in i18n/it.json e i18n/en.json (vedi i18n.js). */
import * as maplibregl from "./vendor/maplibre/maplibre-gl.mjs";
import { currentLang, locale, pickLang, setLang, t } from "./i18n.js";
import { api, asset, isStatic } from "./api.js";
import { knownClass, regionTotals, showsNo2, spanBar } from "./charts.js";
import { comparisons, section } from "./compare.js";
import { declaredView } from "./declared.js";
import { airCell, airCellKm, airSpan, airZone, declaredRole, documentedArea, historyKey, missingOf, operatorOf, outOfEstimate, satellite, seenBy, shown as neededData } from "./facts.js";
import { declaredCounts, makeHash, siteHash } from "./gaps.js";
import { airScale, megawattScale, steps, unused } from "./steps.js";
import { subtotal, outsideOf } from "./sums.js";
import * as territory from "./territory.js";
import { pair } from "./views.js";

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
  // mese AAAA-MM in forma leggibile, es. «novembre 2026»; a mezzogiorno UTC per non cambiare mese col fuso orario
  const monthName = (m) => new Date(m + "-01T12:00:00Z").toLocaleDateString(locale(), { month: "long", year: "numeric" });
  // Riga sulla verifica: periodo, ultimo mese osservato e, se le osservazioni vengono da un pacchetto, da quale (issue #56).
  const verificationText = (v) => {
    const parts = [t("verification.done", { from: day(v.from), to: day(v.to) })];
    if (v.last_month) parts.push(t("verification.lastMonth", { month: monthName(v.last_month) }));
    if (v.mode === "bundle" && v.bundle) parts.push(t("verification.bundle", { date: day(v.bundle.created_at), sha: String(v.bundle.sha256 || "").slice(0, 12) }));
    return parts.join(" ");
  };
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
    anello: { fo: 0, sw: 1, halo: true },
    fioco: { fo: 0.12, sw: 0.75, halo: false },
    dato: { fo: 0.92, sw: 1.2, halo: false, edge: "--ink" },   // gradazione: il bordo fisso tiene visibile anche il chiaro
  };

  // La grandezza viene sempre dalla stima. Il colore si sceglie (issue #177): `known`, quanti dati abbiamo sul sito, oppure
  // `zone`, l'NO2 misurato nella zona. Affidabilità, esito del satellite e segnali stanno nella scheda e nei filtri.
  // Ogni voce: chiave nei dati, proprietà CSS del colore, forma, chiave del testo della legenda.
  const SCHEMES = {
    known: {
      key: (p) => knownClass(p, current && current.summary),
      items: ["0", "1", "2", "3", "4"].map((n) => [n, "--dt-" + n, "dato", n === "4" ? "known.more" : "known.n"]),
    },
    zone: {
      key: (p) => { const a = airZone(p); return a ? (a.high ? "alta" : "altra") : "ignota"; },
      items: [
        ["alta", "--zn-alta", "alone", "zone.high"],
        ["altra", "--zn-altra", "pieno", "zone.other"],
        ["ignota", "--zn-altra", "tenue", "zone.unknown"],
      ],
    },
    confidence: {
      key: (p) => p.confidence,
      items: [
        ["alta", "--cf-alta", "alone", "legend.confidence.alta"],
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
    // Criticità (issue #82): il primo segnale in ordine di priorità colora il sito; la scheda li elenca tutti.
    criticality: {
      key: (p) => (p.criticality && p.criticality.main) || "nessuna",
      items: [
        ["sottostimato", "--cr-sottostimato", "alone"],
        ["smentito", "--cr-smentito", "vuoto"],
        ["combustione", "--cr-combustione", "pieno"],
        ["aria", "--cr-aria", "anello"],
        ["cieco", "--cr-cieco", "tenue"],
        ["nessuna", "--cr-nessuna", "fioco"],
      ],
    },
  };
  const CRIT_CODES = SCHEMES.criticality.items.map((i) => i[0]).filter((c) => c !== "nessuna");
  const critOf = (p) => (p.criticality ? p.criticality.signals.map((x) => x.code) : []);
  const FALLBACK = ["", "--st-non-verificabile", "tenue", ""];
  // Valore codificato nei dati tradotto con il dizionario; se manca la chiave resta il valore originale.
  const label = (prefix, v) => { const k = prefix + "." + v; const s = t(k); return s === k ? v : s; };
  const $ = (id) => document.getElementById(id);
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  let current = null, personalZonal = null;

  // Attribuzioni: testo fisso scritto qui, non dati esterni.
  const OSM_ATTR = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>';

  let protocolAdded = false;
  function basemapStyle(cfg) {
    if (cfg.basemap === "pmtiles") {
      if (!protocolAdded) {
        const protocol = new window.pmtiles.Protocol();
        maplibregl.addProtocol("pmtiles", protocol.tile);
        protocolAdded = true;
      }
      return {
        version: 8,
        glyphs: asset("vendor/basemaps/fonts/") + "{fontstack}/{range}.pbf",
        sprite: asset("vendor/basemaps/sprites/grayscale"),
        sources: {
          protomaps: {
            type: "vector", url: "pmtiles://" + asset(cfg.pmtiles_url),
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
  const byId = new Map(), coords = new Map();
  const EMPTY = { type: "FeatureCollection", features: [] };

  function zoneShape() {
    const z = mode === "country" && current && current.summary.zone;
    if (!z) return EMPTY;
    const [w, s, e, n] = z.bbox;
    return { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[w, s], [e, s], [e, n], [w, n], [w, s]] } };
  }
  const cellOf = () => (mode === "country" && selected && airZone(byId.get(selected) || {}) && coords.has(selected) ? airCell(coords.get(selected)) : null);
  function cellShape() {
    const c = cellOf();
    if (!c) return EMPTY;
    const [w, s, e, n] = c;
    return { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: [[w, s], [e, s], [e, n], [w, n], [w, s]] } };
  }
  let cellLabel = null;
  // Riquadro dell'NO2 e la sua scritta, che dice a che cosa si riferisce: non è l'area inquinata dal sito.
  function drawCell() {
    if (cellLabel) { cellLabel.remove(); cellLabel = null; }
    if (!map || !map.getSource("air-cell")) return;
    map.getSource("air-cell").setData(cellShape());
    const c = cellOf();
    if (!c) return;
    cellLabel = new maplibregl.Marker({ element: el("div", t("air.cell", airCellKm(coords.get(selected)[1])), "cell-label"), anchor: "bottom" })
      .setLngLat([(c[0] + c[2]) / 2, c[3]]).addTo(map);
  }
  // Sorgente e strati dei siti. Vanno rimessi a ogni cambio di stile (cambio di tema).
  function addSiteLayers() {
    // contorno della zona dell'installazione (issue #115), sotto i siti
    map.addSource("zone", { type: "geojson", data: zoneShape() });
    // due tratti, chiaro e scuro: si legge su ogni sfondo
    map.addLayer({ id: "zone-under", type: "line", source: "zone", paint: { "line-color": css("--bg"), "line-width": 5, "line-opacity": 0.85 } });
    map.addLayer({ id: "zone", type: "line", source: "zone", paint: { "line-color": css("--ink"), "line-width": 2, "line-dasharray": [3, 2] } });
    // area a cui si riferisce l'NO2 della scheda aperta (issue #172): stessi due tratti, tratteggio più fitto
    map.addSource("air-cell", { type: "geojson", data: cellShape() });
    map.addLayer({ id: "air-cell-under", type: "line", source: "air-cell", paint: { "line-color": css("--bg"), "line-width": 5, "line-opacity": 0.85 } });
    map.addLayer({ id: "air-cell", type: "line", source: "air-cell", paint: { "line-color": css("--ink"), "line-width": 2, "line-dasharray": [1, 1.5] } });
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
        "circle-stroke-color": ["get", "_edge"], "circle-stroke-width": ["get", "_sw"],
      },
    });
    // Siti nuovi o con lo stato di verifica cambiato dall'esecuzione precedente (issue #10): un anello azzurro attorno al cerchio.
    map.addLayer({
      id: "sites-change", type: "circle", source: "sites", filter: ["==", ["get", "_change"], true],
      paint: {
        "circle-radius": ["+", ["get", "_r"], 3], "circle-opacity": 0,
        "circle-stroke-color": css("--link"), "circle-stroke-width": 2, "circle-stroke-opacity": 0.9,
      },
    });
    // Sito scelto: doppio anello, chiaro sotto e scuro sopra, leggibile su ogni sfondo e senza colore.
    [["sites-sel-under", "--bg", 6], ["sites-sel", "--ink", 2.5]].forEach(([id, color, w]) => {
      map.addLayer({
        id, type: "circle", source: "sites", filter: selFilter(),
        paint: {
          "circle-radius": ["+", ["get", "_r"], 6], "circle-opacity": 0,
          "circle-stroke-color": css(color), "circle-stroke-width": w,
        },
      });
    });
  }
  const selFilter = () => ["==", ["get", "id"], selected || ""];
  function markSelected() {
    document.querySelectorAll(".site-row").forEach((b) => {
      if (b.dataset.id === selected) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
    });
    drawCell();
    if (!map || !map.getLayer("sites-sel")) return;
    map.setFilter("sites-sel-under", selFilter());
    map.setFilter("sites-sel", selFilter());
  }

  // ---------- vista mondiale (issue #9) ----------
  // I siti di tutti i paesi elaborati in una sorgente raggruppata da MapLibre: a bassa scala i cerchi vicini
  // diventano un solo gruppo, che si apre avvicinandosi. Un clic su un sito apre il suo paese e la sua scheda.
  let mode = "country", world = null, tint = "known";
  function addWorldLayers() {
    map.addSource("world", {
      type: "geojson", data: EMPTY, cluster: true, clusterRadius: 48, clusterMaxZoom: 8,
      clusterProperties: { t: ["+", ["get", "_t"]] },
    });
    const vis = mode === "world" ? "visible" : "none";
    map.addLayer({
      id: "world-clusters", type: "circle", source: "world", filter: ["has", "point_count"], layout: { visibility: vis },
      paint: {
        "circle-color": css("--accent"), "circle-opacity": 0.35, "circle-stroke-color": css("--accent"), "circle-stroke-width": 1.5,
        "circle-radius": ["step", ["get", "point_count"], 10, 10, 14, 100, 20, 1000, 28, 5000, 36],
      },
    });
    map.addLayer({
      id: "world-points", type: "circle", source: "world", filter: ["!", ["has", "point_count"]], layout: { visibility: vis },
      paint: {
        "circle-radius": ["get", "_r"], "circle-color": ["get", "_color"], "circle-opacity": ["get", "_fo"],
        "circle-stroke-color": ["get", "_color"], "circle-stroke-width": ["get", "_sw"],
      },
    });
  }
  // ---------- livello NO2 (issue #7) ----------
  // Immagini mensili scritte dalla pipeline e servite dalla nostra API: il browser non parla con Copernicus.
  let no2 = null;   // indice del paese caricato, oppure null
  const no2Url = (m) => api("/api/countries/" + encodeURIComponent(no2.country) + "/no2/" + encodeURIComponent(m) + ".png");

  function hideNo2() {
    if (map && map.getLayer("no2")) map.removeLayer("no2");
    if (map && map.getSource("no2")) map.removeSource("no2");
  }
  // Solo con «Aria della zona» (issue #177), se il paese ha le immagini. L'opacità è fissa e lascia
  // leggere strade e nomi; quella di ogni pixel cresce con il valore ed è nell'immagine (config.NO2_LAYER).
  const NO2_OPACITY = 0.7;
  function showNo2() {
    hideNo2();
    if (!map || !no2 || !showsNo2(mode, tint)) return;
    const [w, s, e, n] = no2.bbox;
    map.addSource("no2", { type: "image", url: no2Url($("no2-month").value), coordinates: [[w, n], [e, n], [e, s], [w, s]] });
    // sotto i cerchi dei siti, così restano cliccabili e leggibili
    map.addLayer({ id: "no2", type: "raster", source: "no2", paint: { "raster-opacity": NO2_OPACITY, "raster-fade-duration": 0 } },
      map.getLayer("sites-halo") ? "sites-halo" : undefined);
  }
  // Il messaggio è una chiave del dizionario: al cambio di lingua lo riscrive setLang.
  function no2Say(key) {
    const e = $("no2-status");
    if (key) e.dataset.i18n = key; else delete e.dataset.i18n;
    e.textContent = key ? t(key) : "";
  }
  function no2Off(key) {
    $("no2-month").hidden = $("no2-legend").hidden = true;
    no2Say(key);
    $("no2-attr").textContent = "";
    hideNo2();
  }
  // Legenda: la stessa scala e la stessa opacità crescente dell'immagine, con unità, periodo e fonte.
  function no2Legend() {
    const box = $("no2-legend");
    box.replaceChildren();
    const st = no2.stops, max = st[st.length - 1][0];
    const rgba = (v, c) => {
      const from = no2.alpha_from || 0;   // sotto questo valore l'immagine è trasparente; le istantanee vecchie non l'hanno
      const a = (no2.min_alpha + (255 - no2.min_alpha) * Math.max(0, Math.min(1, (v - from) / (no2.alpha_full_at - from)))) / 255;
      return "rgba(" + [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)).join(",") + "," + a.toFixed(2) + ")";
    };
    const bar = el("div", undefined, "no2-bar");
    bar.style.backgroundImage = "linear-gradient(to right, " + st.map(([v, c]) => rgba(v, c) + " " + (100 * v / max) + "%").join(", ") + ")";
    bar.setAttribute("aria-hidden", "true");
    const ticks = el("div", undefined, "no2-ticks");
    st.forEach(([v], i) => ticks.append(el("span", (i === st.length - 1 ? "≥ " : "") + n0.format(v * 1e6))));
    ticks.lastChild.textContent += " µmol/m²";
    box.append(bar, ticks);
    box.setAttribute("aria-label", t("no2.legendAria", { max: n0.format(max * 1e6) }));
  }
  async function loadNo2(country) {
    no2 = null;
    no2Off("");
    no2Say("no2.loading");
    let idx = null;
    try { idx = await getJson("/api/countries/" + encodeURIComponent(country) + "/no2"); } catch (e) { idx = null; }
    if (!current || current.summary.country !== country) return;   // nel frattempo si è cambiato paese
    if (!idx || !Array.isArray(idx.months) || !idx.months.length || !Array.isArray(idx.bbox) || idx.bbox.length !== 4) {
      no2Off("no2.unavailable");
      return;
    }
    no2 = idx;
    no2Say("");
    $("no2-month").hidden = $("no2-legend").hidden = false;
    const sel = $("no2-month");
    sel.replaceChildren(...idx.months.map((m) => { const o = el("option", monthName(m.month)); o.value = m.month; return o; }));
    sel.value = idx.months[idx.months.length - 1].month;
    $("no2-attr").textContent = t("no2.attribution") + " " + idx.attribution + ".";
    no2Legend();
    await mapReady;
    if (no2 === idx) showNo2();
  }
  // Cambio di lingua: mesi, scala e fonte con le parole nuove, senza cambiare il mese scelto.
  function no2Texts() {
    if (!no2) return;
    [...$("no2-month").options].forEach((o) => { o.textContent = monthName(o.value); });
    $("no2-attr").textContent = t("no2.attribution") + " " + no2.attribution + ".";
    no2Legend();
  }
  function setupNo2() {
    $("no2-month").addEventListener("change", () => {
      no2Say("");
      const src = map && map.getSource("no2");
      if (src) src.updateImage({ url: no2Url($("no2-month").value) }); else showNo2();
    });
  }
  function setupTint() {
    $("tint").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
      if (tint === b.dataset.tint) return;
      tint = b.dataset.tint;
      $("tint").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      setLayers();
      if (current) draw(false);
    }));
  }

  function setLayers() {
    const w = mode === "world";
    // il livello NO2 e la scelta del colore sono per paese: nella vista mondiale si nascondono
    $("no2-box").hidden = !showsNo2(mode, tint);
    $("tint").hidden = w;
    if (w) hideNo2(); else showNo2();
    ["sites-halo", "sites", "sites-change", "sites-sel-under", "sites-sel"].forEach((id) => map.getLayer(id) && map.setLayoutProperty(id, "visibility", w ? "none" : "visible"));
    ["world-clusters", "world-points"].forEach((id) => map.getLayer(id) && map.setLayoutProperty(id, "visibility", w ? "visible" : "none"));
  }
  async function drawWorld(fit) {
    await mapReady;
    const feats = world.sites.features;
    const max = feats.reduce((m, f) => Math.max(m, f.properties.tco2_y.central), 1);
    const colors = {};
    const bounds = new maplibregl.LngLatBounds();
    const flat = feats.map((f) => {
      const p = f.properties;
      const [, cssVar, mark] = (!p.service && SCHEMES.confidence.items.find((i) => i[0] === p.confidence)) || FALLBACK;
      const m = MARKS[mark];
      bounds.extend(f.geometry.coordinates);
      return { type: "Feature", geometry: f.geometry, properties: {
        id: p.id, country: p.country, _t: p.tco2_y.central, _r: 3 + 14 * Math.sqrt(p.tco2_y.central / max),
        _color: colors[cssVar] || (colors[cssVar] = css(cssVar)), _fo: m.fo, _sw: m.sw } };
    });
    map.getSource("world").setData({ type: "FeatureCollection", features: flat });
    setLayers();
    if (fit && flat.length) map.fitBounds(bounds, { padding: room(), maxZoom: 6 });
    legend();
  }
  function countryName(c) {
    try { return new Intl.DisplayNames([currentLang()], { type: "region" }).of(c) || c; } catch (e) { return c; }
  }
  function describeWorld(w) {
    $("mt").textContent = n2.format(w.total_mtco2_y.central);
    $("mt-range").textContent = t("headline.range", spanOf(w.total_mtco2_y, n2));
    $("mt-unit").dataset.i18n = "unit.mtYear";          // un territorio piccolo l'aveva messa in tonnellate
    $("mt-unit").textContent = t("unit.mtYear");
    $("mt-span").replaceChildren(spanBar(w.total_mtco2_y, w.total_mtco2_y.high));
    title(null);
    $("mt-idle").hidden = true;
    $("mt-zone").textContent = "";
    $("mt-basis").textContent = t("headline.world", { n: n0.format(w.countries_done) });
    $("mt-reliability").textContent = t("world.reliability", { n: n0.format(w.countries_done), cal: n0.format(w.countries_calibrated) });
    ["f-mw", "f-twh"].forEach((id) => { $(id).closest("div").hidden = false; });
    $("f-sites").textContent = n0.format(w.sites);
    $("f-kinds").textContent = t("world.countries", { n: n0.format(w.countries_done) });
    $("f-mw").textContent = n0.format(w.total_it_mw.central) + " MW";
    $("f-mw-range").textContent = spread(w.total_it_mw, n0, "MW");
    $("f-twh").textContent = n2.format(w.total_twh_y.central) + " " + t("unit.twhYear");
    $("f-twh-range").textContent = spread(w.total_twh_y, n2, "TWh");
    const sh = w.reference_share, pf = new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: 1 });
    $("f-world").textContent = pf.format(sh.central);
    $("f-world-note").textContent = t("world.shareNote", { range: pf.format(sh.low) + " – " + pf.format(sh.high),
      twh: n0.format(w.reference.twh), year: w.reference.year });
    $("method").textContent = t("world.method");
    $("calibration").textContent = t("world.calibration", { cal: n0.format(w.countries_calibrated), unc: n0.format(w.countries_uncalibrated) });
    $("verification").textContent = t("world.clusterHint");
    $("updated").textContent = t("updated.text", { date: day(w.generated_at) });
    showFullVersion(w.generated_at);
    const ul = $("sources");
    ul.replaceChildren();
    const li = el("li", w.reference.source + ". " + t("sources.license") + " " + w.reference.license + ", " + t("sources.readAt", { date: day(w.reference.read_at) }) + ". ");
    const a = safeLink(w.reference.url, w.reference.url);
    if (a) li.append(a);
    ul.append(li, el("li", t("world.sourcesNote")));
    // classifica dei paesi: un clic apre il paese
    const ol = $("ranking");
    ol.replaceChildren(...w.ranking.map((r) => {
      const item = el("li"), b = el("button", undefined, "site-row");
      b.type = "button";
      const main = el("span", undefined, "sr-main");
      main.append(el("span", countryName(r.country), "sr-name"),
        el("span", t(r.calibrated ? "world.calibrated" : "world.uncalibrated", { n: n0.format(r.sites) }), "sr-op"));
      const num = el("span", undefined, "sr-num");
      num.append(el("span", n2.format(r.total_mtco2_y.central) + " Mt", "sr-value"), el("span", range(r.total_mtco2_y, n2), "sr-range"));
      b.append(main, num);
      b.addEventListener("click", () => { $("country").value = r.country; $("country").dispatchEvent(new Event("change")); });
      item.append(b);
      return item;
    }));
    const missing = [...w.failed.map((f) => countryName(f.country) + " (" + t("world.failed") + ")"),
      ...w.skipped.map((f) => countryName(f.country) + " (" + t("world.skipped") + ")")];
    $("ranking-missing").textContent = t("world.missingNote") + (missing.length ? " " + t("world.notIncluded", { list: missing.join(", ") }) : "");
  }
  const spanOf = (r, f) => ({ low: f.format(r.low), high: f.format(r.high) });
  // «Data center in Italia» solo dove la frase è scritta nel dizionario: le preposizioni cambiano da paese a paese.
  function title(country, zone) {
    if (zone) { $("page-title").textContent = zone.name ? t(zone.level && zone.level !== "regione" ? "title." + zone.level : "title.zone", { name: zone.name }) : t("title.zoneUnnamed"); return; }
    const k = "title." + country, s = t(k);
    $("page-title").textContent = country && s !== k ? s : t("page.title");
  }
  // La pagina di metodologia mostra i valori di un paese: senza indicazione apre l'Italia.
  function methodologyLink(country) {
    document.querySelectorAll('[data-i18n-href="links.methodologyHref"]').forEach((a) => {
      a.href = t("links.methodologyHref") + (country ? "?paese=" + encodeURIComponent(country) : "");
    });
  }

  function setPanel() {
    const w = mode === "world";
    $("ranking-block").hidden = !w;
    listLabel();
    $("sites-block").hidden = w;
    $("f-world-row").hidden = !w;
    $("f-ci-row").hidden = w;
    $("download-wrap").hidden = w;
    if (w) $("excel-wrap").hidden = true;
    if (w) methodologyLink(null);
    if (w) { fillPlaces(); $("mt-gaps").hidden = true; }
    if (w) $("report-wrap").hidden = true;   // il report è di un paese: nella vista mondiale non ha senso
    // voci di un solo paese: `describe` le riaccende quando si torna a un paese
    if (w) ["f-coverage-row", "f-changes-row", "f-official-row", "compare-box", "regions-box"].forEach((id) => { $(id).hidden = true; });
  }
  async function loadWorld() {
    setState("loading", "state.loadingData", "");
    try {
      const [summary, sites] = await Promise.all([getJson("/api/world/summary"), getJson("/api/world/sites")]);
      closeCard({ fromHash: true });
      mode = "world"; world = { summary, sites }; current = null;
      setPanel();
      describeWorld(summary);
      await drawWorld(true);
      setState(null);
      const url = new URL(window.location.href);
      url.hash = "paese=WORLD";
      if (url.href !== window.location.href) window.history.replaceState(null, "", url);
    } catch (e) {
      closeCard({ fromHash: true });
      setState("error", "state.error", "state.errorText", () => loadWorld());
    }
  }

  async function createMap() {
    try { cfg = await getJson("/api/config"); } catch (e) { /* in assenza di configurazione: tile OSM */ }
    map = new maplibregl.Map({
      container: "map", style: basemapStyle(cfg), center: [12.5, 42.5], zoom: 5, attributionControl: false,
    });
    // Attribuzione sempre aperta, a ogni livello di zoom. Il testo completo di Copernicus sta in «Altri numeri, fonti e dati».
    map.addControl(new maplibregl.AttributionControl({ compact: false, customAttribution: "Copernicus Sentinel" }), "bottom-right");
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-left");
    mapReady = new Promise((resolve) => map.once("load", resolve)).then(() => {
      addSiteLayers();
      addWorldLayers();
      // un'immagine NO2 che non si carica non deve fermare la mappa: il livello risulta non disponibile
      map.on("error", (e) => {
        if (e && e.sourceId === "no2") { hideNo2(); no2Say("no2.failed"); }
      });
      map.on("click", "world-clusters", async (e) => {
        const f = e.features && e.features[0];
        if (!f) return;
        const z = await map.getSource("world").getClusterExpansionZoom(f.properties.cluster_id);
        map.easeTo({ center: f.geometry.coordinates, zoom: z });
      });
      map.on("click", "world-points", (e) => {
        const f = e.features && e.features[0];
        if (!f) return;
        // il sito appartiene a un paese: si carica quello e la scheda si apre dall'indirizzo
        const url = new URL(window.location.href);
        url.hash = "paese=" + f.properties.country + "&sito=" + idToRef(f.properties.id);
        window.history.pushState(null, "", url);
        $("country").value = f.properties.country;
        load(f.properties.country);
      });
      ["world-clusters", "world-points"].forEach((id) => {
        map.on("mouseenter", id, () => { map.getCanvas().style.cursor = "pointer"; });
        map.on("mouseleave", id, () => { map.getCanvas().style.cursor = ""; });
      });
      map.on("click", "sites", (e) => {
        const f = e.features && e.features[0];
        if (f) openSite(f.properties.id);
      });
      // Da tastiera: Invio sulla mappa apre il sito visibile più vicino al centro.
      map.getCanvas().addEventListener("keydown", (e) => {
        if (e.key !== "Enter" || e.repeat) return;
        const c = map.project(map.getCenter());
        let best = null, dist = Infinity;
        map.queryRenderedFeatures({ layers: ["sites"] }).forEach((f) => {
          const q = map.project(f.geometry.coordinates), d = (q.x - c.x) ** 2 + (q.y - c.y) ** 2;
          if (d < dist) { dist = d; best = f; }
        });
        if (best) { e.preventDefault(); openSite(best.properties.id); }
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
    map.once("style.load", () => {
      addSiteLayers(); addWorldLayers(); showNo2();
      if (mode === "world" && world) drawWorld(false); else if (current) draw(false);
    });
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
  const tinted = () => SCHEMES[tint];
  const itemOf = (p) => tinted().items.find((i) => i[0] === tinted().key(p)) || FALLBACK;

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
    return parts.join(", ") || t("site.onsiteNone");     // una centrale di rete accanto non è un generatore del sito
  };

  // ---------- scheda del sito (issue #17) ----------
  let selected = null, returnFocus = null;

  // Forbice disegnata: la barra va dal valore basso al valore alto, la tacca segna il centrale.
  // La posizione della tacca mostra da che parte la forbice è più larga.
  function rangeBar(r, f, unit) {
    const box = el("div", undefined, "rangebar");
    const top = el("p", undefined, "rb-central");
    top.append(el("span", f.format(r.central), "value"), el("span", " " + unit, "unit"));
    const at = r.high > r.low ? (100 * (r.central - r.low)) / (r.high - r.low) : 50;
    const track = el("div", undefined, "rb-track");
    track.setAttribute("aria-hidden", "true");
    const mid = el("span", undefined, "rb-mid");
    mid.style.left = at + "%";
    track.append(mid);
    const dl = el("dl", undefined, "rb-values");
    [["range.low", r.low], ["range.central", r.central], ["range.high", r.high]].forEach(([k, v], i) => {
      const d = el("div"); d.append(el("dt", t(k)), el("dd", f.format(v))); dl.append(d);
      if (i === 1) d.style.left = Math.max(22, Math.min(78, at)) + "%";   // etichetta sotto la tacca, senza urtare le altre
    });
    box.append(top, track, dl);
    return box;
  }

  // Etichetta con lo stesso simbolo della legenda e una riga che dice che cosa significa.
  function tag(cssVar, mark, text, help) {
    const box = el("div", undefined, "tag");
    const head = el("p", undefined, "tag-label");
    head.append(markSvg(cssVar, mark), el("span", text));
    box.append(head, el("p", help, "tag-help"));
    return box;
  }

  // Criticità del sito (issue #82): ogni segnale con il suo simbolo, che cosa significa e dove si legge come colmarlo.
  function criticalityBlock(c, p) {
    const box = el("div", undefined, "crit-block");
    if (!c.signals.length) {
      if (!p.service) box.append(el("p", t("card.critNone"), "note"));     // fuori dalla stima non è «nessuna criticità»
      return box;
    }
    const page = t("legend.critHref");
    c.signals.forEach((x) => {
      const [, cssVar, mark] = SCHEMES.criticality.items.find((i) => i[0] === x.code);
      const vars = { mw: n1.format(x.it_mw || 0), umol: n0.format(x.umol_m2 || 0), months: x.months || 0 };
      const help = t("crit.help." + x.code + (x.code === "combustione" ? (x.mapped ? ".mapped" : ".power") : x.code === "cieco" && x.point ? (p.declared && p.declared.status === "used" ? ".declared" : ".point") : ""), vars);
      const tg = tag(cssVar, mark, t("crit." + x.code), help);
      const a = el("a", t("card.critHow"));
      a.href = page + "#gap-" + x.code;
      tg.append(a);
      box.append(tg);
    });
    return box;
  }

  function facts(rows) {
    const dl = el("dl", undefined, "card-facts");
    rows.forEach(([k, v, sub]) => {
      const d = el("div"), dd = el("dd", v);
      if (sub) dd.append(el("span", sub, "sub"));
      d.append(el("dt", k), dd);
      dl.append(d);
    });
    return dl;
  }

  // Una frase con un valore in evidenza: il segnaposto {v} diventa grassetto, il resto è testo.
  function phrase(key, v, vars) {
    const box = el("p", undefined, "say"), [before, after] = t(key, { ...vars, v: "\u0001" }).split("\u0001");
    box.append(before);
    if (after !== undefined) box.append(el("strong", v), after);
    return box;
  }
  // Ogni blocco dice da dove viene il dato: stimato da noi, misurato dal satellite, dichiarato da una fonte, pubblico.
  const originTag = (origin) => el("span", t("origin." + origin), "origin o-" + origin);
  function heading(key, origin) {
    const h = el("h3", t(key));
    if (origin) h.append(" ", originTag(origin));
    return h;
  }
  function say(key, origin, ...nodes) {
    const box = el("section", undefined, "card-say");
    box.append(heading(key, origin), ...nodes);
    return box;
  }
  const siteName = (p) => p.name || (p.place && p.place.municipality ? t("site.noNameIn", { place: p.place.municipality.name }) : t("site.noName"));
  // Il gestore con la sua provenienza: un nome preso da una fonte non si confonde con quello di OpenStreetMap.
  function operatorText(p) {
    const o = operatorOf(p);
    return o.from ? t("site.operator." + o.from, { name: o.name }) : t("site.noOperator");
  }
  // Dato dichiarato e stima del modello senza quel dato, uno accanto all'altra (issue #167).
  function compareRows(p, rows) {
    const pct = new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: 0 });
    return rows.map((r) => {
      const f = r.what === "power" ? n1 : n0, unit = r.what === "power" ? "MW" : t("unit.mwhYear");
      const box = el("div", undefined, "compare"), size = Math.round(Math.abs(r.change) * 100) / 100;
      box.append(el("p", t("compare." + r.what), "compare-what"), facts([
        [t("compare.declared"), r.declared.toLocaleString(locale(), { maximumFractionDigits: 3 }) + " " + unit],
        [t("compare.estimate"), f.format(r.estimate.central) + " " + unit, t("range.prefix", { range: range(r.estimate, f), unit }) + " · "
          + t("card.confidence", { value: label("confidence", p.estimate_without_declared.confidence) })],
      ]), el("p", t(size === 0 ? "compare.same" : r.change > 0 ? "compare.above" : "compare.below", { pct: pct.format(size) })
        + " " + t(r.inside ? "compare.inside" : "compare.outside"), r.inside ? "note" : "note strong"));
      return box;
    });
  }
  const saidOf = (p, rows) => pick(rows[0].what === "energy" ? p.declared_energy : p.declared, "scope_note");
  // Riquadro: i siti del territorio scelto che hanno un confronto. I dati pubblicati prima della #167 non lo hanno.
  function showComparison(s) {
    const got = section(s, scope()), found = got ? got.sites : [];
    $("compare-box").hidden = !got;
    if (!got) return;
    const have = declaredCounts(scope(), s);            // stessi conteggi della pagina «Cosa manca», sul territorio scelto
    $("compare-have").textContent = t("compare.have", { power: n0.format(have.power), energy: n0.format(have.energy), total: n0.format(have.total) });
    $("compare-count").textContent = found.length ? t("compare.count", { n: n0.format(found.length), total: n0.format(got.total) }) : t("compare.none");
    $("compare-notes").hidden = !found.length;
    $("compare-list").replaceChildren(...found.map(({ p, rows }) => {
      const li = el("li"), b = el("button", siteName(p), "compare-site");
      b.type = "button";
      b.addEventListener("click", () => openSite(p.id, { zoom: true }));
      li.append(b, el("p", operatorText(p), "note"), ...compareRows(p, rows));
      const said = saidOf(p, rows);
      if (said) li.append(el("p", said, "note"));      // l'avvertenza della fonte resta in vista
      return li;
    }));
  }
  // Mese AAAA-MM in parole, es. «ottobre 2013».
  const monthText = (m) => new Intl.DateTimeFormat(locale(), { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(m + "-01T00:00:00Z"));
  // Gestore e apertura da fonti citate (issue #126), ciascuno con il collegamento alla fonte.
  function citedBlock(c) {
    const all = ["operator", "in_service"].flatMap((k) => (c[k] ? [c[k], ...(c[k].others || [])].map((d) => [k, d]) : []));
    const lines = all.map(([k, d]) => {
      const when = k === "in_service" && d.precision !== "esatta" ? "." + d.precision : "";
      const box = phrase("cited." + k + when, k === "in_service" ? monthText(d.value) : d.value);
      if (d.site_link !== "certo") box.append(" " + t("cited.probable"));
      const a = safeLink(d.source_url, d.source_title || t("declared.source"));
      if (a) box.append(" " + t("declared.source") + ": ", a);
      return box;
    });
    return say("card.cited", "decl", ...lines);
  }
  function fold2(key, nodes, open) {
    const d = el("details", undefined, "disclosure card-more");
    d.open = !!open;
    d.append(el("summary", t(key)), ...nodes);
    return d;
  }

  // Sito non ancora in funzione alla data della stima (issue #140): perché è fuori, con la fonte, e dove va la sua potenza.
  function idleText(d) {
    const box = el("div"), date = day(d.scenario_date);
    box.append(el("p", t("say.idle." + d.state), "say"), el("p", d.state === "aperto_dopo"
      ? t("service.opened", { month: monthText(d.opened), date }) : t("service.building", { day: day(d.state_date), date }), "say"));
    if (d.quote) box.append(el("blockquote", d.quote, "card-quote"));
    const a = safeLink(d.source_url, d.source_title || t("declared.source"));
    if (a) { const l = el("p", undefined, "card-link"); l.append(a); box.append(l); }
    if (pick(d, "note")) box.append(el("p", pick(d, "note"), "note"));
    if (d.removed_mw) box.append(el("p", t("service.removed", { mw: n1.format(d.removed_mw) }), "note"));
    return box;
  }

  // Le due superfici, quella disegnata e quella di una fonte: quale usa la stima e perché (issue #199).
  function areaBlock(p) {
    const d = p.documented_area, box = el("section", undefined, "card-block");
    box.append(heading("area.title"), facts([[t("steps.area"), p.footprint_m2 ? n0.format(p.footprint_m2) + " m²" : t("area.none"), ""],
      [t("steps.areaDoc"), n0.format(d.area_m2) + " m²", ""]]),
    el("p", t(d.status === "used" ? "area.used" : "area.reason." + d.reason), "note strong"));
    if (pick(d, "note")) box.append(el("p", pick(d, "note"), "note"));
    if (d.quote) box.append(el("blockquote", d.quote, "card-quote"));
    const a = safeLink(d.source_url, d.source_title || t("declared.source"));
    if (a) {
      const l = el("p", undefined, "card-link");
      l.append(a);
      if (d.published_date) l.append(el("span", " · " + t("declared.published", { date: day(d.published_date) })));
      box.append(l);
    }
    return box;
  }

  // Potenze piccole come quella di una cabina: con un decimale solo diventerebbero zero.
  const mwText = (v) => (v > 0 && v < 1 ? new Intl.NumberFormat(locale(), { maximumSignificantDigits: 2 }) : n1).format(v);
  const saidText = (v) => v.toLocaleString(locale(), { maximumFractionDigits: 3 });     // un dato dichiarato tiene le sue cifre
  const spanText = (r, f) => t("steps.range", { low: f(r.low), high: f(r.high) });
  // Barra di un passo in MW su una scala che parte da zero, uguale per tutti: il rombo è il valore di una fonte non usata.
  function stepBar(r, max, other) {
    const bar = el("div", undefined, "step-bar"), put = (cls, left, width) => {
      const e = el("span", undefined, cls);
      e.style.left = left + "%";
      if (width !== undefined) e.style.width = width + "%";
      bar.append(e);
    };
    bar.setAttribute("aria-hidden", "true");     // i numeri sono scritti accanto
    put("sb-range", (100 * r.low) / max, (100 * (r.high - r.low)) / max);
    put("sb-mid", (100 * r.central) / max);
    if (other) put("sb-other", (100 * other.mw) / max);
    return bar;
  }
  // Potenza di una fonte che la stima non usa: valore e collegamento in vista, il motivo a richiesta (issue #172).
  function unusedPower(p, other) {
    const d = p.declared, box = el("div", undefined, "step-other"), line = el("p", undefined, "say");
    const value = t(other.value, { mw: saidText(other.mw) }), src = safeLink(d.source_url, d.source_title || t("declared.source"));
    line.append(el("span", undefined, "sb-key"), el("strong", value), " " + t(other.limits ? "steps.limit" : "steps.unused") + " ");
    if (src) line.append(src);
    const why = el("details", undefined, "step-why");
    why.dataset.k = "unused";
    why.append(el("summary", t("steps.why")),
      phrase("say.declared", value, { kind: label("declaredKind", d.power_kind), type: label("declaredType", d.value_type), perimeter: label("declaredPerimeter", d.perimeter) }),
      ...declaredView(d, p.calibration).notes.map((k) => el("p", t(k), "note")));
    const role = declaredRole(p);
    box.append(line, ...(role === "say.declared.other" ? [] : [el("p", t(role), "note")]), why);
    return box;
  }
  // Come si arriva al numero, un passo alla volta. Vuoto se il sito è fuori dalla stima.
  function stepsBlock(p) {
    const list = steps(p, current && current.summary), other = unused(p), max = megawattScale(list, other);
    if (!list.length) return other ? say("card.declared", "decl", unusedPower(p, other)) : null;
    const ol = el("ol", undefined, "steps");
    list.forEach((s) => {
      const li = el("li"), head = el("p", undefined, "step-name");
      head.append(el("span", t("steps." + s.key)));
      if (s.origin) head.append(" ", originTag(s.origin));
      li.append(head);
      if (s.value) {
        const f = s.unit === "MW" ? (s.origin === "decl" ? saidText : mwText) : (v) => n0.format(v), unit = s.unit === "MW" ? "MW" : t(s.unit === "t" ? "unit.tYear" : "unit.mwhYear");
        const v = el("p", undefined, "step-value");
        v.append(el("strong", f(s.value.central) + " " + unit), " ", el("span", spanText(s.value, f), "sub"));
        li.append(v);
        if (s.unit === "MW") li.append(stepBar(s.value, max, s.key === "power" ? other : null));
      } else if (s.m2) li.append(el("p", n0.format(s.m2) + " m²", "step-value strong"));
      if (s.how) li.append(el("p", t(s.how, { mw: n1.format(s.mw || 0) }), "note"));
      if (s.key === "power" && other) li.append(unusedPower(p, other));
      if (s.key === "power" && p.declared && p.declared.status === "used") {
        const src = safeLink(p.declared.source_url, p.declared.source_title || t("declared.source"));
        if (src) { const l = el("p", undefined, "note"); l.append(src); li.append(l); }
      }
      ol.append(li);
    });
    return say("steps.title", null, ol);
  }

  // NO2 della zona fra il valore più basso e il più alto dei siti. La frase sotto dice la stessa cosa del disegno.
  function airChart(a, span, limit, caption) {
    const s = airScale(a.umol, span, limit), fig = el("figure", undefined, "chart air-chart");
    if (s) {
      const W = 250, L = 8, X = (at) => L + (at / 100) * (W - 2 * L), svg = svgEl("svg", { viewBox: `0 0 ${W} 74`, "aria-hidden": "true" });
      const text = (x, y, words, cls) => {
        const e = svgEl("text", { x, y, "text-anchor": x < 60 ? "start" : x > W - 60 ? "end" : "middle" }, cls);
        e.textContent = words;
        return e;
      };
      svg.append(svgEl("rect", { x: L, y: 30, width: W - 2 * L, height: 10, rx: 5 }, "ch-frame"),
        svgEl("line", { x1: X(s.limit), x2: X(s.limit), y1: 24, y2: 48 }, "ch-event"),
        svgEl("circle", { cx: X(s.site), cy: 35, r: 7 }, "air-site"),
        text(X(s.site), 16, t("air.here", { v: n0.format(a.umol) }), "ch-label strong"),
        text(X(s.limit), 60, t("air.limit", { v: n0.format(limit) }), "ch-label"),
        text(L, 72, n0.format(s.low), "ch-axis"), text(W - L, 72, n0.format(s.high) + " µmol/m²", "ch-axis"));
      fig.append(svg);
    }
    const cap = el("figcaption");
    cap.append(caption);
    fig.append(cap);
    return fig;
  }
  // Terreno e aria: domande e risposte. Il valore dell'NO2 è della zona, e la scheda lo dice prima che lo si attribuisca al sito.
  function satelliteBlock(p) {
    const seen = seenBy(p), a = airZone(p), g = p.air_station, out = [], ask = (key) => el("h4", t(key), "card-q");
    if (seen) out.push(ask("ask.building"), el("p", t(seen.building), "say"));
    else out.push(el("p", t("say.notRun"), "say"));
    if (a || (g && g.no2_ug_m3 != null)) out.push(ask("ask.air"));
    if (a) {
      const span = airSpan(current ? current.sites.features.map((f) => f.properties) : []);
      const lim = current.summary.criticality.thresholds;
      const line = phrase("say.zone", n0.format(a.umol) + " µmol/m²", { months: lim.air_months });
      line.append(" " + t(a.high ? "say.zone.high" : "say.zone.other", { limit: n0.format(lim.air_loaded_umol_m2) })
        + (span ? " " + t("say.zone.span", { low: n0.format(span.low), high: n0.format(span.high) }) : ""));
      out.push(airChart(a, span, lim.air_loaded_umol_m2, line));
    }
    if (g && g.no2_ug_m3 != null) {
      const line = phrase("say.station", n1.format(g.no2_ug_m3) + " µg/m³", { name: g.name, km: n1.format(g.distance_km), year: g.year });
      const link = safeLink(g.url, "ARPA Lombardia");
      if (link) line.append(" ", link);
      out.push(line);
    }
    if (a) {
      out.push(ask("ask.cause"), el("p", t("say.zone.cause", airCellKm(coords.get(p.id)[1])), "say"));
      const b = el("button", t("air.show"), "button card-ask");
      b.type = "button";
      b.addEventListener("click", () => {
        const c = airCell(coords.get(p.id));
        map.fitBounds([[c[0], c[1]], [c[2], c[3]]], { padding: room(), duration: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 350 });
      });
      out.push(b);
    }
    if (seen && seen.air) out.push(el("p", t(seen.air), "say"));
    const how = el("a", t("ask.co2More"));
    how.href = t("links.methodologyHref") + "#co2";
    const last = el("p", undefined, "note");
    last.append(how);
    out.push(ask("ask.co2"), el("p", t("say.notProof"), "say"), last);
    if (satellite(p) !== "nomeas") out.push(el("p", t("say.copernicus." + satellite(p)), "note"));
    return say("card.seen", satellite(p), ...out);
  }

  // La scheda separa ciò che è stimato, misurato, dichiarato e mancante (issue #113); numeri, grafici e fonti si aprono a richiesta.
  function renderCard(p) {
    $("card-title").textContent = siteName(p);
    $("card-operator").textContent = operatorText(p);
    const body = $("card-body"), v = p.verification;
    const opened = new Set([...body.querySelectorAll("details[open]")].map((d) => d.dataset.k));   // resta aperto ciò che si leggeva
    body.replaceChildren();
    const cf = SCHEMES.confidence.items.find((i) => i[0] === p.confidence) || FALLBACK;

    // un sito smentito vale zero perché escluso dal calcolo: non è una stima di zero emissioni
    // o perché alla data della stima non era ancora in funzione (issue #140)
    const zeroed = outOfEstimate(p);
    const est = say("card.estimated", zeroed ? null : "est", zeroed === "refuted" ? el("p", t("say.zeroed"), "say") : zeroed ? idleText(p.service)
      : rangeBar(p.tco2_y, n0, t("unit.tYear")));
    const rel = el("p", undefined, "card-rel");
    rel.append(markSvg(cf[1], cf[2]), el("span", t("card.confidence", { value: label("confidence", p.confidence) }) + ". " + t("confidenceHelp." + p.confidence)));
    if (!zeroed) est.append(el("p", t("say.calculated"), "say"), rel);
    if (p.change) {
      est.append(el("p", p.change.kind === "nuovo" ? t("changes.cardNew")
        : t("changes.cardStatus", { before: label("status", p.change.status_before) }), "note strong"));
    }
    const path = stepsBlock(p);
    body.append(est, ...(path ? [path] : []), satelliteBlock(p));
    if (p.cited) body.append(citedBlock(p.cited));
    const versus = comparisons(p);
    if (versus.length) {
      body.append(say("compare.title", null, el("p", t("compare.how"), "say"), ...compareRows(p, versus),
        ...(saidOf(p, versus) ? [el("p", saidOf(p, versus), "note")] : []),
        el("p", t("compare.notMeasured"), "note")));
    }
    // I dati che mancano stanno nella pagina «Cosa manca», aperta su questo sito: qui resta il numero (issue #172).
    const lacks = missingOf(p, current && current.summary).length, gone = el("p", undefined, "card-gaps");
    if (lacks) {
      const a = el("a", t("card.gaps", { n: lacks }));
      a.href = "cosa-manca.html" + siteHash(p, current ? current.summary.country : "");
      gone.append(a);
      body.append(gone);
    }

    // --- numeri della stima
    const em = el("section", undefined, "card-block");
    em.append(heading("site.emissions", "est"), rangeBar(p.tco2_y, n0, t("unit.tYear")));
    const pw = el("section", undefined, "card-block");
    pw.append(heading("site.power", "est"), rangeBar(p.it_mw, n1, "MW"));
    // Da dove viene il numero (Fase A): geometria, fattore di calibrazione nazionale, eventuale tetto dichiarato.
    const cb = p.calibration;
    if (cb) {
      pw.append(el("p", t(documentedArea(p) ? "calib.breakdownArea" : "calib.breakdown", { geo: n1.format(cb.geometry_mw), k: n2.format(cb.factor), cal: n1.format(cb.calibrated_mw) }), "note"));
      const { limit } = declaredView(p.declared, cb);
      if (limit) {
        pw.append(el("p", t(limit.key, { cap: n1.format(limit.mw), type: label("declaredType", p.declared && p.declared.value_type) }), "note strong"));
      }
    }
    const numbers = zeroed ? [] : [em, pw];
    if (p.documented_area) numbers.push(areaBlock(p));
    // Potenza dichiarata (issue #5): usata o no, la fonte si mostra sempre, con il motivo se non è usata.
    const d = p.declared;
    if (d) {
      const dec = el("section", undefined, "card-block");
      const view = declaredView(d, p.calibration), mw = n1.format(d.it_mw);
      const scen = ((current && current.summary.declared_power) || {}).reference_date;
      dec.append(heading(view.title));      // il titolo dice già che è un valore dichiarato o annunciato
      dec.append(facts([
        [t("declared.value"), t(view.value, { mw }), label("declaredType", d.value_type) + " · " + label("declaredKind", d.power_kind)],
        [t("declared.perimeter"), label("declaredPerimeter", d.perimeter),
          d.reference_date ? t("declared.referenceDate", { date: day(d.reference_date) }) : t("declared.noDate")],
      ].concat(view.installedUnknown ? [[t("declared.installed"), t("declared.installedUnknown"), scen ? t("declared.atDate", { date: day(scen) }) : ""]] : [],
        d.status === "used" && d.pue ? [[t("declared.pue"), n2.format(d.pue), ""]] : [])));
      view.notes.forEach((k, i) => dec.append(el("p", t(k), i ? "note" : "note strong")));
      const why = pick(d, "scope_note");
      if (why) dec.append(el("p", why, "note"));
      if (d.quote) dec.append(el("blockquote", d.quote, "card-quote"));
      const src = el("p", undefined, "card-link");
      const a = safeLink(d.source_url, d.source_title || t("declared.source"));
      if (a) { src.append(a); if (d.published_date) src.append(el("span", " · " + t("declared.published", { date: day(d.published_date) }))); dec.append(src); }
      (d.others || []).forEach((o) => {      // altre fonti sullo stesso sito, anche in conflitto
        const line = el("p", t("declared.other", { value: t(declaredView(o).value, { mw: n1.format(o.it_mw) }), type: label("declaredType", o.value_type) }) + " ", "note");
        const link = safeLink(o.source_url, o.source_title || t("declared.source"));
        if (link) line.append(link);
        dec.append(line);
      });
      numbers.push(dec);
    }

    // Scenario di sensibilità (issue #103): un'ipotesi nostra, accanto alla stima principale e mai al suo posto.
    const sc = p.sensitivity;
    if (sc) {
      const box = el("section", undefined, "card-block");
      box.append(el("h3", pick(sc, "name")), el("p", t("sensitivity.text", { value: n1.format(sc.it_mw), moved: n1.format(sc.moved_mw) }), "note strong"));
      box.append(facts([
        [t("sensitivity.power"), n1.format(sc.scenario_it_mw.central) + " MW", range(sc.scenario_it_mw, n1)],
        [t("sensitivity.emissions"), n0.format(sc.scenario_tco2_y.central) + " " + t("unit.tYear"), range(sc.scenario_tco2_y, n0)],
      ]), el("p", pick(sc, "reason"), "note"));
      const link = safeLink(sc.source_url, t("sensitivity.source"));
      if (link) { const l = el("p", undefined, "card-link"); l.append(link); box.append(l); }
      numbers.push(box);
    }

    const det = el("section", undefined, "card-block");
    const g = p.onsite_generation;
    const use = el("section", undefined, "card-block");
    use.append(heading("site.energy", p.declared_energy && p.declared_energy.status === "used" ? "decl" : zeroed ? null : "est"), ...(zeroed ? [] : [rangeBar(p.mwh_y, n0, t("unit.mwhYear"))]));
    // Consumo dichiarato dal gestore (issue #126): usato o no, si mostra con la fonte e la nota.
    const de = p.declared_energy;
    if (de && de.energy_mwh) {
      use.append(el("p", t(de.status === "used" ? "energy.used" : "energy.excluded",
        { v: n0.format(de.energy_mwh), year: String(de.year || "?"), pue: de.pue ? n2.format(de.pue) : "?" }), "note strong"));
      if (de.reason) use.append(el("p", t("declaredReason." + de.reason), "note"));
      const why = de.reason === "sito_smentito" ? null : pick(de, "scope_note");
      if (why) use.append(el("p", why, "note"));
      if (de.quote) use.append(el("blockquote", de.quote, "card-quote"));
      const a = safeLink(de.source_url, de.source_title || t("declared.source"));
      if (a) { const l = el("p", undefined, "card-link"); l.append(a); use.append(l); }
    }
    if (!zeroed || (de && de.energy_mwh)) numbers.splice(2, 0, use);
    det.append(heading("card.details", "open"), facts([
      ...(p.ci_g_kwh ? [[t("site.ci"), n0.format(p.ci_g_kwh) + " g CO₂/kWh",
        current && current.summary.carbon_intensity_regional && current.summary.carbon_intensity_regional.performed
          ? t("site.ciRegional") : t("site.ciNational")]] : []),
      [t("site.mappedAs"), label("kind", p.kind), p.footprint_m2 ? n0.format(p.footprint_m2) + " m²" : ""],
    ]));
    // Ciò che non entra nel calcolo sta in un blocco suo: accanto ai dati usati sembrerebbe usato.
    const ctx = el("section", undefined, "card-block");
    ctx.append(heading("card.context"), facts([[t("site.onsite"), g ? onsiteText(g) : t("site.onsiteNone")]]));
    // Modalità personale (issue #73): intensità per zona calcolata in locale da dati non ripubblicabili.
    // Media annua della zona di mercato, pubblicata (issue #81): solo cifre aggregate calcolate da noi.
    const cz = p.ci_zone;
    if (cz) {
      ctx.append(facts([[t("site.ciZone"), n0.format(cz.mean_g_kwh) + " g CO₂/kWh", t("site.ciZoneSub", { zone: cz.zone, year: cz.year })]]));
      ctx.append(el("p", t("note.ciZone"), "note"));
    }
    const pz = !cz && personalZonal && personalZonal.sites && personalZonal.sites[p.id];
    if (pz) {
      ctx.append(facts([[t("site.ciZonal"), n0.format(pz.ci_g_kwh) + " g CO₂/kWh",
        t("site.ciZonalSub", { zone: pz.zone, year: personalZonal.year })]]));
      ctx.append(el("p", t("note.personal"), "note strong"));
    }
    if (g && g.combustion) ctx.append(el("p", t("note.combustion"), "note"));
    if (g && g.nearby_grid_plants) {
      ctx.append(el("p", t("note.gridPlant", { plants: g.nearby_grid_plants.map((c) => c.output || c.source).join(", ") }), "note"));
    }
    if (!g) ctx.append(el("p", t("note.noGenerators"), "note"));
    numbers.push(det, ctx);

    // --- che cosa ha visto il satellite, con i motivi e le serie
    const sat = el("section", undefined, "card-block");
    sat.append(heading("card.seen", satellite(p)));
    if (v) {
      sat.append(facts([
        [t("site.s2"), label("building", v.building.result), pick(v.building, "reason")],
        [t("site.s5p"), label("no2", v.no2.result), pick(v.no2, "reason")],
      ]));
      if (v.note) sat.append(el("p", t("note.attention", { note: pick(v, "note") }), "note"));
    } else {
      sat.append(el("p", t("card.satelliteNone"), "note"));
    }
    sat.append(el("p", t("note.satellite"), "note strong"));
    const views = viewsBlock(p);
    if (views) sat.append(views);
    const charts = el("div", undefined, "card-charts");
    sat.append(charts);
    // Storico della stima fra esecuzioni (issue #10): c'è solo con l'archivio PostGIS.
    const hist = el("section", undefined, "card-block");
    numbers.push(hist);

    const folds = [["card.numbers", numbers], ["card.satellite", [sat]]];
    if (p.criticality) folds.push(["card.crit", [criticalityBlock(p.criticality, p)]]);
    folds.forEach(([k, nodes]) => { const d = fold2(k, nodes, opened.has(k)); d.dataset.k = k; body.append(d); });
    if (v) fillObservations(p.id, charts);
    fillHistory(p.id, hist);

    // Link a OpenStreetMap solo se ha la forma attesa: l'indirizzo arriva dai dati.
    if (/^https:\/\/www\.openstreetmap\.org\/(node|way|relation)\/\d+$/.test(p.osm_url)) {
      const link = el("a", t("site.osmLink"));
      link.href = p.osm_url; link.target = "_blank"; link.rel = "noopener";
      const foot = el("p", undefined, "card-link"); foot.append(link); body.append(foot);
    }
  }

  // ---------- grafici della scheda (issue #57) ----------
  // SVG disegnato qui, senza librerie. I colori stanno in style.css (classi ch-*), così valgono anche in tema scuro.
  // Ogni grafico ha una frase che ne dice il contenuto: chi non vede il disegno legge la stessa informazione.
  const midx = (m) => Number(m.slice(0, 4)) * 12 + Number(m.slice(5, 7)) - 1;   // mese AAAA-MM come numero

  function svgEl(tag, attrs, cls) {
    const e = document.createElementNS(SVG, tag);
    Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, String(v)));
    if (cls) e.setAttribute("class", cls);
    return e;
  }

  // points: [{x, y, ok}]; i punti con ok=false (mese poco osservato) restano visibili ma vuoti e fuori dalla linea.
  // bands: [{x0, x1, text}], hlines: [{y, text}], vline: {x, text}, xTicks: [{x, text}].
  function lineChart({ points, yMin, yMax, yFmt, bands = [], hlines = [], vline = null, xTicks = [], area = null, caption }) {
    // misure vicine alla larghezza reale della scheda, così il testo resta leggibile anche senza ingrandire
    const W = 250, H = 160, L = 30, R = 4, T = 10, B = 22;
    const xs = points.map((p) => p.x).concat(bands.flatMap((b) => [b.x0, b.x1]), vline ? [vline.x] : []);
    let x0 = Math.min(...xs), x1 = Math.max(...xs);
    if (x1 === x0) { x0 -= 1; x1 += 1; }
    const X = (x) => L + ((x - x0) / (x1 - x0)) * (W - L - R);
    const Y = (y) => T + (1 - (Math.min(yMax, Math.max(yMin, y)) - yMin) / (yMax - yMin)) * (H - T - B);
    const fig = el("figure", undefined, "chart");
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": caption });
    svg.append(svgEl("rect", { x: L, y: T, width: W - L - R, height: H - T - B }, "ch-frame"));
    const labels = svgEl("g");   // etichette sopra i dati, aggiunte per ultime
    bands.forEach((b) => {
      const g = svgEl("rect", { x: X(b.x0), y: T, width: Math.max(1, X(b.x1) - X(b.x0)), height: H - T - B }, "ch-band");
      svg.append(g);
      const tx = svgEl("text", { x: (X(b.x0) + X(b.x1)) / 2, y: T + 11, "text-anchor": "middle" }, "ch-label");
      tx.textContent = b.text; labels.append(tx);
    });
    if (area) {   // forbice della stima: area fra basso e alto
      const up = area.map((a) => `${X(a.x)},${Y(a.high)}`), down = area.slice().reverse().map((a) => `${X(a.x)},${Y(a.low)}`);
      svg.append(svgEl("polygon", { points: up.concat(down).join(" ") }, "ch-area"));
    }
    [yMin, yMax].forEach((y) => {
      const tx = svgEl("text", { x: L - 4, y: Y(y) + 4, "text-anchor": "end" }, "ch-axis");
      tx.textContent = yFmt(y); svg.append(tx);
    });
    hlines.forEach((h) => {
      svg.append(svgEl("line", { x1: L, x2: W - R, y1: Y(h.y), y2: Y(h.y) }, "ch-rule"));
      const tx = svgEl("text", { x: W - R - 2, y: Y(h.y) + (h.below ? 11 : -3), "text-anchor": "end" }, "ch-label");
      tx.textContent = h.text; labels.append(tx);
      const ty = svgEl("text", { x: L - 4, y: Y(h.y) + 4, "text-anchor": "end" }, "ch-axis");
      ty.textContent = yFmt(h.y); svg.append(ty);
    });
    xTicks.forEach((k) => {
      svg.append(svgEl("line", { x1: X(k.x), x2: X(k.x), y1: H - B, y2: H - B + 4 }, "ch-tick"));
      const tx = svgEl("text", { x: X(k.x), y: H - 6, "text-anchor": k.anchor || "middle" }, "ch-axis");
      tx.textContent = k.text; svg.append(tx);
    });
    if (vline) {
      svg.append(svgEl("line", { x1: X(vline.x), x2: X(vline.x), y1: T, y2: H - B }, "ch-event"));
      const right = X(vline.x) < W / 2;
      const tx = svgEl("text", { x: X(vline.x) + (right ? 4 : -4), y: H - B - 6, "text-anchor": right ? "start" : "end" }, "ch-label strong");
      tx.textContent = vline.text; labels.append(tx);
    }
    const good = points.filter((p) => p.ok);
    if (good.length > 1) svg.append(svgEl("polyline", { points: good.map((p) => `${X(p.x)},${Y(p.y)}`).join(" ") }, "ch-line"));
    points.forEach((p) => svg.append(svgEl("circle", { cx: X(p.x), cy: Y(p.y), r: p.ok ? 2.2 : 2 }, p.ok ? "ch-dot" : "ch-dot weak")));
    svg.append(labels);
    fig.append(svg, el("figcaption", caption));
    return fig;
  }

  // Etichette degli anni sull'asse: una ogni anno, o ogni due se il periodo è lungo.
  function yearTicks(m0, m1) {
    const y0 = Math.ceil(m0 / 12), y1 = Math.floor(m1 / 12), step = y1 - y0 > 6 ? 2 : 1, out = [];
    for (let y = y0; y <= y1; y += step) out.push({ x: y * 12, text: String(y) });
    return out;
  }

  function ndviChart(o) {
    const pts = o.ndvi.map((p) => ({ x: midx(p.month), y: p.ndvi, ok: p.ok }));
    const th = o.ndvi_thresholds, m0 = pts[0].x, m1 = pts[pts.length - 1].x;
    const caption = t("chart.ndviCaption", {
      n: pts.filter((p) => p.ok).length, from: monthName(o.ndvi[0].month), to: monthName(o.ndvi[o.ndvi.length - 1].month),
    }) + " " + (o.built_since ? t("chart.ndviSince", { month: monthName(o.built_since) }) : t("chart.ndviNoChange"));
    return lineChart({
      points: pts, yMin: Math.min(-0.1, ...pts.map((p) => p.y)), yMax: 1, yFmt: (y) => n2.format(y),
      hlines: [{ y: th.vegetated, text: t("chart.vegetated") }, { y: th.built, text: t("chart.built"), below: true }],
      vline: o.built_since ? { x: midx(o.built_since), text: t("chart.works") } : null,
      xTicks: yearTicks(m0, m1), caption,
    });
  }

  function no2Chart(o) {
    const pts = o.no2_ratio.map((p) => ({ x: midx(p.month), y: p.ratio, ok: p.ok }));
    const ys = pts.map((p) => p.y), w = o.no2_windows;
    const bands = w ? [{ x0: midx(w.before[0]), x1: midx(w.before[1]) + 1, text: t("chart.before") },
      { x0: midx(w.after[0]), x1: midx(w.after[1]) + 1, text: t("chart.after") }] : [];
    const caption = o.no2_change != null
      ? t("chart.no2Caption", { change: (o.no2_change >= 1 ? "+" : "") + n0.format((o.no2_change - 1) * 100), threshold: n0.format((o.no2_increase - 1) * 100) })
      : t("chart.no2NoChange");
    return lineChart({
      points: pts, yMin: Math.min(0.5, ...ys), yMax: Math.max(1.5, ...ys), yFmt: (y) => n1.format(y),
      hlines: [{ y: 1, text: t("chart.background") }], bands,
      // apertura usata dal confronto: entrata in esercizio documentata, oppure inizio dei lavori visto da Sentinel-2
      vline: (o.no2_opened || o.built_since)
        ? { x: midx(o.no2_opened || o.built_since), text: t(o.no2_opened_source === "dichiarata" ? "chart.inService" : "chart.works") } : null,
      xTicks: yearTicks(Math.min(...pts.map((p) => p.x)), Math.max(...pts.map((p) => p.x))), caption,
    });
  }

  // Due immagini dello stesso riquadro, prima dei lavori e recente (issue #185). Il contorno è quello di OpenStreetMap oggi.
  function viewsBlock(p) {
    const v = pair(p), c = current && current.summary.country;
    if (!v || !c) return null;
    const box = el("div", undefined, "card-charts");
    box.append(el("h4", t("views.title")));
    if (v.missing) { box.append(el("p", t("views.missing"), "note")); return box; }
    const row = el("div", undefined, "views");
    [["before", v.before], ["after", v.after]].forEach(([side, date]) => {
      const fig = el("figure"), frame = el("div", undefined, "view"), img = el("img");
      const when = new Date(date + "T12:00:00Z").toLocaleDateString(locale(), { day: "numeric", month: "long", year: "numeric" });
      img.alt = t("views.alt." + side, { day: when });
      img.width = img.height = 100;
      img.loading = "lazy";
      img.addEventListener("error", () => box.replaceChildren(el("h4", t("views.title")), el("p", t("views.missing"), "note")));
      img.src = api("/api/countries/" + encodeURIComponent(c) + "/sites/" + encodeURIComponent(p.id) + "/views/" + encodeURIComponent(date) + ".png");
      const svg = svgEl("svg", { viewBox: "0 0 1000 1000", "aria-hidden": "true" });
      v.outline.forEach((ring) => ["view-edge", "view-line"].forEach((cls) => svg.append(svgEl("polygon", { points: ring.map((q) => q.join(",")).join(" ") }, cls))));
      frame.append(img, svg);
      fig.append(frame, el("figcaption", t("views." + side, { day: when })));
      row.append(fig);
    });
    box.append(row, el("p", t("views.note"), "note"), el("p", t("views.credit", { years: v.years }), "note"));
    return box;
  }

  async function fillObservations(id, box) {
    const c = current && current.summary.country;
    if (!c) return;
    box.append(el("p", t("chart.loading"), "note"));
    let o;
    try {
      o = await getJson("/api/countries/" + encodeURIComponent(c) + "/sites/" + encodeURIComponent(id) + "/observations");
    } catch (e) {
      o = null;
    }
    if (selected !== id) return;   // nel frattempo è stata aperta un'altra scheda
    box.replaceChildren();
    if (!o || (!o.ndvi.length && !o.no2_ratio.length)) { box.append(el("p", t("chart.none"), "note")); return; }
    if (o.ndvi.length) box.append(el("h4", t("chart.ndviTitle")), ndviChart(o));
    if (o.no2_ratio.length) box.append(el("h4", t("chart.no2Title")), no2Chart(o));
    if (o.ndvi.some((p) => !p.ok) || o.no2_ratio.some((p) => !p.ok)) box.append(el("p", t("chart.weak"), "note"));
    if (o.last_month) box.append(el("p", t("chart.lastMonth", { month: monthName(o.last_month) }), "note"));
  }

  let historyOff = false;   // senza archivio l'API risponde 404: non si richiede a ogni scheda
  async function fillHistory(id, box) {
    let rows = null;
    if (!historyOff) {
      try {
        const r = await fetch(api("/api/sites/" + encodeURIComponent(id) + "/history"));
        if (r.ok) rows = await r.json();
        // 404 per un sito sconosciuto è normale; 404 per archivio assente vale per tutti i siti
        else if (r.status === 404) historyOff = (await r.json().catch(() => ({}))).detail !== "Sito sconosciuto";
      } catch (e) {
        rows = null;
      }
    }
    if (selected !== id) return;
    box.replaceChildren(el("h3", t("history.title")));
    // un'esecuzione a zero è quella in cui il sito era fuori dal calcolo: non è una stima e non entra nel grafico
    const all = rows || [];
    rows = rows && all.filter((r) => r.tco2_y.high > 0);
    if (rows && rows.length < all.length) box.append(el("p", t("history.out", { n: all.length - rows.length }), "note"));
    if (!rows) { box.append(el("p", t("history.none"), "note")); return; }
    if (rows.length < 2) { box.append(el("p", t("history.single"), "note")); return; }
    const pts = rows.map((r) => ({ x: Date.parse(r.generated_at), y: r.tco2_y.central, ok: true }));
    const hi = Math.max(...rows.map((r) => r.tco2_y.high));
    const first = rows[0], last = rows[rows.length - 1];
    box.append(lineChart({
      // forma compatta sull'asse (es. «410.000» → «410K»): i valori completi stanno nella frase sotto il grafico
      points: pts, yMin: 0, yMax: hi * 1.05 || 1,
      yFmt: (y) => new Intl.NumberFormat(locale(), { notation: "compact", maximumFractionDigits: 0 }).format(y),
      area: rows.map((r) => ({ x: Date.parse(r.generated_at), low: r.tco2_y.low, high: r.tco2_y.high })),
      xTicks: [{ x: pts[0].x, text: day(first.generated_at), anchor: "start" },
        { x: pts[pts.length - 1].x, text: day(last.generated_at), anchor: "end" }],
      caption: t(historyKey(rows), { n: rows.length, from: day(first.generated_at), to: day(last.generated_at),
        a: n0.format(first.tco2_y.central), b: n0.format(last.tco2_y.central),
        low: n0.format(last.tco2_y.low), high: n0.format(last.tco2_y.high) }),
    }));
  }

  // Indirizzo condivisibile: #paese=IT&sito=way/123. Gli id senza tipo OSM restano come sono.
  const OSM_TYPES = { n: "node", w: "way", r: "relation" };
  const idToRef = (id) => (OSM_TYPES[id[0]] && /^[nwr]\d+$/.test(id) ? OSM_TYPES[id[0]] + "/" + id.slice(1) : id);
  function refToId(ref) {
    const m = /^(node|way|relation)\/(\d+)$/.exec(ref || "");
    if (m) return m[1][0] + m[2];
    return /^[a-z]\w{0,40}$/.test(ref || "") ? ref : null;
  }
  function readHash() {
    const h = new URLSearchParams(window.location.hash.slice(1));
    const v = cleanView(h), c = h.get("paese");
    // il territorio si controlla sui siti caricati: un codice che non c'è si ignora
    if (current && (!c || c === current.summary.country)) Object.assign(v, territory.clean(current.sites.features, v));
    return { country: c, site: refToId(h.get("sito")), view: v };
  }
  function writeHash(id, push) {
    const h = new URLSearchParams();
    if (current) h.set("paese", current.summary.country);
    for (const k of Object.keys(VIEW0)) if (view[k] && view[k] !== VIEW0[k]) h.set(k, view[k]);
    if (id) h.set("sito", idToRef(id));
    const url = new URL(window.location.href);
    url.hash = h.toString().replace(/%2F/g, "/");
    if (url.href === window.location.href) return;
    window.history[push ? "pushState" : "replaceState"](null, "", url);
  }

  function openSite(id, { fromHash = false, zoom = false } = {}) {
    const p = byId.get(id);
    if (!p) return false;
    const card = $("card"), a = document.activeElement;
    // Il fuoco torna all'ultima riga usata, anche se la scheda era già aperta su un altro sito.
    if (a && a !== document.body && !card.contains(a)) returnFocus = a;
    else if (card.hidden) returnFocus = null;
    selected = id;
    renderCard(p);
    card.hidden = false;
    document.body.classList.add("has-card");
    if (window.innerWidth < 1100) toggleList(false, { focus: false });   // non c'è posto per elenco, scheda e NO2 insieme
    card.scrollTop = 0;
    markSelected();
    if (!fromHash) writeHash(id, true);
    // Da un link condiviso il sito può essere fuori vista: la mappa ci si avvicina.
    showBeside(id, fromHash || zoom ? Math.max(map.getZoom(), fromHash ? 11 : 12) : undefined);
    $("card-title").focus({ preventScroll: true });
    return true;
  }

  // Margini coperti da elenco, riquadro e scheda: su schermo largo stanno ai lati, su schermo stretto in basso.
  function room(pad = 40, fallback = true) {
    const m = map.getContainer().getBoundingClientRect(), r = { top: pad, right: pad, bottom: pad, left: pad };
    ["drawer", "panel", "card"].forEach((id) => {
      const e = $(id);
      if (e.hidden) return;
      const b = e.getBoundingClientRect();
      if (!b.width || !b.height) return;
      if (b.width >= m.width - 1) { if (id !== "drawer") r.bottom = Math.max(r.bottom, m.bottom - b.top + pad / 2); }
      else if (b.left - m.left < m.right - b.right) r.left = Math.max(r.left, b.right - m.left + pad / 2);
      else r.right = Math.max(r.right, m.right - b.left + pad / 2);
    });
    // se i margini si mangiano la mappa, si torna al minimo: MapLibre rifiuta margini più grandi della vista
    return !fallback || r.left + r.right < m.width - 80 && r.top + r.bottom < m.height - 80 ? r : { top: pad, right: pad, bottom: pad, left: pad };
  }
  // Porta il sito nella parte di mappa che i riquadri non coprono.
  function showBeside(id, zoom) {
    const m = map.getContainer().getBoundingClientRect(), r = room(16, false), pt = map.project(coords.get(id));
    if (zoom === undefined && pt.x > r.left && pt.x < m.width - r.right && pt.y > r.top && pt.y < m.height - r.bottom) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches || zoom !== undefined;
    map.easeTo({
      center: coords.get(id), zoom: zoom === undefined ? map.getZoom() : zoom, duration: still ? 0 : 350,
      offset: [(r.left - r.right) / 2, (r.top - r.bottom) / 2],
    });
  }

  // ---------- elenco che si apre dalla barra (issue #113) ----------
  function toggleList(open, { focus = true } = {}) {
    const was = !$("drawer").hidden;
    if (open && selected && window.innerWidth < 1100) closeCard();   // vale anche al contrario: uno alla volta
    $("drawer").hidden = !open;
    document.body.classList.toggle("has-list", open);
    $("list-open").setAttribute("aria-expanded", String(open));
    if (!focus || open === was) return;
    if (open) $("list-close").focus(); else $("list-open").focus();
  }
  // Il pulsante dice anche quando la mappa mostra solo una parte dei siti.
  function listLabel() {
    const total = current ? scope().length : 0, n = current ? shown().length : 0;
    $("list-open").textContent = mode === "world" ? t("nav.countries")
      : current && n !== total ? t("nav.sitesFiltered", { n: n0.format(n), total: n0.format(total) }) : t("nav.sites");
  }

  function closeCard({ fromHash = false } = {}) {
    const card = $("card");
    if (card.hidden) return;
    const hadFocus = card.contains(document.activeElement);
    card.hidden = true;
    document.body.classList.remove("has-card");
    selected = null;
    markSelected();
    if (!fromHash) writeHash(null, false);
    if (hadFocus || !fromHash) {
      // la riga da cui si è partiti; se l'elenco si è chiuso, il pulsante che lo riapre; altrimenti la mappa
      const from = returnFocus && returnFocus.isConnected ? returnFocus : null;
      const back = from && from.offsetParent ? from : from && $("drawer").contains(from) ? $("list-open") : map && map.getCanvas();
      if (back) back.focus({ preventScroll: true });
    }
    returnFocus = null;
  }

  // Apre o chiude la scheda secondo l'indirizzo. Un id che non esiste nei dati si ignora.
  function syncFromHash() {
    const h = readHash();
    // Un indirizzo che indica un altro paese (o il mondo) apre quello; la scheda segue dal nuovo caricamento.
    const active = mode === "world" ? "WORLD" : current && current.summary.country;
    if (h.country && h.country !== active && countries.includes(h.country)) {
      $("country").value = h.country;
      openCountry(h.country);
      return;
    }
    if (!current) return;
    if (!h.country || h.country === current.summary.country) setView(h.view, { fromHash: true });
    if (h.site && (!h.country || h.country === current.summary.country) && byId.has(h.site)) {
      if (h.site !== selected) openSite(h.site, { fromHash: true });
    } else if (selected) {
      closeCard({ fromHash: true });
    }
  }

  function legend() {
    const ul = $("legend");
    ul.replaceChildren();
    const feats = mode === "world" && world ? world.sites.features : current ? shown() : [];
    const all = mode === "world" ? feats : current ? scope() : [];
    // solo le classi che esistono in questi dati; i filtri cambiano i conteggi, non le voci
    const cr = current && mode !== "world" ? current.summary.criticality : null, limits = (cr && cr.thresholds) || {};
    const limit = n0.format(limits.air_loaded_umol_m2 || 0), measured = all.some((f) => airZone(f.properties));
    const of = current && mode !== "world" ? neededData(current.summary).length : 0;
    const { items, key: keyOf } = mode === "world" ? SCHEMES.confidence : tinted();   // nel mondo dati e NO2 dei siti non ci sono
    items.filter(([key]) => all.some((f) => keyOf(f.properties) === key)).forEach(([key, cssVar, mark, textKey]) => {
      const li = el("li"), text = el("span", t(textKey, { limit, n: key, of }) + " ");
      text.append(el("span", "(" + n0.format(feats.filter((f) => keyOf(f.properties) === key).length) + ")", "count"));
      li.append(markSvg(cssVar, mark), text);
      ul.append(li);
    });
    $("zone-hint").textContent = mode !== "world" && tint === "known" ? t("known.hint") : t("zone.size") + (measured && mode !== "world"
      ? " " + t("zone.color", { limit, months: limits.air_months }) : "");
  }

  async function draw(fit) {
    await mapReady;
    const feats = shown().slice().sort((a, b) => b.properties.tco2_y.central - a.properties.tco2_y.central);
    const max = feats.length && feats[0].properties.tco2_y.central > 0 ? feats[0].properties.tco2_y.central : 1;
    byId.clear(); coords.clear();
    const colors = {};
    const colorOf = (v) => colors[v] || (colors[v] = css(v));
    const bounds = new maplibregl.LngLatBounds();
    // Le proprietà annidate non sopravvivono al motore della mappa: si passano valori piatti e si tiene l'originale per id.
    const flat = feats.map((f) => {
      const p = f.properties;
      const [, cssVar, mark] = itemOf(p);
      const m = MARKS[mark];
      byId.set(p.id, p); coords.set(p.id, f.geometry.coordinates);
      bounds.extend(f.geometry.coordinates);
      return {
        type: "Feature", geometry: f.geometry,
        properties: {
          id: p.id, _t: p.tco2_y.central, _r: 4 + 22 * Math.sqrt(p.tco2_y.central / max),
          _color: colorOf(cssVar), _edge: colorOf(m.edge || cssVar), _fo: m.fo, _sw: m.sw, _halo: m.halo, _change: !!p.change,
        },
      };
    });
    map.getSource("sites").setData({ type: "FeatureCollection", features: flat });
    // si inquadra il territorio, anche se i filtri dell'elenco ne nascondono dei siti
    if (territory.picked(view)) scope().forEach((f) => bounds.extend(f.geometry.coordinates));
    map.getSource("zone").setData(zoneShape());
    const zone = current.summary.zone;
    if (fit && zone && !territory.picked(view)) map.fitBounds([zone.bbox.slice(0, 2), zone.bbox.slice(2)], { padding: room(16) });
    else if (fit && !bounds.isEmpty()) map.fitBounds(bounds, { padding: room(), maxZoom: 12 });
    legend();
    markSelected();
  }

  // ---------- elenco dei siti (issue #18) ----------
  // Ricerca, filtri e ordinamento valgono per l'elenco, per la mappa e per la legenda, e stanno nell'indirizzo.
  const VIEW0 = { ...territory.NOWHERE, q: "", stato: "", crit: "", aff: "", tipo: "", cambio: "", ordine: "emissioni" };
  const VIEW_VALUES = {
    stato: SCHEMES.verification.items.map((i) => i[0]),
    crit: CRIT_CODES,
    aff: SCHEMES.confidence.items.map((i) => i[0]),
    tipo: ["building", "campus", "point"],
    cambio: ["nuovo", "stato_cambiato"],
    ordine: ["emissioni", "potenza", "nome"],
  };
  const PAGE = 50;
  let view = { ...VIEW0 }, listLimit = PAGE, shownCache = null, typing = null;

  // Valori dell'indirizzo accettati solo se previsti; la ricerca è testo libero, usato solo per confronti.
  function cleanView(h) {
    const v = { ...VIEW0 };
    v.q = (h.get("q") || "").slice(0, 80);
    for (const k of Object.keys(territory.NOWHERE)) v[k] = (h.get(k) || "").slice(0, 80);
    for (const k of ["stato", "crit", "aff", "tipo", "cambio", "ordine"]) if (VIEW_VALUES[k].includes(h.get(k))) v[k] = h.get(k);
    return v;
  }
  const fold = (x) => (x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const statusOf = (p) => (p.verification ? p.verification.status : "non verificabile");

  // Siti del territorio scelto: i filtri dell'elenco lavorano dentro questi.
  const scope = () => territory.inside(current.sites.features, view);
  function shown() {
    if (shownCache) return shownCache;
    const q = fold(view.q.trim());
    shownCache = scope().filter(({ properties: p }) =>
      (!q || fold(siteName(p)).includes(q) || fold(operatorOf(p).name).includes(q)) &&
      (!view.stato || statusOf(p) === view.stato) &&
      (!view.crit || critOf(p).includes(view.crit)) &&
      (!view.aff || p.confidence === view.aff) &&
      (!view.tipo || p.kind === view.tipo) &&
      (!view.cambio || (p.change && p.change.kind === view.cambio)));
    return shownCache;
  }

  // Tonnellate o milioni di tonnellate, secondo la grandezza.
  function tonnes(r) {
    if (r.central >= 1e5) {
      const m = { low: r.low / 1e6, central: r.central / 1e6, high: r.high / 1e6 };
      return { value: n2.format(m.central), range: range(m, n2), unit: t("unit.mtYear") };
    }
    return { value: n0.format(r.central), range: range(r, n0), unit: t("unit.tYear") };
  }

  function fillFilters() {
    const opts = (id, pairs) => {
      const sel = $(id);
      sel.replaceChildren(...pairs.map(([v, text]) => { const o = el("option", text); o.value = v; return o; }));
    };
    opts("f-stato", [["", t("list.all")], ...SCHEMES.verification.items.map((i) => [i[0], label("status", i[0])])]);
    opts("f-crit", [["", t("list.all")], ...CRIT_CODES.map((c) => [c, t("crit." + c)])]);
    opts("f-aff", [["", t("list.all")], ...SCHEMES.confidence.items.map((i) => [i[0], label("confidence", i[0])])]);
    opts("f-tipo", [["", t("list.all")], ...VIEW_VALUES.tipo.map((k) => [k, label("kind", k)])]);
    opts("f-ordine", VIEW_VALUES.ordine.map((k) => [k, t("sort." + k)]));
    opts("f-cambio", [["", t("list.all")], ...VIEW_VALUES.cambio.map((k) => [k, t("changes.kind." + k)])]);
    syncControls();
  }
  function syncControls() {
    if (!typing) $("q").value = view.q;          // durante la digitazione il campo resta di chi scrive
    $("f-stato").value = view.stato; $("f-aff").value = view.aff; $("f-tipo").value = view.tipo; $("f-ordine").value = view.ordine;
    $("f-cambio").value = view.cambio; $("f-crit").value = view.crit;
    const ch = current && current.summary.changes;
    $("f-cambio-box").hidden = !(ch && (ch.new || ch.status_changed)) && !view.cambio;
    const v = current && current.summary.verification;
    $("f-stato-box").hidden = !(v && v.performed) && !view.stato;
    const cr = current && current.summary.criticality;
    $("f-crit-box").hidden = !(cr && cr.performed) && !view.crit;
    $("list-reset").hidden = JSON.stringify({ ...view, ...territory.NOWHERE, ordine: "" }) === JSON.stringify({ ...VIEW0, ordine: "" });
    fillPlaces();
  }

  // Regione, provincia e comune: si vedono solo i livelli che i dati hanno e che ha senso scegliere ora.
  function fillPlaces() {
    const lists = current && mode === "country" ? territory.choices(current.sites.features, view) : {};
    for (const k of Object.keys(territory.NOWHERE)) {
      const sel = $("p-" + k), list = lists[k] || [];
      sel.hidden = !list.length;
      sel.replaceChildren(new Option(t(current && current.summary.zone && k === "regione" ? "place.allZone" : "place.all." + k), ""),
        ...list.map((x) => new Option(x.name + " (" + n0.format(x.n) + ")", x.key)));
      sel.value = view[k];
      sel.classList.toggle("set", !!view[k]);
    }
    $("place-box").hidden = !Object.values(lists).some((x) => x.length);
    const c = current && mode === "country" ? current.summary.country : null;
    document.querySelectorAll(".to-gaps").forEach((a) => { a.href = "cosa-manca.html" + (c ? makeHash(c, ...territory.forGaps(view)) : ""); });
  }
  // Riepilogo mostrato: quello del paese (o della zona dell'installazione), oppure del territorio scelto.
  const inView = () => (territory.picked(view) ? territory.summaryOf(current.summary, current.sites.features, view) : current.summary);

  const collator = () => new Intl.Collator(locale(), { sensitivity: "base" });
  function sorted(feats) {
    const c = collator(), name = (p) => p.name || "\uffff" + siteName(p);      // i siti senza nome in fondo, per Comune
    const by = {
      emissioni: (a, b) => b.properties.tco2_y.central - a.properties.tco2_y.central,
      potenza: (a, b) => b.properties.it_mw.central - a.properties.it_mw.central,
      nome: (a, b) => c.compare(name(a.properties), name(b.properties)),
    }[view.ordine];
    return feats.slice().sort(by);
  }

  function row(p) {
    const li = el("li"), b = el("button", undefined, "site-row");
    b.type = "button";
    b.dataset.id = p.id;
    const main = el("span", undefined, "sr-main");
    main.append(el("span", siteName(p), "sr-name"), el("span", operatorText(p), "sr-op"));
    const cf = SCHEMES.confidence.items.find((i) => i[0] === p.confidence) || FALLBACK;
    const rel = el("span", undefined, "sr-rel");
    const num = el("span", undefined, "sr-num"), out = outOfEstimate(p);
    if (out) {
      num.append(el("span", t("list.out"), "sr-range"));
    } else {
      rel.append(markSvg(cf[1], cf[2]), el("span", t("card.confidence", { value: label("confidence", p.confidence) })));
      main.append(rel);
      num.append(el("span", n0.format(p.tco2_y.central) + " t", "sr-value"), el("span", range(p.tco2_y, n0), "sr-range"));
    }
    b.append(main, num);
    b.addEventListener("click", () => openSite(p.id, { zoom: true }));
    li.append(b);
    return li;
  }

  function renderList() {
    if (!current) return;
    const feats = sorted(shown()), total = scope().length;
    const ul = $("site-list");
    ul.replaceChildren(...feats.slice(0, listLimit).map((f) => row(f.properties)));
    const more = feats.length - listLimit;
    $("list-more").hidden = more <= 0;
    $("list-more").textContent = t("list.more", { n: n0.format(Math.min(PAGE, Math.max(more, 0))) });
    const sum = tonnes(subtotal(feats, current.summary, outsideOf(feats, current.sites.features, current.summary)));
    $("list-count").textContent = t("list.count", { shown: n0.format(feats.length), total: n0.format(total) });
    $("list-sum").textContent = feats.length ? t("list.sum", sum) : t(current.summary.sites || !current.summary.zone ? "list.empty" : "zone.empty");
    listLabel();
    markSelected();
  }

  // Cambio di ricerca o filtri: elenco, mappa, legenda e indirizzo insieme.
  function setView(next, { fromHash = false } = {}) {
    const changed = JSON.stringify(next) !== JSON.stringify(view);
    const moved = JSON.stringify(territory.only(next)) !== JSON.stringify(territory.only(view));
    view = next; shownCache = null;
    if (changed) listLimit = PAGE;                       // tornare indietro senza cambiare filtri non accorcia l'elenco
    syncControls();
    if (!current || !changed) return;
    if (moved) {
      if (selected && !shown().some((f) => f.properties.id === selected)) closeCard({ fromHash: true });
      describe(inView());
    }
    renderList();
    draw(moved);
    if (!fromHash) writeHash(selected, moved);           // un territorio è una tappa: «Indietro» torna al precedente
  }

  function setupList() {
    for (const k of Object.keys(territory.NOWHERE)) {
      $("p-" + k).addEventListener("change", (e) => {
        if (current) setView({ ...view, ...territory.choose(current.sites.features, view, k, e.target.value) });
      });
    }
    $("q").addEventListener("input", () => {
      clearTimeout(typing);
      typing = setTimeout(() => { typing = null; setView({ ...view, q: $("q").value.slice(0, 80) }); }, 150);
    });
    [["f-stato", "stato"], ["f-crit", "crit"], ["f-aff", "aff"], ["f-tipo", "tipo"], ["f-cambio", "cambio"], ["f-ordine", "ordine"]].forEach(([id, k]) => {
      $(id).addEventListener("change", () => setView({ ...view, [k]: $(id).value }));
    });
    $("list-reset").addEventListener("click", () => { setView({ ...VIEW0, ...territory.only(view), ordine: view.ordine }); $("q").focus(); });
    $("list-more").addEventListener("click", () => {
      const first = listLimit;
      listLimit += PAGE;
      renderList();
      const next = $("site-list").children[first];
      if (next) next.querySelector("button").focus();
    });
    $("list-search").addEventListener("submit", (e) => e.preventDefault());
  }

  // Forbice accanto a un totale. Se basso e alto coincidono il valore è un riferimento fissato, non una stima.
  const spread = (r, f, unit) => (r.low === r.high ? "" : t("range.prefix", { range: range(r, f), unit }));

  // Zona dell'installazione (issue #115): il riquadro non segue i confini, quindi si dice quanti siti sono di ogni regione.
  function zoneText(s) {
    const z = s.zone, pf = new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: 1 });
    if (!s.sites) return t("zone.empty");
    const by = (z.by_region || []).map((r) => r.label + " " + n0.format(r.sites)).join(", ");
    return (by ? t("zone.byRegion", { list: by }) : t("zone.box"))
      + (z.national.share === null ? "" : " " + t("zone.share", { share: pf.format(z.national.share) }));
  }

  function describe(s) {
    // una zona piccola sta sotto il centesimo di milione di tonnellate: si passa alle tonnellate
    const part = s.zone || s.territory;                 // una parte del paese, non il totale calibrato
    const small = !!part && s.total_mtco2_y.central < 0.1;
    const mt = small ? { low: s.total_mtco2_y.low * 1e6, central: s.total_mtco2_y.central * 1e6, high: s.total_mtco2_y.high * 1e6 } : s.total_mtco2_y;
    $("mt").textContent = (small ? n0 : n2).format(mt.central);
    $("mt-unit").dataset.i18n = small ? "unit.tYear" : "unit.mtYear";
    $("mt-unit").textContent = t($("mt-unit").dataset.i18n);
    const k = s.sites_by_kind || {};
    $("mt-range").textContent = t("headline.range", spanOf(mt, small ? n0 : n2));
    const idle = ((s.service || {}).not_in_service || []).length;
    $("mt-idle").hidden = !idle;
    $("mt-idle").textContent = idle ? t("headline.idle", { n: n0.format(idle), date: day(s.service.reference_date) }) : "";
    // un riquadro senza siti, o con i soli siti fuori dal calcolo, non è una stima di zero emissioni
    const none = !!part && (!s.sites || !(s.total_mtco2_y.high > 0));
    if (none) $("mt").textContent = "–";
    $("mt-span").replaceChildren(...(none ? [] : [spanBar(mt, mt.high)]));
    showRegions(s);
    ["mt-estimate", "mt-basis"].forEach((id) => { $(id).hidden = none; });
    title(s.country, part);
    $("mt-zone").textContent = s.zone ? zoneText(s) : s.territory && s.territory.share !== null
      ? (s.territory.boxed ? t("zone.box") + " " : "") + t("zone.share", { share: new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: 1 }).format(s.territory.share) }) : "";
    $("mt-gaps").hidden = !s.territory;
    // le lacune non hanno il livello della provincia: il collegamento dice che si apre la regione
    const gapsLink = $("mt-gaps").firstElementChild;
    gapsLink.dataset.i18n = view.regione && view.provincia && !view.comune ? "place.gapsRegion" : "place.gaps";
    gapsLink.textContent = t(gapsLink.dataset.i18n);
    $("download").dataset.i18n = s.territory ? "links.downloadAll" : "links.download";
    $("download").textContent = t($("download").dataset.i18n);
    showExcel(s.country);
    showComparison(s);
    $("mt-basis").textContent = t(!s.national_it_mw_reference ? "headline.uncalibrated" : part ? "headline.part" : "headline.calibrated");
    $("mt-reliability").textContent = none ? "" : t(!s.national_it_mw_reference ? "reliability.uncalibrated"
      : part ? "reliability.zone" : "reliability.calibrated");
    ["f-mw", "f-twh"].forEach((id) => { $(id).closest("div").hidden = none; });
    $("f-sites").textContent = n0.format(s.sites);
    $("f-kinds").textContent = ["building", "campus", "point"]
      .filter((kind) => k[kind]).map((kind) => t("facts.kind." + kind, { n: n0.format(k[kind]) })).join(" · ");
    const mwf = s.total_it_mw.central < 10 ? n1 : n0;
    $("f-mw").textContent = mwf.format(s.total_it_mw.central) + " MW";
    $("f-mw-range").textContent = spread(s.total_it_mw, mwf, "MW") || (s.national_it_mw_reference && !part ? t("facts.mwReference") : "");
    // un territorio con pochi siti sta sotto il centesimo di TWh: si passa ai GWh
    const gwh = s.total_twh_y.central < 0.1, e = s.total_twh_y;
    const energy = gwh ? { low: e.low * 1000, central: e.central * 1000, high: e.high * 1000 } : e;
    $("f-twh").textContent = (gwh ? n1 : n2).format(energy.central) + " " + t(gwh ? "unit.gwhYear" : "unit.twhYear");
    $("f-twh-range").textContent = spread(energy, gwh ? n1 : n2, gwh ? "GWh" : "TWh");
    // Consumi nazionali stimati da fonti ufficiali (issue #158): valgono per tutto il paese e non entrano nel calcolo.
    const official = part ? [] : s.national_consumption || [];
    $("f-official-row").hidden = !official.length;
    $("f-official").replaceChildren(...official.flatMap((c) => {
      const asWritten = (x) => x.toLocaleString(locale());                 // le cifre della fonte, senza decimali aggiunti
      const twh = c.twh.low === c.twh.high ? asWritten(c.twh.low) : asWritten(c.twh.low) + "–" + asWritten(c.twh.high);
      const src = el("span", t("facts.officialPerimeter", { perimeter: pick(c, "perimeter") }) + " ", "sub");
      src.append(safeLink(c.source_url, pick(c, "source_title")) || el("span", pick(c, "source_title")),
        ", " + pick(c, "license") + ", " + t("sources.readAt", { date: day(c.read_at) }) + ".");
      return [el("span", t("facts.officialValue", { twh, year: c.year }), "value"), src];
    }));
    // Cambi rispetto all'esecuzione precedente (issue #10).
    const ch = s.changes;
    $("f-changes-row").hidden = !ch;
    if (ch) {
      $("f-changes").textContent = t(ch.gone ? "changes.value" : "changes.valueZone", { new: n0.format(ch.new), changed: n0.format(ch.status_changed), gone: ch.gone ? n0.format(ch.gone.length) : "" });
      $("f-changes-note").textContent = ch.previous_generated_at ? t("changes.since", { date: day(ch.previous_generated_at) }) : "";
    }
    // Copertura di OSM (issue #21): limite dichiarato, non una correzione della stima.
    const cov = s.coverage;
    $("f-coverage-row").hidden = !cov || !cov.known;
    if (cov && cov.known) {
      $("f-coverage").textContent = t("facts.coverageValue", { mapped: n0.format(cov.presente), known: n0.format(cov.known) });
      const src = (cov.sources || []).map((x) => x.name + " " + day(x.read_at)).join(", ");
      $("f-coverage-note").textContent = t(cov.generic_checked === false ? "facts.coverageNoteUnchecked" : "facts.coverageNote", { generic: n0.format(cov.generico), absent: n0.format(cov.assente), sources: src });
    }
    $("f-ci").textContent = n0.format(s.carbon_intensity_g_kwh) + " g CO₂/kWh";
    const rc = s.carbon_intensity_regional;
    $("f-ci-note").textContent = t("facts.ciNote", { year: s.carbon_intensity_year })
      + "; " + (rc && rc.performed ? t("facts.ciRegional", { year: rc.reference_year }) : t("facts.ciSame"));
    $("method").textContent = pick(s, "method_note");
    $("calibration").textContent = s.national_it_mw_reference
      ? t(part ? "calibration.zone" : "calibration.text", { ref: n0.format(s.national_it_mw_reference), raw: n0.format(s.raw_it_mw_from_geometry), k: n2.format(s.calibration_factor_k) })
        + (s.unattributed_it_mw ? " " + t("calibration.unattributed", { mw: n1.format(s.unattributed_it_mw), n: (s.sites_capped || []).length, m: idle }) : "")
      : t("calibration.none");
    if (s.outside_mainland) $("calibration").textContent += " " + t("calibration.outside", { n: n0.format(s.outside_mainland) });
    const v = s.verification || { performed: false };
    $("verification").textContent = v.performed ? verificationText(v) : t("verification.none");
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
    $("download").href = api("/api/countries/" + encodeURIComponent(s.country) + "/download", ".zip");
    methodologyLink(s.country);
    $("report-link").href = "report.html?paese=" + encodeURIComponent(s.country) + "&lang=" + currentLang();
    loadReportLink(s.country);
    showFullVersion(s.generated_at);
  }

  // Versione statica (issue #87): i dati sono un'istantanea, la data si dice in evidenza.
  // Il file Excel è della regione, anche con una provincia o un comune scelti: il collegamento ne dice il nome.
  function showExcel(country) {
    const region = territory.regionOf(current.sites.features, view), file = territory.excelFile(country, region, currentLang());
    $("excel-wrap").hidden = !file;
    if (!file) return;
    $("excel").href = api(file.path, ".xlsx");
    $("excel").download = file.name;
    $("excel").textContent = t("links.excel", { region: region.name });
  }

  // CO₂ stimata per regione: si vede sul paese intero, perché dentro un territorio non c'è niente da confrontare.
  function showRegions(s) {
    const all = current.sites.features, { rows, max, lost } = regionTotals(all, current.summary);
    $("regions-box").hidden = !!s.territory || rows.length < 2;
    if ($("regions-box").hidden) return;
    const k = (x) => (x < 1e4 ? n1 : n0).format(x / 1000);
    $("regions-reliability").textContent = t(current.summary.national_it_mw_reference ? "regions.reliability" : "headline.uncalibrated");
    $("region-bars").replaceChildren(...rows.map((r) => {
      const li = el("li"), b = el("button"), head = el("span", undefined, "rg-head");
      b.type = "button";
      head.append(el("b", r.name), el("span", r.none ? t("regions.none") : t("regions.row", { v: k(r.tco2.central), low: k(r.tco2.low), high: k(r.tco2.high) })));
      b.append(head, ...(r.none ? [] : [spanBar(r.tco2, max)]));
      b.addEventListener("click", () => {
        setView({ ...view, ...territory.choose(all, { ...territory.NOWHERE }, r.level, r.key) });
        $("p-" + r.level).focus();                     // l'elenco sparisce: il fuoco passa alla scelta appena fatta
      });
      li.append(b);
      return li;
    }));
    $("regions-lost").hidden = !lost;
    $("regions-lost").textContent = lost ? t("regions.lost", { n: n0.format(lost) }) : "";
  }

  function showFullVersion(date) {
    $("full-version").hidden = !isStatic;
    $("full-updated").textContent = t("full.updated", { date: day(date) });
  }

  // Il report si collega solo se una persona lo ha approvato (issue #23): una bozza non si propone a chi legge.
  function loadReportLink(country) {
    const lang = currentLang();
    $("report-wrap").hidden = true;
    getJson("/api/countries/" + encodeURIComponent(country) + "/report?lang=" + lang)
      .then((rep) => {   // nel frattempo si può essere cambiato paese, vista o lingua
        if (current && current.summary.country === country && currentLang() === lang) $("report-wrap").hidden = !rep.public;
      })
      .catch(() => { /* nessun report per questo paese */ });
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
    const r = await fetch(api(url));
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }

  async function load(country) {
    setState("loading", "state.loadingData", "");
    try {
      const base = "/api/countries/" + encodeURIComponent(country);
      const [summary, sites] = await Promise.all([getJson(base + "/summary"), getJson(base + "/sites")]);
      current = { summary, sites };
      // dati personali (issue #73): ci sono solo se calcolati in locale; un'istanza pubblica risponde sempre 404
      personalZonal = null;
      getJson(base + "/personal/zonal").then((d) => { personalZonal = d; if (selected && byId.has(selected)) renderCard(byId.get(selected)); })
        .catch(() => { personalZonal = null; });
      mode = "country"; setPanel(); if (map) setLayers();
      loadNo2(country);
      shownCache = null; listLimit = PAGE;
      const h = readHash();
      view = !h.country || h.country === country ? h.view : { ...VIEW0 };
      syncControls();
      describe(inView()); renderList(); await draw(true);
      setState(null);
      syncFromHash();
      if (!selected && window.location.hash) writeHash(null, false);   // id inesistente o altro paese: indirizzo ripulito
      if (!summary.sites) setState("empty", "state.noSites", summary.zone ? "state.noSitesZone" : "state.noSitesText");
    } catch (e) {
      current = null;
      closeCard({ fromHash: true });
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

  // Schermo stretto: il riquadro sta in basso e mostra totale e NO2; colori, legenda e resto si aprono a richiesta.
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
    const bar = $("topbar");
    new ResizeObserver(() => document.documentElement.style.setProperty("--top-h", bar.getBoundingClientRect().height + "px")).observe(bar);
  }

  // Nomi dei paesi nella lingua scelta.
  let countries = [];
  const openCountry = (c) => (c === "WORLD" ? loadWorld() : load(c));
  function fillCountries() {
    const select = $("country"), value = select.value;
    const names = new Intl.DisplayNames([currentLang()], { type: "region" });
    select.replaceChildren(...countries.map((c) => { const o = el("option", c === "WORLD" ? t("world.option") : names.of(c) || c); o.value = c; return o; }));
    if (value) select.value = value;
    $("country-box").hidden = countries.length < 2;
  }

  // Cambio di lingua: testi fissi (in setLang), formati, testi calcolati, nomi dei paesi, etichette dello sfondo.
  async function changeLang(l) {
    if (l === currentLang()) return;
    try { await setLang(l); } catch (e) { return; }
    formats();
    fillCountries();
    if (lastState && lastState[0] !== null) setState(...lastState);
    if (mode === "world" && world) describeWorld(world.summary);
    else if (current) describe(inView());
    if (selected && byId.has(selected)) renderCard(byId.get(selected));
    fillFilters();
    renderList();
    listLabel();
    no2Texts();
    legend();
    if (map) restyle();
  }

  (async function init() {
    try { await setLang(pickLang(), { remember: false }); } catch (e) { /* dizionario non raggiungibile: restano i testi italiani dell'HTML */ }
    formats();
    document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => changeLang(b.dataset.lang)));
    setupSheet();
    $("card-close").addEventListener("click", () => closeCard());
    fillFilters();
    setupList();
    setupNo2();
    setupTint();
    document.addEventListener("keydown", (e) => { if (e.key !== "Escape") return;
      if (selected) { e.preventDefault(); closeCard(); } else if (!$("drawer").hidden) { e.preventDefault(); toggleList(false); }
    });
    $("list-open").addEventListener("click", () => toggleList($("drawer").hidden));
    $("list-close").addEventListener("click", () => toggleList(false));
    window.addEventListener("popstate", syncFromHash);
    window.addEventListener("hashchange", syncFromHash);
    setState("loading", "state.loadingMap", "");
    await createMap();
    const select = $("country");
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
    // Vista mondiale se run_all ha prodotto il riepilogo: è anche la vista iniziale.
    let hasWorld = false;
    try { await getJson("/api/world/summary"); hasWorld = true; } catch (e) { /* un solo paese: niente vista mondiale */ }
    countries = hasWorld ? ["WORLD", ...list] : list;
    fillCountries();
    select.addEventListener("change", () => {
      closeCard(); view = { ...VIEW0 };
      // L'indirizzo segue la scelta prima del caricamento: altrimenti a fine lettura riaprirebbe il paese di prima.
      const url = new URL(window.location.href);
      url.hash = "paese=" + select.value;
      window.history.replaceState(null, "", url);
      openCountry(select.value);
    });
    const wanted = readHash().country;
    openCountry((select.value = countries.includes(wanted) ? wanted : hasWorld ? "WORLD" : list.includes("IT") ? "IT" : list[0]));
  })();
})();
