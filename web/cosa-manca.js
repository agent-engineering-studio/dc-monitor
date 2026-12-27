/* Pagina «Cosa manca» (issue #113 e #177): che cosa sappiamo dei siti e che cosa no, con grafici e una spiegazione per dato.
   Legge i siti già pubblicati, quindi segue la zona dell'installazione, e il pacchetto del paese. Tutto entra come testo. */
import { apply, currentLang, locale, pickLang, setLang, t } from "./i18n.js";
import { api } from "./api.js";
import { calcBoxes, datumBars, knownCount, pair, PARTS, regionGrid, spanBar } from "./charts.js";
import { choose, clean, excelFile, NOWHERE } from "./territory.js";
import { confidenceHelp, shown } from "./facts.js";
import { declaredView } from "./declared.js";
import { unused } from "./steps.js";
import { available, blindCause, blindCauses, builtCounts, coverage, declaredCounts, estimate, gaps, makeHash, municipalities, osmGaps, osmLinks, packFor, parseHash, placeHash, regions, searchesFor, siteEstimate, siteHash, siteOf, narrowing, unplaced } from "./gaps.js";

const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
const link = (text, url) => {
  const a = el("a", text);
  if (/^https:\/\//.test(url)) { a.href = url; a.target = "_blank"; a.rel = "noopener"; }
  return a;
};
const REPORT = "https://github.com/agent-engineering-studio/dc-monitor/issues/new?template=segnalazione-dato.yml";
const own = (v) => (typeof v === "string" ? v : v[currentLang()]);   // testo del pacchetto nella lingua della pagina

const open = new Set();                            // righe aperte: restano cambiando territorio e lingua
let countries = [], data = null, place = { region: "", municipality: "" }, siteId = "";

async function getJson(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
const countryName = (c) => {
  try { return new Intl.DisplayNames([currentLang()], { type: "region" }).of(c) || c; } catch (e) { return c; }
};
let shownState = "state.loadingData";
function state(key, retry) {
  shownState = key;
  $("gaps-retry").hidden = !retry;
  $("gaps-retry").onclick = retry || null;
  $("gaps-state").hidden = !key;
  $("gaps-body").hidden = $("opening").hidden = !!key;
  if (key) $("gaps-state").textContent = t(key);
}

function amount(v) {
  const small = v.high < 1e5, k = small ? 1 : 1e-6;
  const f = new Intl.NumberFormat(locale(), small ? { maximumSignificantDigits: 2 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return { v: f.format(v.central * k), low: f.format(v.low * k), high: f.format(v.high * k), unit: t(small ? "gaps.unitT" : "gaps.unitMt") };
}

const wholeName = () => {
  const z = data.summary.zone;
  return z ? z.name || t("gaps.zone") : countryName(data.country);
};

const date = (d) => new Date(d + "T12:00:00").toLocaleDateString(locale());
const inLang = (o, k) => (currentLang() === "en" && o[k + "_en"]) || o[k];
const laws = (list) => {
  const p = el("p", undefined, "gaps-law");
  list.forEach((l, i) => { if (i) p.append(" · "); p.append(link(own(l.text), own(l.url))); });
  return p;
};
const count = (n, of) => { const p = el("p", String(n), "gaps-n"); p.append(el("span", " " + t("gaps.of", { n: of }))); return p; };

// Da quali fonti vengono i siti che il dato ce l'hanno.
function sourcesOf(x) {
  const p = el("p", undefined, "gaps-status");
  p.append(el("b", t("gaps.sources")), " ");
  x.sources.forEach((o, i) => {
    if (i) p.append(" · ");
    p.append(link(inLang(o, "name").replace(/ \(data_reference\/[^)]*\)/, ""), o.url), " (" + inLang(o, "license") + (o.read_at ? ", " + t("gaps.read", { date: date(o.read_at) }) : "") + ")");
  });
  return p;
}

// Registro degli impianti di combustione della Regione scelta: pubblico solo con la prova, altrimenti «non verificato», con
// la pagina in cui si è cercato se la ricerca è stata fatta.
function register(region) {
  const r = (data.pack.registers || {})[region.code], p = el("p", undefined, "gaps-status");
  p.append(el("b", t((r || {}).status === "public" ? "gaps.regPublic" : "gaps.regUnknown")), " ");
  if ((r || {}).status === "public") p.append(own(r.note) + " ", link(t("gaps.regLink"), r.url));
  else {
    p.append(t("gaps.regUnknownText") + " ");
    if (r) p.append(own(r.note) + " ", link(t("gaps.lookedAt", { date: date(r.checked_at) }), r.url), ". ");
    p.append(link(t("gaps.report"), REPORT));
  }
  return p;
}

// Valore di una fonte che la stima di questo sito non usa, con il motivo e il collegamento (issue #172).
function unusedValue(p, k) {
  const d = k === "power" ? p.declared : k === "energy" ? p.declared_energy : null, box = el("div", undefined, "gaps-unused");
  const amount = d && (k === "power" ? d.it_mw : d.energy_mwh);
  if (!amount || d.status === "used") return [];
  const view = k === "power" ? declaredView(d, p.calibration) : null, n = new Intl.NumberFormat(locale(), { maximumFractionDigits: 3 }).format(amount);
  const cap = k === "power" && (unused(p) || {}).limits;         // un massimo entra nel calcolo: non si può dire «non usato»
  box.append(el("p", t(cap ? "gaps.cap" : "gaps.unused", { v: view ? t(view.value, { mw: n }) : n + " " + t("unit.mwhYear") })),
    ...(view ? view.notes : d.reason ? ["declaredReason." + d.reason] : []).map((key) => el("p", t(key), "gaps-status")));
  if (inLang(d, "scope_note")) box.append(el("p", inLang(d, "scope_note"), "gaps-status"));
  if (d.source_url) { const src = el("p", undefined, "gaps-status"); src.append(link(d.source_title || t("declared.source"), d.source_url)); box.append(src); }
  return [box];
}

const swatch = (state) => { const i = el("i", undefined, "part part-" + state); i.setAttribute("aria-hidden", "true"); return i; };
// Una barra divisa per stato. Le cifre sono scritte dove ci stanno; tutte sono ripetute a parole accanto alla barra.
function stateBar(parts, total) {
  const bar = el("div", undefined, "known-bar");
  bar.setAttribute("aria-hidden", "true");
  parts.forEach(([state, n]) => {
    const x = swatch(state);
    x.style.flexGrow = n;
    if (n / total >= 0.04 && total > 1) x.append(el("b", String(n)));
    bar.append(x);
  });
  return bar;
}

function explain(k, feats, region, have, says) {
  const { pack, summary: s } = data, info = pack.data[k], box = el("div", undefined, "known-more");
  if (siteId) box.append(...unusedValue(feats[0].properties, k));
  if (says) box.append(el("p", says, "gaps-status"));      // le cifre dei tratti troppo stretti si leggono qui
  box.append(el("p", t("gaps.weight." + k)));
  if (have && have.sources.length) box.append(sourcesOf(have));
  const who = el("p");
  who.append(el("b", t("gaps.holder")), " ");
  if (info) {
    who.append(own(pack.recipients[info.recipient].holder) + ". " + own(info.why));
    box.append(who);
    if (info.laws) box.append(laws(info.laws));
    const rule = k === "generators" && region && (pack.recipients[info.recipient].regions || {})[region.code];
    if (rule) {
      const p = el("p", own(rule.who) + " ", "gaps-status");
      p.append(link(t("gaps.lookedAt", { date: date(rule.checked_at) }), rule.url));
      box.append(p);
    }
    if (k === "generators" && region && pack.registers) box.append(register(region));
  } else {
    who.append(t(k === "operator" ? "gaps.holderOperator" : "gaps.askUnknown"));
    box.append(who);
  }
  const looked = searchesFor(s, k, feats);
  if (looked.length) {
    const ul = el("ul");
    ul.append(...looked.map((r) => {
      const li = el("li", inLang(r, "note") + " " + (r.names.length ? (siteId ? "" : t("gaps.lookedSites", { list: r.names.join(", ") }) + " ") : r.n && r.n < feats.length ? t("gaps.lookedN", { n: r.n, of: feats.length }) + " " : ""));
      li.append(link(t("gaps.lookedAt", { date: date(r.checked_at) }), r.url));
      return li;
    }));
    box.append(el("p", t("gaps.looked"), "known-looked"), ul);
  }
  return box;
}

// Una riga per dato: nome, barra e conteggio; aprendola, la spiegazione.
function drawKnown(feats, region) {
  const s = data.summary, total = feats.length, bars = datumBars(feats, s), have = available(feats, s);
  const states = (parts) => parts.map(([x, n]) => t("gaps.partSays", { state: t("state.datum." + x), n })).join(", ");
  const row = (k, bar, says, count) => {
    const d = el("details", undefined, "known-row"), head = el("summary");
    d.open = open.has(k);
    d.addEventListener("toggle", () => { if (d.open) open.add(k); else open.delete(k); });
    head.append(el("span", t("datum." + k), "known-name"), bar || el("span"), el("span", count, "known-count"));
    if (says) head.append(el("span", says, "sr-only"));
    d.append(head, explain(k, feats, region, have.find((x) => x.datum === k), says));
    return d;
  };
  const list = gaps(feats, s).data.list.states, listState = Object.keys(list)[0];
  $("known").replaceChildren(...bars.map((b) => row(b.datum, stateBar(b.parts, total), siteId ? "" : states(b.parts),
    siteId ? t("state.datum." + b.parts[0][0]) : b.known + " " + t("gaps.of", { n: total }))),
  ...(siteId ? [] : [row("list", null, "", t("state.datum." + (listState || "missing")))]));
  const used = PARTS.filter((x) => bars.some((b) => b.parts.some(([y]) => y === x)));
  $("known-key").replaceChildren(...used.map((x) => { const li = el("li"); li.append(swatch(x), t("state.datum." + x)); return li; }));
  $("known-how").textContent = t(siteId ? "gaps.knownHowSite" : "gaps.knownHow", { n: total });
}

// Il calcolo in riquadri; `a` porta le cifre della stima già scritte. Il tipo di valore è scritto, non solo colorato.
function drawCalc(feats, a) {
  const c = calcBoxes(feats, data.summary);
  $("calc-box").hidden = !c;
  if (!c) return;
  const pf = new Intl.NumberFormat(locale(), { style: "percent" }), n1 = new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 });
  const format = { servers: (x) => pf.format(x), cooling: (x) => n1.format(x), grid: (x) => n1.format(x) };
  const span = (b) => {
    const [low, high] = [b.span.low, b.span.high].map(format[b.box]);
    return (low === high ? low : t("calc.span", { low, high })) + (b.box === "grid" ? " g CO₂/kWh" : "");
  };
  const box = (name, from, text, value) => {
    const li = el("li", undefined, "calc-step calc-" + from);
    li.append(el("b", name), el("span", text));
    if (value) li.append(el("span", value, "calc-value"));
    return li;
  };
  $("calc").replaceChildren(...c.boxes.map((b) => box(t("calc." + b.box), b.from, t("calc.from." + (b.box === "cooling" && b.from === "mixed" ? "mixedAssumption" : b.from), { n: b.n }), b.span && b.from !== "declared" ? span(b) : "")),
    box(t("calc.result"), "result", t(a ? "calc.from.result" : "calc.none"), a ? t("calc.span", a) + " " + a.unit : ""));
  $("calc-how").textContent = t(c.boxes.length === 2 ? "gaps.calcHowSite" : "gaps.calcHow");
  $("calc-energy").hidden = !c.energy || c.boxes.length === 2;
  $("calc-energy").textContent = t("gaps.calcEnergy", { n: c.energy });
}

function drawPair(all) {
  const two = siteId ? null : pair(all), nf = new Intl.NumberFormat(locale(), { maximumFractionDigits: 0 });
  $("pair-box").hidden = !two;
  if (!two) return;
  const max = Math.max(two.declared.tco2_y.high, two.estimated.tco2_y.high);
  $("pair").replaceChildren(...[["gaps.pairDeclared", two.declared], ["gaps.pairEstimated", two.estimated]].map(([key, p]) => {
    const box = el("div", undefined, "pair-row"), head = el("p"), name = el("a", p.name), r = p.tco2_y;
    name.href = siteHash(p, data.country);
    head.append(name, ", " + t(key));
    box.append(head, spanBar(r, max), el("p", t("gaps.pairRange", { v: nf.format(r.central), low: nf.format(r.low), high: nf.format(r.high), confidence: t("confidence." + p.confidence) })));
    return box;
  }));
}

function drawGrid(feats, whole) {
  const g = whole ? regionGrid(feats, data.summary) : { rows: [] };
  $("grid-box").hidden = g.rows.length < 2;
  if (g.rows.length < 2) return;
  const head = el("tr"), body = el("tbody"), top = el("thead"), th = (text, scope) => { const x = el("th", text); x.scope = scope; return x; };
  head.append(th(t("gaps.gridArea"), "col"), th(t("gaps.gridSites"), "col"), ...g.data.map((k) => th(t("datum.short." + k), "col")));
  top.append(head);
  body.append(...g.rows.map((r) => {
    const tr = el("tr"), name = th("", "row"), a = el("a", r.name);
    a.href = makeHash(data.country, r.key);
    a.addEventListener("click", () => { fromGrid = true; });     // la tabella sparisce: il fuoco va al titolo del territorio
    name.append(a);
    tr.append(name, el("td", String(r.total), "heat-total"), ...r.known.map((n) => {
      const td = el("td", String(n), "heat-cell");
      td.style.setProperty("--share", Math.round((100 * n) / r.total) + "%");
      return td;
    }));
    return tr;
  }));
  $("grid").replaceChildren(top, body);
  gridHow();
}
const dark = window.matchMedia("(prefers-color-scheme: dark)");
const gridHow = () => { $("grid-how").textContent = t(dark.matches ? "gaps.gridHowDark" : "gaps.gridHow"); };
dark.addEventListener("change", gridHow);
let fromGrid = false;

// Soglie della verifica, dal riepilogo: sotto queste il satellite non può controllare.
const limits = () => {
  const r = (data.summary.verification || {}).rules || {}, nf = new Intl.NumberFormat(locale());
  return { m2: nf.format(r.min_footprint_m2 || 0), mw: nf.format(r.no2_min_it_mw || 0) };
};
const closes = (k, cause) => t(`gaps.close.${k}.${cause}`, limits());

// Le due mappe Copernicus del costruito (issue #183): un fatto a parte, con l'anno e i limiti, mai una conferma.
const BUILT = ["land_cover", "height"];
function builtSite(p) {
  if (!p.built) return [];
  const ul = el("ul", undefined, "gaps-causes"), rows = BUILT.filter((k) => p.built[k]);
  ul.append(...rows.map((k) => {
    const li = el("li"), r = p.built[k];
    li.append(el("b", t("gaps.built." + k, { year: r.year })), " " + t(`gaps.built.${k}.${r.result}`));
    return li;
  }));
  return [el("p", t("gaps.built.title")), ul, el("p", t("gaps.built.limits"), "gaps-status")];
}
function builtArea(feats) {
  const c = builtCounts(feats);
  if (!c) return [];
  const ul = el("ul", undefined, "gaps-causes");
  ul.append(...BUILT.filter((k) => c[k].of).map((k) => {
    const li = el("li"), says = ["presente", "assente", "non_coperto", "non_letto"].filter((x) => c[k].n[x]);
    li.append(el("b", t("gaps.built." + k, { year: c[k].year })), " " + says.map((x) => t("gaps.partSays", { state: t("gaps.built.short." + x), n: c[k].n[x] })).join(", ") + ".");
    return li;
  }));
  return [el("p", t("gaps.built.title")), ul, el("p", t("gaps.built.limits"), "gaps-status")];
}

// Che cosa manca su OpenStreetMap: per un sito le voci e gli edifici da controllare, per un territorio i conteggi e i siti.
function drawOsm(feats, one) {
  const g = osmGaps(feats);
  $("osm").hidden = !g || !g.sites.length;
  if ($("osm").hidden) return;
  const items = el("ul"), box = [items];
  items.append(...g.items.map(({ item, n }) => el("li", one ? t("gaps.osm." + item) : t("gaps.partSays", { state: t("gaps.osm." + item), n }))));
  if (one) {
    const near = one.osm_candidates, own = osmLinks(one.id), ul = el("ul");
    if (near || one.kind === "point") box.push(el("p", t(!near ? "gaps.osm.unread" : near.length ? "gaps.osm.candidates" : "gaps.osm.noCandidates")));
    ul.append(...(near || []).slice(0, 5).map((c) => {
      const li = el("li"), n = new Intl.NumberFormat(locale()).format(c.area_m2);
      li.append(link(t("gaps.osm.building", { id: c.osm_id.slice(1) }), osmLinks(c.osm_id).page), ", " + t(c.contains ? "gaps.osm.contains" : "gaps.osm.near", { m: c.distance_m, area: n }));
      return li;
    }));
    if (ul.children.length) box.push(ul);
    if (near && near.length > 5) box.push(el("p", t("gaps.osm.more", { n: near.length - 5 }), "gaps-status"));
    if (own) { const p = el("p"); p.append(link(t("gaps.osm.edit"), own.edit)); box.push(p); }
  } else {
    if (g.looked) box.push(el("p", t("gaps.osm.found", { n: g.looked, inside: g.inside, near: g.near })));
    const d = el("details"), ul = el("ul");
    ul.append(...g.sites.map(({ properties: p }) => {
      const li = el("li"), a = el("a", p.name || t("site.noName") + " (" + p.id + ")");
      a.href = siteHash(p, data.country);
      li.append(a);
      return li;
    }));
    d.append(el("summary", t("gaps.osm.sites", { n: g.sites.length })), ul);
    box.push(d);
  }
  $("osm-body").replaceChildren(...box);
}

function draw() {
  const { summary: s, country, pack } = data, all = data.sites.features;
  const one = siteOf(all, siteId), own1 = one && one.properties;
  siteId = one ? siteId : "";                                 // un sito che non c'è si ignora: resta il paese
  if (one) { const h = parseHash(placeHash(own1, country)); place = { region: h.region, municipality: h.municipality }; }
  const list = regions(all), region = list.find((r) => r.key === place.region);
  const towns = region ? municipalities(region.feats) : [], town = towns.find((m) => m.key === place.municipality);
  place = { region: region ? region.key : "", municipality: town ? town.key : "" };
  const spotName = (town || region || { name: wholeName() }).name;
  const feats = one ? [one] : (town || region || { feats: all }).feats;
  const name = one ? own1.name || (town ? t("site.noNameIn", { place: town.name }) : t("site.noName")) : spotName;
  // «4» se il territorio c'è tutto, «4 di 10» se il riquadro dell'installazione lo taglia
  const seen = (m, r, k) => { const c = coverage(s, m.feats.length, r, k); return c ? t("gaps.partOf", c) : String(m.feats.length); };
  const options = (sel, first, items, r) => {
    sel.replaceChildren(new Option(first, ""), ...items.map((m) => new Option(m.name + " (" + (r ? seen(m, r, m.key) : seen(m, m.key)) + ")", m.key)));
  };
  $("region-box").hidden = !list.length;
  options($("region"), wholeName() + " (" + all.length + ")", list);
  $("region").value = place.region;
  $("town-box").hidden = !towns.length;
  options($("town"), t("gaps.allTowns"), towns, place.region);
  $("town").value = place.municipality;
  // «Mappa» apre lo stesso territorio; dove mancano le regioni il primo livello è la provincia
  const first = region && !region.feats[0].properties.place.region ? "provincia" : "regione";
  const spot = place.municipality ? choose(all, { ...NOWHERE, [first]: place.region }, "comune", place.municipality)
    : clean(all, { ...NOWHERE, [first]: place.region });
  const q = new URLSearchParams([["paese", country], ...Object.entries(spot).filter(([, v]) => v)]);
  if (one) q.set("sito", siteId.replace(/^([nwr])(\d+)$/, (m, k, n) => ({ n: "node", w: "way", r: "relation" })[k] + "/" + n));
  $("to-map").href = "./#" + q;
  $("site-back").hidden = !one;
  $("site-back-link").textContent = t("gaps.siteBack", { name: spotName });
  $("site-back-link").href = makeHash(country, place.region, place.municipality);
  $("filter").hidden = !!one;
  $("gaps-box").hidden = !s.zone || !!region || !!one;
  if (s.zone && !region) {
    $("gaps-box").replaceChildren(t(list.length ? "gaps.boxAreas" : "zone.box"), ...list.flatMap((r, i) => {
      const a = el("a", r.name + " (" + seen(r, r.key) + ")");
      a.href = makeHash(country, r.key);
      return [i ? ", " : " ", a];
    }), list.length ? "." : "");
  }
  $("place").textContent = one ? t("gaps.site", { name }) : name;
  document.title = t("gaps.title") + " · " + name;
  const lost = region ? 0 : unplaced(all).length;
  $("gaps-lost").hidden = !!region || !!one;
  $("gaps-lost").textContent = !list.length ? t("gaps.noPlaces") : t(s.zone ? "gaps.othersZone" : "gaps.others") + (lost ? " " + t("gaps.unplaced", { n: lost }) : "");

  const xl = region && excelFile(country, { code: region.code, name: region.name }, currentLang());
  $("excel-wrap").hidden = !xl;
  if (xl) {
    $("excel").href = api(xl.path, ".xlsx");
    $("excel").download = xl.name;
    $("excel").textContent = t("links.excel", { region: region.name });
  }

  const sum = one ? siteEstimate(own1) : estimate(feats, all, s, !!region);
  const g = gaps(feats, s), n0 = new Intl.NumberFormat(locale(), { maximumFractionDigits: 0 });
  // un sito solo porta le stesse cifre della sua scheda
  const vars = { ...(one ? { v: n0.format(sum.central), low: n0.format(sum.low), high: n0.format(sum.high), unit: t("gaps.unitT") } : amount(sum)), n: g.sites };
  $("gaps-estimate").textContent = [t((one ? "gaps.estimateSite" : "gaps.estimate") + (sum.none ? "None" : ""), vars),
    one && !sum.none && narrowing(own1) ? t(narrowing(own1)) : "", sum.extra ? t("gaps.extra") : "", sum.excluded ? t("gaps.excluded", { n: sum.excluded }) : "",
    sum.idle ? t("gaps.idle", { n: sum.idle }) : ""].filter(Boolean).join(" ");
  const part = !one && region && coverage(s, feats.length, place.region, place.municipality);
  const away = !one && (s.zone || {}).unplaced_outside;             // senza luogo: potrebbero stare anche in questo territorio
  $("gaps-part").textContent = [part ? t("gaps.part", part) : "", away ? t("gaps.partMore", { n: away }) : ""].filter(Boolean).join(" ");
  $("gaps-part").hidden = !$("gaps-part").textContent;
  $("gaps-reliability").hidden = sum.none;
  $("gaps-reliability").textContent = one ? t("card.confidence", { value: t("confidence." + own1.confidence) }) + ". " + t(confidenceHelp(own1)) + " " + t("say.calculated") : t(!s.national_it_mw_reference ? "reliability.uncalibrated"
    : !region && !s.zone ? "reliability.calibrated" : "reliability.zone");
  $("can").textContent = t(one ? (sum.none ? "gaps.canSiteNone" : "gaps.canSite") : sum.none ? "gaps.canNone" : "gaps.canText", vars);

  const c = declaredCounts(feats, s);
  $("opening").textContent = one ? t("gaps.leadSite", { n: knownCount(own1, s), of: shown(s).length }) : t("gaps.lead", { n: c.total, power: c.power, energy: c.energy });
  drawKnown(feats, region);
  drawCalc(feats, sum.none ? null : vars);
  $("gaps-span").replaceChildren(...(sum.none ? [] : [spanBar(sum, sum.high)]));
  drawPair(all);
  drawGrid(all, !region && !one);
  const blind = ["building", "air"].filter((k) => !one || g[k]);     // di un sito solo si dice ciò che non si è potuto controllare
  $("satellite").hidden = !g.checked || !blind.length;
  $("blind").replaceChildren(...blind.map((k) => {
    const d = el("div", undefined, "gaps-box");
    if (one) {
      const why = inLang(own1.verification[k === "air" ? "no2" : k], "reason");
      d.append(el("p", t("gaps.blind." + k)), ...(why ? [el("p", why, "gaps-status")] : []), el("p", closes(k, blindCause(own1, k)), "gaps-status"));
      if (k === "building") d.append(...builtSite(own1));
      return d;
    }
    d.append(count(g[k], g.checked), el("p", t("gaps.count." + k)), el("p", t("gaps.weight." + k), "gaps-status"));
    const ul = el("ul", undefined, "gaps-causes");
    ul.append(...blindCauses(feats, k).map(({ cause, n }) => {
      const li = el("li");
      li.append(el("b", t("gaps.partSays", { state: t(`gaps.cause.${k}.${cause}`, limits()), n }) + "."), " " + closes(k, cause));
      return li;
    }));
    d.append(ul);
    if (k === "building") d.append(...builtArea(feats));
    return d;
  }));
  drawOsm(feats, own1);

  $("pack-note").hidden = data.packId === country;
  $("pack-note").textContent = t(data.packId === "EU" ? "gaps.packEu" : "gaps.packOther", { country: countryName(country) });
  $("pack-date").hidden = data.packId === "other";
  $("pack-date").textContent = t(pack.registers ? "gaps.packDate" : "gaps.packDateLaws", { date: date(pack.checked_at) });
}

function go(region, municipality) {
  const h = makeHash(data.country, region, municipality);
  if (window.location.hash === h) return;
  window.location.hash = h;                       // il disegno segue l'indirizzo: «Indietro» torna al territorio precedente
}

let loads = 0;
// Restituisce false se nel frattempo è stato chiesto un altro paese: la risposta in ritardo si scarta.
async function load(country) {
  data = null;
  state("state.loadingData");
  const turn = ++loads, packId = packFor(country), base = "/api/countries/" + encodeURIComponent(country);
  try {
    const [summary, sites, pack] = await Promise.all([getJson(api(base + "/summary")), getJson(api(base + "/sites")), getJson("countries/" + packId + ".json")]);
    if (turn !== loads) return false;
    data = { country, packId, pack, summary, sites };
  } catch (e) {
    if (turn === loads) state("state.errorText", follow);
    return turn === loads;
  }
  if (!sites0()) { state(data.summary.zone ? "state.noSitesZone" : "state.noSitesText"); return true; }
  state(null);
  return true;
}
const sites0 = () => data && data.sites.features.length;

async function follow() {
  const h = parseHash(window.location.hash), country = countries.includes(h.country) ? h.country : countries.includes("IT") ? "IT" : countries[0];
  $("country").value = country;
  const moved = !data || data.country !== country;
  if (moved && !(await load(country))) return;
  place = { region: h.region, municipality: h.municipality };
  siteId = h.site || "";
  if (!sites0()) return;
  draw();
  if (fromGrid) $("place").focus();
  fromGrid = false;
}

(async function () {
  await setLang(pickLang(), { remember: false });
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", async () => {
    await setLang(b.dataset.lang);
    fillCountries();
    if (sites0()) draw(); else $("gaps-state").textContent = t(shownState);
  }));
  $("region").addEventListener("change", (e) => go(e.target.value, ""));
  $("town").addEventListener("change", (e) => go(place.region, e.target.value));
  $("country").addEventListener("change", (e) => { window.location.hash = makeHash(e.target.value); });
  window.addEventListener("hashchange", () => { if (countries.length) follow(); });
  await start();
})();

async function start() {
  state("state.loadingData");
  try { countries = await getJson(api("/api/countries")); } catch (e) { state("gaps.offline", start); return; }
  if (!countries.length) { state("state.noDataText"); return; }
  fillCountries();
  await follow();
}

function fillCountries() {
  const v = $("country").value;
  $("country-box").hidden = countries.length < 2;
  $("country").replaceChildren(...countries.map((c) => new Option(countryName(c), c)));
  if (v) $("country").value = v;
  apply(document);
}
