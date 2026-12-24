/* Mappa dei data center. I testi che arrivano da OpenStreetMap (nome, operatore)
   sono scritti da chiunque: entrano nella pagina solo come testo, mai come HTML.
   Sfondo: MapLibre con tile vettoriali PMTiles serviti in proprio, oppure i tile OSM in sviluppo.
   I colori non sono scritti qui: si leggono dalle proprietà CSS di style.css.
   Nemmeno i testi: stanno in i18n/it.json e i18n/en.json (vedi i18n.js). */
import * as maplibregl from "./vendor/maplibre/maplibre-gl.mjs";
import { currentLang, locale, pickLang, setLang, t } from "./i18n.js";
import { api, asset, isStatic } from "./api.js";
import { declaredView } from "./declared.js";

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
  };

  // Due letture della stessa mappa: quanto è solida la stima, e che cosa ha visto il satellite.
  // Ogni voce: chiave nei dati, proprietà CSS del colore, forma, chiave del testo della legenda.
  const SCHEMES = {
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
        ["sottostimato", "--cr-sottostimato", "alone", "legend.crit.sottostimato"],
        ["smentito", "--cr-smentito", "vuoto", "legend.crit.smentito"],
        ["combustione", "--cr-combustione", "pieno", "legend.crit.combustione"],
        ["aria", "--cr-aria", "anello", "legend.crit.aria"],
        ["cieco", "--cr-cieco", "tenue", "legend.crit.cieco"],
        ["nessuna", "--cr-nessuna", "fioco", "legend.crit.nessuna"],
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
    if (!map || !map.getLayer("sites-sel")) return;
    map.setFilter("sites-sel-under", selFilter());
    map.setFilter("sites-sel", selFilter());
  }

  // ---------- vista mondiale (issue #9) ----------
  // I siti di tutti i paesi elaborati in una sorgente raggruppata da MapLibre: a bassa scala i cerchi vicini
  // diventano un solo gruppo, che si apre avvicinandosi. Un clic su un sito apre il suo paese e la sua scheda.
  let mode = "country", world = null;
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
  function showNo2() {
    hideNo2();
    if (!map || !no2 || !$("no2-on").checked || mode !== "country") return;
    const [w, s, e, n] = no2.bbox;
    map.addSource("no2", { type: "image", url: no2Url($("no2-month").value), coordinates: [[w, n], [e, n], [e, s], [w, s]] });
    // sotto i cerchi dei siti, così restano cliccabili e leggibili
    map.addLayer({ id: "no2", type: "raster", source: "no2", paint: { "raster-opacity": Number($("no2-opacity").value), "raster-fade-duration": 0 } },
      map.getLayer("sites-halo") ? "sites-halo" : undefined);
  }
  function no2Off(message) {
    $("no2-on").checked = false;
    $("no2-on").disabled = !no2;
    $("no2-controls").hidden = true;
    $("no2-status").textContent = message || "";
    hideNo2();
  }
  // Legenda: la stessa scala e la stessa opacità crescente dell'immagine, con unità, periodo e fonte.
  function no2Legend() {
    const box = $("no2-legend");
    box.replaceChildren();
    const st = no2.stops, max = st[st.length - 1][0];
    const rgba = (v, c) => {
      const a = (no2.min_alpha + (255 - no2.min_alpha) * Math.min(1, v / no2.alpha_full_at)) / 255;
      return "rgba(" + [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)).join(",") + "," + a.toFixed(2) + ")";
    };
    const bar = el("div", undefined, "no2-bar");
    bar.style.backgroundImage = "linear-gradient(to right, " + st.map(([v, c]) => rgba(v, c) + " " + (100 * v / max) + "%").join(", ") + ")";
    bar.setAttribute("aria-hidden", "true");
    const ticks = el("div", undefined, "no2-ticks");
    st.forEach(([v], i) => ticks.append(el("span", (i === st.length - 1 ? "≥ " : "") + n0.format(v * 1e6))));
    box.append(el("p", t("no2.legendTitle"), "no2-legend-title"), bar, ticks);
    box.setAttribute("aria-label", t("no2.legendAria", { max: n0.format(max * 1e6) }));
  }
  async function loadNo2(country) {
    no2 = null;
    no2Off("");
    $("no2-status").textContent = t("no2.loading");
    let idx = null;
    try { idx = await getJson("/api/countries/" + encodeURIComponent(country) + "/no2"); } catch (e) { idx = null; }
    if (!current || current.summary.country !== country) return;   // nel frattempo si è cambiato paese
    if (!idx || !Array.isArray(idx.months) || !idx.months.length || !Array.isArray(idx.bbox) || idx.bbox.length !== 4) {
      no2Off(t("no2.unavailable"));
      return;
    }
    no2 = idx;
    $("no2-on").disabled = false;
    $("no2-status").textContent = "";
    const sel = $("no2-month");
    sel.replaceChildren(...idx.months.map((m) => { const o = el("option", monthName(m.month)); o.value = m.month; return o; }));
    sel.value = idx.months[idx.months.length - 1].month;
    $("no2-attr").textContent = t("no2.attribution") + " " + idx.attribution + ".";
    no2Legend();
  }
  function setupNo2() {
    $("no2-on").addEventListener("change", () => {
      $("no2-controls").hidden = !$("no2-on").checked;
      showNo2();
    });
    $("no2-month").addEventListener("change", () => {
      const src = map && map.getSource("no2");
      if (src) src.updateImage({ url: no2Url($("no2-month").value) }); else showNo2();
    });
    $("no2-opacity").addEventListener("input", () => {
      if (map && map.getLayer("no2")) map.setPaintProperty("no2", "raster-opacity", Number($("no2-opacity").value));
    });
  }

  function setLayers() {
    const w = mode === "world";
    // il livello NO2 è per paese: nella vista mondiale si nasconde
    $("no2-box").hidden = w;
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
      const [, cssVar, mark] = SCHEMES.confidence.items.find((i) => i[0] === p.confidence) || FALLBACK;
      const m = MARKS[mark];
      bounds.extend(f.geometry.coordinates);
      return { type: "Feature", geometry: f.geometry, properties: {
        id: p.id, country: p.country, _t: p.tco2_y.central, _r: 3 + 14 * Math.sqrt(p.tco2_y.central / max),
        _color: colors[cssVar] || (colors[cssVar] = css(cssVar)), _fo: m.fo, _sw: m.sw } };
    });
    map.getSource("world").setData({ type: "FeatureCollection", features: flat });
    setLayers();
    if (fit && flat.length) map.fitBounds(bounds, { padding: 40, maxZoom: 6 });
    legend();
  }
  function countryName(c) {
    try { return new Intl.DisplayNames([currentLang()], { type: "region" }).of(c) || c; } catch (e) { return c; }
  }
  function describeWorld(w) {
    $("mt").textContent = n2.format(w.total_mtco2_y.central);
    $("mt-range").textContent = range(w.total_mtco2_y, n2) + " Mt";
    $("mt-reliability").textContent = t("world.reliability", { n: n0.format(w.countries_done), cal: n0.format(w.countries_calibrated) });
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
    $("colorby-box").hidden = true;
    $("colorby").value = "confidence";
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
  // La pagina di metodologia mostra i valori di un paese: senza indicazione apre l'Italia.
  function methodologyLink(country) {
    document.querySelectorAll('[data-i18n-href="links.methodologyHref"]').forEach((a) => {
      a.href = t("links.methodologyHref") + (country ? "?paese=" + encodeURIComponent(country) : "");
    });
  }

  function setPanel() {
    const w = mode === "world";
    $("ranking-block").hidden = !w;
    $("sites-block").hidden = w;
    $("f-world-row").hidden = !w;
    $("f-ci-row").hidden = w;
    $("download-wrap").hidden = w;
    if (w) methodologyLink(null);
    if (w) $("report-wrap").hidden = true;   // il report è di un paese: nella vista mondiale non ha senso
    if (w) { $("f-coverage-row").hidden = true; $("f-changes-row").hidden = true; }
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
      setState("error", "state.error", "state.errorText", () => loadWorld());
    }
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
      addWorldLayers();
      // un'immagine NO2 che non si carica non deve fermare la mappa: il livello risulta non disponibile
      map.on("error", (e) => {
        if (e && e.sourceId === "no2") { no2Off(t("no2.failed")); }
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
  function criticalityBlock(c) {
    const box = el("div", undefined, "crit-block");
    box.append(el("h4", t("card.crit")));
    if (!c.signals.length) {
      box.append(el("p", t("card.critNone"), "note"));
      return box;
    }
    const page = t("links.openDataHref");
    c.signals.forEach((x) => {
      const [, cssVar, mark] = SCHEMES.criticality.items.find((i) => i[0] === x.code);
      const vars = { mw: n1.format(x.it_mw || 0), umol: n0.format(x.umol_m2 || 0), months: x.months || 0 };
      const help = t("crit.help." + x.code + (x.code === "combustione" ? (x.mapped ? ".mapped" : ".power") : x.code === "cieco" && x.point ? ".point" : ""), vars);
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

  function renderCard(p) {
    $("card-kind").textContent = label("kind", p.kind) + (p.footprint_m2 ? " · " + n0.format(p.footprint_m2) + " m²" : "");
    $("card-title").textContent = p.name || t("site.noName");
    $("card-operator").textContent = p.operator || t("site.noOperator");
    const body = $("card-body");
    body.replaceChildren();

    const em = el("section", undefined, "card-block");
    em.append(el("h3", t("site.emissions")), rangeBar(p.tco2_y, n0, t("unit.tYear")));
    const pw = el("section", undefined, "card-block");
    pw.append(el("h3", t("site.power")), rangeBar(p.it_mw, n1, "MW"));
    // Da dove viene il numero (Fase A): geometria, fattore di calibrazione nazionale, eventuale tetto dichiarato.
    const cb = p.calibration;
    if (cb) {
      pw.append(el("p", t("calib.breakdown", { geo: n1.format(cb.geometry_mw), k: n2.format(cb.factor), cal: n1.format(cb.calibrated_mw) }), "note"));
      const { limit } = declaredView(p.declared, cb);
      if (limit) {
        pw.append(el("p", t(limit.key, { cap: n1.format(limit.mw), type: label("declaredType", p.declared && p.declared.value_type) }), "note strong"));
      }
    }
    body.append(em, pw);

    const tags = el("section", undefined, "card-block");
    tags.append(el("h3", t("card.trust")));
    const cf = SCHEMES.confidence.items.find((i) => i[0] === p.confidence) || FALLBACK;
    tags.append(tag(cf[1], cf[2], t("card.confidence", { value: label("confidence", p.confidence) }), t("confidenceHelp." + p.confidence)));
    const v = p.verification;
    if (v) {
      const st = SCHEMES.verification.items.find((i) => i[0] === v.status) || FALLBACK;
      tags.append(tag(st[1], st[2], t("card.status", { value: label("status", v.status) }), t("statusHelp." + v.status)));
    }
    body.append(tags);

    // Potenza dichiarata (issue #5): usata o no, la fonte si mostra sempre, con il motivo se non è usata.
    const d = p.declared;
    if (d) {
      const dec = el("section", undefined, "card-block");
      const view = declaredView(d, p.calibration), mw = n1.format(d.it_mw);
      const scen = ((current && current.summary.declared_power) || {}).reference_date;
      dec.append(el("h3", t(view.title)));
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
      body.append(dec);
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
      body.append(box);
    }

    const det = el("section", undefined, "card-block");
    const g = p.onsite_generation;
    if (p.change) {
      det.append(el("p", p.change.kind === "nuovo" ? t("changes.cardNew")
        : t("changes.cardStatus", { before: label("status", p.change.status_before) }), "note strong"));
    }
    det.append(el("h3", t("card.details")), facts([
      [t("site.energy"), n0.format(p.mwh_y.central) + " " + t("unit.mwhYear"), range(p.mwh_y, n0)],
      ...(p.ci_g_kwh ? [[t("site.ci"), n0.format(p.ci_g_kwh) + " g CO₂/kWh",
        current && current.summary.carbon_intensity_regional && current.summary.carbon_intensity_regional.performed
          ? t("site.ciRegional") : t("site.ciNational")]] : []),
      [t("site.mappedAs"), label("kind", p.kind), p.footprint_m2 ? n0.format(p.footprint_m2) + " m²" : ""],
      [t("site.onsite"), g ? onsiteText(g) : t("site.onsiteNone")],
    ]));
    // Modalità personale (issue #73): intensità per zona calcolata in locale da dati non ripubblicabili.
    // Media annua della zona di mercato, pubblicata (issue #81): solo cifre aggregate calcolate da noi.
    const cz = p.ci_zone;
    if (cz) {
      det.append(facts([[t("site.ciZone"), n0.format(cz.mean_g_kwh) + " g CO₂/kWh", t("site.ciZoneSub", { zone: cz.zone, year: cz.year })]]));
      det.append(el("p", t("note.ciZone"), "note"));
    }
    const pz = !cz && personalZonal && personalZonal.sites && personalZonal.sites[p.id];
    if (pz) {
      det.append(facts([[t("site.ciZonal"), n0.format(pz.ci_g_kwh) + " g CO₂/kWh",
        t("site.ciZonalSub", { zone: pz.zone, year: personalZonal.year })]]));
      det.append(el("p", t("note.personal"), "note strong"));
    }
    if (g && g.combustion) det.append(el("p", t("note.combustion"), "note"));
    if (g && g.nearby_grid_plants) {
      det.append(el("p", t("note.gridPlant", { plants: g.nearby_grid_plants.map((c) => c.output || c.source).join(", ") }), "note"));
    }
    if (!g) det.append(el("p", t("note.noGenerators"), "note"));
    body.append(det);

    const sat = el("section", undefined, "card-block");
    sat.append(el("h3", t("card.satellite")));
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
    if (p.criticality) sat.append(criticalityBlock(p.criticality));
    const charts = el("div", undefined, "card-charts");
    sat.append(charts);
    body.append(sat);
    // Storico della stima fra esecuzioni (issue #10): c'è solo con l'archivio PostGIS.
    const hist = el("section", undefined, "card-block");
    body.append(hist);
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
      caption: t("history.caption", { n: rows.length, from: day(first.generated_at), to: day(last.generated_at),
        a: n0.format(first.tco2_y.central), b: n0.format(last.tco2_y.central) }),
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
    return { country: h.get("paese"), site: refToId(h.get("sito")), view: cleanView(h) };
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
    card.scrollTop = 0;
    markSelected();
    if (!fromHash) writeHash(id, true);
    // Da un link condiviso il sito può essere fuori vista: la mappa ci si avvicina.
    showBeside(id, fromHash || zoom ? Math.max(map.getZoom(), fromHash ? 11 : 12) : undefined);
    $("card-title").focus({ preventScroll: true });
    return true;
  }

  // Porta il sito nella parte di mappa che la scheda non copre: a destra su schermo largo, sopra su schermo stretto.
  function showBeside(id, zoom) {
    const c = $("card").getBoundingClientRect(), m = map.getContainer().getBoundingClientRect();
    const narrow = c.width >= m.width - 1;
    const free = narrow ? [m.left, m.top, m.right, c.top] : [c.right, m.top, m.right, m.bottom];   // x0, y0, x1, y1
    const pt = map.project(coords.get(id)), x = pt.x + m.left, y = pt.y + m.top, pad = 32;
    if (zoom === undefined && x > free[0] + pad && x < free[2] - pad && y > free[1] + pad && y < free[3] - pad) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches || zoom !== undefined;
    map.easeTo({
      center: coords.get(id), zoom: zoom === undefined ? map.getZoom() : zoom, duration: still ? 0 : 350,
      offset: [(free[0] + free[2]) / 2 - (m.left + m.right) / 2, (free[1] + free[3]) / 2 - (m.top + m.bottom) / 2],
    });
  }

  function closeCard({ fromHash = false } = {}) {
    const card = $("card");
    if (card.hidden) return;
    const hadFocus = card.contains(document.activeElement);
    card.hidden = true;
    selected = null;
    markSelected();
    if (!fromHash) writeHash(null, false);
    if (hadFocus || !fromHash) {
      const back = returnFocus && returnFocus.isConnected ? returnFocus : map && map.getCanvas();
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
    scheme().items.forEach(([key, cssVar, mark, textKey]) => {
      const li = el("li"), text = el("span", t(textKey) + " ");
      text.append(el("span", "(" + n0.format(feats.filter((f) => scheme().key(f.properties) === key).length) + ")", "count"));
      li.append(markSvg(cssVar, mark), text);
      ul.append(li);
    });
    $("legend-crit").hidden = scheme() !== SCHEMES.criticality;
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
          _color: colorOf(cssVar), _fo: m.fo, _sw: m.sw, _halo: m.halo, _change: !!p.change,
        },
      };
    });
    map.getSource("sites").setData({ type: "FeatureCollection", features: flat });
    if (fit && flat.length) map.fitBounds(bounds, { padding: 40, maxZoom: 12 });
    legend();
    markSelected();
  }

  // ---------- elenco dei siti (issue #18) ----------
  // Ricerca, filtri e ordinamento valgono per l'elenco, per la mappa e per la legenda, e stanno nell'indirizzo.
  const VIEW0 = { q: "", stato: "", crit: "", aff: "", tipo: "", cambio: "", ordine: "emissioni" };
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
    for (const k of ["stato", "crit", "aff", "tipo", "cambio", "ordine"]) if (VIEW_VALUES[k].includes(h.get(k))) v[k] = h.get(k);
    return v;
  }
  const fold = (x) => (x || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const statusOf = (p) => (p.verification ? p.verification.status : "non verificabile");

  function shown() {
    if (shownCache) return shownCache;
    const q = fold(view.q.trim());
    shownCache = current.sites.features.filter(({ properties: p }) =>
      (!q || fold(p.name).includes(q) || fold(p.operator).includes(q)) &&
      (!view.stato || statusOf(p) === view.stato) &&
      (!view.crit || critOf(p).includes(view.crit)) &&
      (!view.aff || p.confidence === view.aff) &&
      (!view.tipo || p.kind === view.tipo) &&
      (!view.cambio || (p.change && p.change.kind === view.cambio)));
    return shownCache;
  }

  // Somma dei siti mostrati con la regola del totale nazionale (pipeline/estimate.py): con la calibrazione
  // la potenza della somma è un dato e la forbice viene solo da carico e PUE; senza, si sommano anche
  // i valori bassi e alti della potenza.
  function subtotal(feats, s) {
    const a = s.assumptions;
    if (!a || !a.load_factor || !a.pue) {   // dati senza ipotesi: somma semplice delle emissioni dei siti
      const tsum = (k) => feats.reduce((acc, f) => acc + f.properties.tco2_y[k], 0);
      return { low: tsum("low"), central: tsum("central"), high: tsum("high") };
    }
    // Sito per sito, perché un sito con PUE dichiarato (issue #5) usa il suo al posto della forbice ipotizzata.
    const cal = !!s.national_it_mw_reference;
    const tco2 = (k) => feats.reduce((acc, f) => {
      const q = f.properties, d = q.declared;
      const pue = d && d.status === "used" && d.pue ? d.pue : a.pue[k];
      const ci = q.ci_g_kwh || s.carbon_intensity_g_kwh;   // intensità del sito: regionale dove c'è (issue #14)
      return acc + (cal ? q.it_mw.central : q.it_mw[k]) * a.load_factor[k] * pue * 8760 * ci / 1000;
    }, 0);
    return { low: tco2("low"), central: tco2("central"), high: tco2("high") };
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
    $("list-reset").hidden = JSON.stringify({ ...view, ordine: "" }) === JSON.stringify({ ...VIEW0, ordine: "" });
  }

  const collator = () => new Intl.Collator(locale(), { sensitivity: "base" });
  function sorted(feats) {
    const c = collator(), name = (p) => p.name || "\uffff";      // i siti senza nome in fondo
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
    main.append(el("span", p.name || t("site.noName"), "sr-name"), el("span", p.operator || t("site.noOperator"), "sr-op"));
    const cf = SCHEMES.confidence.items.find((i) => i[0] === p.confidence) || FALLBACK;
    const rel = el("span", undefined, "sr-rel");
    rel.append(markSvg(cf[1], cf[2]), el("span", t("card.confidence", { value: label("confidence", p.confidence) })));
    main.append(rel);
    const num = el("span", undefined, "sr-num");
    num.append(el("span", n0.format(p.tco2_y.central) + " t", "sr-value"), el("span", range(p.tco2_y, n0), "sr-range"));
    b.append(main, num);
    b.addEventListener("click", () => openSite(p.id, { zoom: true }));
    li.append(b);
    return li;
  }

  function renderList() {
    if (!current) return;
    const feats = sorted(shown()), total = current.sites.features.length;
    const ul = $("site-list");
    ul.replaceChildren(...feats.slice(0, listLimit).map((f) => row(f.properties)));
    const more = feats.length - listLimit;
    $("list-more").hidden = more <= 0;
    $("list-more").textContent = t("list.more", { n: n0.format(Math.min(PAGE, Math.max(more, 0))) });
    const sum = tonnes(subtotal(feats, current.summary));
    $("list-count").textContent = t("list.count", { shown: n0.format(feats.length), total: n0.format(total) });
    $("list-sum").textContent = feats.length ? t("list.sum", sum) : t("list.empty");
    markSelected();
  }

  // Cambio di ricerca o filtri: elenco, mappa, legenda e indirizzo insieme.
  function setView(next, { fromHash = false } = {}) {
    const changed = JSON.stringify(next) !== JSON.stringify(view);
    view = next; shownCache = null;
    if (changed) listLimit = PAGE;                       // tornare indietro senza cambiare filtri non accorcia l'elenco
    syncControls();
    if (!current || !changed) return;
    renderList();
    draw(false);
    if (!fromHash) writeHash(selected, false);
  }

  function setupList() {
    $("q").addEventListener("input", () => {
      clearTimeout(typing);
      typing = setTimeout(() => { typing = null; setView({ ...view, q: $("q").value.slice(0, 80) }); }, 150);
    });
    [["f-stato", "stato"], ["f-crit", "crit"], ["f-aff", "aff"], ["f-tipo", "tipo"], ["f-cambio", "cambio"], ["f-ordine", "ordine"]].forEach(([id, k]) => {
      $(id).addEventListener("change", () => setView({ ...view, [k]: $(id).value }));
    });
    $("list-reset").addEventListener("click", () => { setView({ ...VIEW0, ordine: view.ordine }); $("q").focus(); });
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
    // Cambi rispetto all'esecuzione precedente (issue #10).
    const ch = s.changes;
    $("f-changes-row").hidden = !ch;
    if (ch) {
      $("f-changes").textContent = t("changes.value", { new: n0.format(ch.new), changed: n0.format(ch.status_changed), gone: n0.format(ch.gone.length) });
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
      + (rc && rc.performed ? "; " + t("facts.ciRegional", { year: rc.reference_year }) : "");
    $("method").textContent = pick(s, "method_note");
    $("calibration").textContent = s.national_it_mw_reference
      ? t("calibration.text", { ref: n0.format(s.national_it_mw_reference), raw: n0.format(s.raw_it_mw_from_geometry), k: n2.format(s.calibration_factor_k) })
        + (s.unattributed_it_mw ? " " + t("calibration.unattributed", { mw: n1.format(s.unattributed_it_mw), n: (s.sites_capped || []).length }) : "")
      : t("calibration.none");
    const v = s.verification || { performed: false };
    const crit = s.criticality && s.criticality.performed;
    $("colorby-crit").hidden = !crit;
    // le criticità sono la lettura che chiede attenzione: quando ci sono, la mappa parte da lì
    if (!colorbyTouched) $("colorby").value = crit ? "criticality" : v.performed ? "verification" : "confidence";
    $("colorby-box").hidden = !v.performed;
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
      describe(summary); renderList(); await draw(true);
      setState(null);
      syncFromHash();
      if (!selected && window.location.hash) writeHash(null, false);   // id inesistente o altro paese: indirizzo ripulito
      if (!summary.sites) setState("empty", "state.noSites", "state.noSitesText");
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
  const openCountry = (c) => (c === "WORLD" ? loadWorld() : load(c));
  function fillCountries() {
    const select = $("country"), value = select.value;
    const names = new Intl.DisplayNames([currentLang()], { type: "region" });
    select.replaceChildren(...countries.map((c) => { const o = el("option", c === "WORLD" ? t("world.option") : names.of(c) || c); o.value = c; return o; }));
    if (value) select.value = value;
  }

  // Cambio di lingua: testi fissi (in setLang), formati, testi calcolati, nomi dei paesi, etichette dello sfondo.
  async function changeLang(l) {
    if (l === currentLang()) return;
    try { await setLang(l); } catch (e) { return; }
    formats();
    fillCountries();
    if (lastState && lastState[0] !== null) setState(...lastState);
    if (mode === "world" && world) describeWorld(world.summary);
    else if (current) describe(current.summary);
    if (selected && byId.has(selected)) renderCard(byId.get(selected));
    fillFilters();
    renderList();
    legend();
    if (map) restyle();
  }

  let colorbyTouched = false;
  (async function init() {
    try { await setLang(pickLang(), { remember: false }); } catch (e) { /* dizionario non raggiungibile: restano i testi italiani dell'HTML */ }
    formats();
    document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => changeLang(b.dataset.lang)));
    setupSheet();
    $("card-close").addEventListener("click", () => closeCard());
    fillFilters();
    setupList();
    setupNo2();
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && selected) { e.preventDefault(); closeCard(); } });
    window.addEventListener("popstate", syncFromHash);
    window.addEventListener("hashchange", syncFromHash);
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
    // Vista mondiale se run_all ha prodotto il riepilogo: è anche la vista iniziale.
    let hasWorld = false;
    try { await getJson("/api/world/summary"); hasWorld = true; } catch (e) { /* un solo paese: niente vista mondiale */ }
    countries = hasWorld ? ["WORLD", ...list] : list;
    fillCountries();
    select.addEventListener("change", () => {
      colorbyTouched = false; closeCard(); view = { ...VIEW0 };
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
