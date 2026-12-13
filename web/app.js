/* Mappa dei data center. I testi che arrivano da OpenStreetMap (nome, operatore)
   sono scritti da chiunque: entrano nella pagina solo come testo, mai come HTML.
   Sfondo: MapLibre con tile vettoriali PMTiles serviti in proprio, oppure i tile OSM in sviluppo. */
import * as maplibregl from "./vendor/maplibre/maplibre-gl.mjs";

(function () {
  "use strict";
  const n0 = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 0 });
  const n1 = new Intl.NumberFormat("it-IT", { maximumFractionDigits: 1 });
  const n2 = new Intl.NumberFormat("it-IT", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const KIND = { building: "Edificio", campus: "Campus", point: "Punto" };
  const NEUTRAL = "#8a8f96";

  // Due letture della stessa mappa: quanto è solida la stima, e che cosa ha visto il satellite.
  const SCHEMES = {
    confidence: {
      key: (p) => p.confidence,
      items: [
        ["media", "#1f6f8b", "Edificio mappato: affidabilità media"],
        ["bassa", "#c98a1a", "Solo area del campus: affidabilità bassa"],
        ["molto bassa", NEUTRAL, "Solo un punto: affidabilità molto bassa"],
      ],
    },
    verification: {
      key: (p) => (p.verification ? p.verification.status : "non verificabile"),
      items: [
        ["coerente", "#2e7d5b", "Coerente: impronta costruita, nessuna anomalia NO₂ misurabile"],
        ["sottostimato", "#b4381f", "Sottostimato: NO₂ in aumento dopo l'apertura"],
        ["smentito", "#3a3f45", "Smentito: l'impronta è ancora terreno vegetato"],
        ["non verificabile", NEUTRAL, "Non verificabile dal satellite"],
      ],
    },
  };
  const BUILDING = { compatibile: "impronta costruita", non_costruito: "terreno vegetato", non_verificabile: "non verificabile" };
  const NO2 = { nessuna_anomalia: "nessuna anomalia", anomalia: "in aumento dopo l'apertura", non_verificabile: "non verificabile" };
  const $ = (id) => document.getElementById(id);
  let current = null;

  // Attribuzioni: testo fisso scritto qui, non dati esterni.
  const OSM_ATTR = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>';

  function basemapStyle(cfg) {
    const origin = window.location.origin;
    if (cfg.basemap === "pmtiles") {
      const protocol = new window.pmtiles.Protocol();
      maplibregl.addProtocol("pmtiles", protocol.tile);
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
        layers: window.basemaps.layers("protomaps", window.basemaps.namedFlavor("grayscale"), { lang: "it" }),
      };
    }
    return {
      version: 8,
      sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19, attribution: OSM_ATTR } },
      layers: [{ id: "osm", type: "raster", source: "osm" }],
    };
  }

  let map = null, mapReady = null;
  const byId = new Map();
  const EMPTY = { type: "FeatureCollection", features: [] };

  async function createMap() {
    let cfg = { basemap: "osm" };
    try { cfg = await getJson("/api/config"); } catch (e) { /* in assenza di configurazione: tile OSM */ }
    map = new maplibregl.Map({
      container: "map", style: basemapStyle(cfg), center: [12.5, 42.5], zoom: 5, attributionControl: false,
    });
    // Attribuzione sempre aperta, a ogni livello di zoom.
    map.addControl(new maplibregl.AttributionControl({ compact: false }), "bottom-right");
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    mapReady = new Promise((resolve) => map.on("load", resolve)).then(() => {
      map.addSource("sites", { type: "geojson", data: EMPTY });
      map.addLayer({
        id: "sites", type: "circle", source: "sites",
        layout: { "circle-sort-key": ["-", 0, ["get", "_t"]] },   // i cerchi grandi sotto, i piccoli sopra
        paint: {
          "circle-radius": ["get", "_r"], "circle-color": ["get", "_color"], "circle-opacity": 0.55,
          "circle-stroke-color": ["get", "_color"], "circle-stroke-width": 1,
        },
      });
      map.on("click", "sites", (e) => {
        const f = e.features && e.features[0];
        const p = f && byId.get(f.properties.id);
        if (!p) return;
        new maplibregl.Popup({ maxWidth: "340px" }).setLngLat(f.geometry.coordinates).setDOMContent(popup(p)).addTo(map);
      });
      map.on("mouseenter", "sites", () => { map.getCanvas().style.cursor = "pointer"; });
      map.on("mouseleave", "sites", () => { map.getCanvas().style.cursor = ""; });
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
  const colorOf = (p) => (scheme().items.find((i) => i[0] === scheme().key(p)) || [0, NEUTRAL])[1];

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
    scheme().items.forEach(([key, color, label]) => {
      const li = el("li"), dot = el("span", undefined, "dot"), text = el("span", label + " ");
      dot.style.background = color;
      text.append(el("b", "(" + n0.format(feats.filter((f) => scheme().key(f.properties) === key).length) + ")"));
      li.append(dot, text); ul.append(li);
    });
  }

  async function draw(fit) {
    await mapReady;
    const feats = current.sites.features.slice().sort((a, b) => b.properties.tco2_y.central - a.properties.tco2_y.central);
    const max = feats.length && feats[0].properties.tco2_y.central > 0 ? feats[0].properties.tco2_y.central : 1;
    byId.clear();
    const bounds = new maplibregl.LngLatBounds();
    // Le proprietà annidate non sopravvivono al motore della mappa: si passano valori piatti e si tiene l'originale per id.
    const flat = feats.map((f) => {
      const p = f.properties;
      byId.set(p.id, p);
      bounds.extend(f.geometry.coordinates);
      return {
        type: "Feature", geometry: f.geometry,
        properties: { id: p.id, _t: p.tco2_y.central, _r: 4 + 22 * Math.sqrt(p.tco2_y.central / max), _color: colorOf(p) },
      };
    });
    map.getSource("sites").setData({ type: "FeatureCollection", features: flat });
    if (fit && flat.length) map.fitBounds(bounds, { padding: 40, maxZoom: 12 });
    legend();
  }

  function describe(s) {
    $("mt").textContent = n2.format(s.total_mtco2_y.central);
    $("mt-range").textContent = range(s.total_mtco2_y, n2) + " Mt";
    $("f-sites").textContent = n0.format(s.sites);
    $("f-mw").textContent = n0.format(s.total_it_mw.central) + " MW";
    $("f-twh").textContent = n2.format(s.total_twh_y.central) + " TWh/anno";
    $("f-ci").textContent = n0.format(s.carbon_intensity_g_kwh) + " g CO₂/kWh (" + s.carbon_intensity_year + ")";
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

  async function getJson(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }

  async function load(country) {
    $("status").textContent = "Carico " + country + "…";
    try {
      const base = "/api/countries/" + encodeURIComponent(country);
      const [summary, sites] = await Promise.all([getJson(base + "/summary"), getJson(base + "/sites")]);
      current = { summary, sites };
      describe(summary); draw(true);
      $("status").textContent = "";
    } catch (e) {
      $("status").textContent = "Dati non disponibili per " + country + ".";
    }
  }

  // Se i dati mancano, l'API li sta forse caricando da OpenStreetMap: si aspetta e si riprova.
  async function waitForData() {
    for (;;) {
      let st = { state: "fermo" };
      try { st = await getJson("/api/status"); } catch (e) { /* API non raggiungibile: gestito sotto */ }
      if (st.state !== "in corso") return st;
      $("status").textContent = "Carico i dati da OpenStreetMap: può volerci qualche minuto…";
      await new Promise((r) => setTimeout(r, 3000));
    }
  }

  (async function init() {
    await createMap();
    const select = $("country");
    $("colorby").addEventListener("change", () => { if (current) draw(false); });
    let list = [];
    try { list = await getJson("/api/countries"); } catch (e) { /* gestito sotto */ }
    if (!list.length) {
      const st = await waitForData();
      try { list = await getJson("/api/countries"); } catch (e) { /* gestito sotto */ }
      if (!list.length) {
        $("status").textContent = st.state === "errore"
          ? "Caricamento da OpenStreetMap non riuscito. Riavvia più tardi, oppure esegui la pipeline (vedi README)."
          : "Nessun dato: esegui prima la pipeline (vedi README).";
        select.disabled = true;
        return;
      }
    }
    const names = new Intl.DisplayNames(["it"], { type: "region" });
    list.forEach((c) => { const o = el("option", names.of(c) || c); o.value = c; select.append(o); });
    select.addEventListener("change", () => load(select.value));
    load(list.includes("IT") ? (select.value = "IT") : list[0]);
  })();
})();
