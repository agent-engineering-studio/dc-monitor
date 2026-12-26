/* Pagina delle lacune (issue #113 e #127): dati già disponibili, dati che mancano, una richiesta per destinatario. Legge i siti già pubblicati, quindi segue la zona
   dell'installazione, e il pacchetto del paese. Tutto entra come testo. */
import { apply, currentLang, locale, pickLang, setLang, t } from "./i18n.js";
import { api } from "./api.js";
import { choose, clean, excelFile, NOWHERE } from "./territory.js";
import { STATES } from "./facts.js";
import { available, coverage, estimate, gaps, letters, makeHash, municipalities, packFor, parseHash, pickLetter, ready, regions, ruleFor, searchesFor, unplaced } from "./gaps.js";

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
const SKIPPED = { operator: "gaps.skippedOperator", municipality: "gaps.skippedTown", province: "gaps.skippedProvince" };
const own = (v) => (typeof v === "string" ? v : v[currentLang()]);   // testo del pacchetto nella lingua della pagina

const chosen = new Set(["power", "energy"]);      // dati spuntati: restano cambiando territorio e lingua
const picked = new Map();                          // destinatario scelto per ciascun tipo: resta anche se il testo si ricompone
let countries = [], data = null, place = { region: "", municipality: "" };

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
  $("gaps-body").hidden = !!key;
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

function drawHave(feats, s) {
  $("have").replaceChildren(...available(feats, s).map((x) => {
    const li = el("li"), src = el("p", undefined, "gaps-status");
    x.sources.forEach((o, i) => {
      if (i) src.append(" · ");
      src.append(link(inLang(o, "name").replace(/ \(data_reference\/[^)]*\)/, ""), o.url), " (" + inLang(o, "license") + (o.read_at ? ", " + t("gaps.read", { date: date(o.read_at) }) : "") + ")");
    });
    li.append(count(x.n, feats.length), el("p", t("datum." + x.datum)), src);
    return li;
  }));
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

function drawMissing(g, feats, region) {
  const { pack, summary: s } = data;
  $("missing").replaceChildren(...Object.entries(g.data).filter(([, d]) => d.missing).map(([k, d]) => {
    const box = el("article", undefined, "gaps-box"), info = pack.data[k], states = STATES.filter((x) => d.states[x]).map((x) => [x, d.states[x]]);
    box.append(el("h4", t("datum." + k)));
    if (k !== "list") box.append(count(d.missing, g.sites));
    box.append(el("p", t("gaps.weight." + k)));
    if (states.length) {
      const ul = el("ul", undefined, "gaps-states");
      ul.append(...states.map(([x, n]) => el("li", (k === "list" ? "" : n + " ") + t("state.datum." + x))));
      box.append(ul);
    }
    const looked = searchesFor(s, k, feats);
    if (looked.length) {
      const more = el("details"), ul = el("ul");
      ul.append(...looked.map((r) => {
        const li = el("li", inLang(r, "note") + " " + (r.names.length ? t("gaps.lookedSites", { list: r.names.join(", ") }) + " " : r.n && r.n < feats.length ? t("gaps.lookedN", { n: r.n, of: feats.length }) + " " : ""));
        li.append(link(t("gaps.lookedAt", { date: date(r.checked_at) }), r.url));
        return li;
      }));
      more.append(el("summary", t("gaps.looked")), ul);
      box.append(more);
    }
    const who = el("p");
    who.append(el("b", t("gaps.ask") + " "));
    box.append(who);
    if (info) {
      who.append(own(pack.recipients[info.recipient].title));
      box.append(el("p", own(info.why), "gaps-status"));
      if (info.laws) box.append(laws(info.laws));
      if (k === "generators" && region && pack.registers) box.append(register(region));
    } else if (k === "operator") {
      who.append(t("gaps.askOperator") + " ", link(t("gaps.report"), REPORT));
    } else who.append(t("gaps.askUnknown"));
    return box;
  }));
}

function drawChoice(g, feats, name) {
  const { pack } = data, legend = $("choose").querySelector("legend");
  const open = Object.keys(g.data).filter((k) => pack.data[k] && g.data[k].missing);
  $("choose").replaceChildren(legend, ...open.map((k) => {
    const l = el("label"), c = el("input");
    c.type = "checkbox"; c.checked = chosen.has(k); c.value = k;
    c.addEventListener("change", () => { if (c.checked) chosen.add(k); else chosen.delete(k); drawLetters(feats, name); });
    l.append(c, " " + t("datum." + k));
    return l;
  }));
  drawLetters(feats, name);
}

function drawLetters(feats, name) {
  const { pack, summary, country } = data;
  const list = letters({ pack, summary, feats, chosen: [...chosen], place: name, country: countryName(country), lang: currentLang(), area: place });
  const done = ready(list);
  $("letters-state").textContent = done.length ? t("gaps.ready", { list: done.map((id) => own(pack.recipients[id].title)).join(", ") })
    : list.length ? t("gaps.nobody") : "";
  $("letters").replaceChildren(...(list.length ? list.map((x) => letter(x, pack.recipients[x.recipient], name ? ruleFor(pack.recipients[x.recipient], feats) : {})) : [el("p", t("gaps.nothing"), "gaps-note")]));
}

function letter(x, r, rule) {
  const { pack } = data, box = el("article", undefined, "gaps-box gaps-letter");
  const asks = el("p", undefined, "gaps-status"), text = el("blockquote", undefined, "gaps-request");
  const show = (y) => { asks.textContent = t("gaps.asks", { list: y.data.map((k) => t("datum." + k)).join(", ") }); text.textContent = y.text; };
  const first = pickLetter(x.letters, picked.get(x.recipient));
  box.append(el("h4", own(r.title)));
  if (x.letters.length) { show(x.letters[first]); box.append(asks); }
  if (pack.lang) text.lang = pack.lang;
  if (x.by && x.letters.length && x.letters[0].name) {
    const l = el("label", (r.party ? own(r.party) : t("gaps.to." + x.by)) + " "), pickOne = el("select");
    pickOne.replaceChildren(...x.letters.map((y, i) => new Option(y.name, i)));
    pickOne.value = first;
    pickOne.addEventListener("change", () => {
      const y = x.letters[pickOne.value];
      picked.set(x.recipient, y.key);
      show(y);
      done.textContent = "";
    });
    l.append(pickOne);
    const f = el("div", undefined, "field");
    f.append(l);
    box.append(f);
  }
  // il livello intermedio ha un nome diverso in ogni paese: dove il pacchetto lo dice, vale il suo
  if (x.skipped) box.append(el("p", r.skipped ? own(r.skipped).replace("{n}", x.skipped) : t(SKIPPED[x.by], { n: x.skipped }), "gaps-status"));
  const copy = el("button", t("gaps.copy"), "button"), done = el("span", "", "gaps-done");
  copy.type = "button";
  done.setAttribute("role", "status");
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(text.textContent); done.textContent = t("gaps.copied"); }
    catch (e) { window.getSelection().selectAllChildren(text); done.textContent = t("gaps.selected"); }   // senza HTTPS gli appunti non ci sono
  });
  if (x.letters.length) {
    if (pack.lang && pack.lang !== currentLang()) box.append(el("p", t("gaps.requestLang"), "gaps-status"));
    box.append(text, copy, done);
  }
  if (rule.who) {
    const who = el("p", own(rule.who) + " ", "gaps-status");
    who.append(link(t("gaps.lookedAt", { date: date(rule.checked_at) }), rule.url));
    box.append(who);
  }
  box.append(el("p", own(r.how), "gaps-status"));
  if (r.laws) box.append(laws(r.laws));
  return box;
}

function draw() {
  const { summary: s, country, pack } = data, all = data.sites.features;
  const list = regions(all), region = list.find((r) => r.key === place.region);
  const towns = region ? municipalities(region.feats) : [], town = towns.find((m) => m.key === place.municipality);
  place = { region: region ? region.key : "", municipality: town ? town.key : "" };
  const feats = (town || region || { feats: all }).feats, name = (town || region || { name: wholeName() }).name;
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
  $("to-map").href = "./#" + q;
  $("gaps-box").hidden = !s.zone || !!region;
  if (s.zone && !region) {
    $("gaps-box").replaceChildren(t(list.length ? "gaps.boxAreas" : "zone.box"), ...list.flatMap((r, i) => {
      const a = el("a", r.name + " (" + seen(r, r.key) + ")");
      a.href = makeHash(country, r.key);
      return [i ? ", " : " ", a];
    }), list.length ? "." : "");
  }
  $("place").textContent = name;
  document.title = t("gaps.title") + " · " + name;
  const lost = region ? 0 : unplaced(all).length;
  $("gaps-lost").hidden = !!region;
  $("gaps-lost").textContent = !list.length ? t("gaps.noPlaces") : t(s.zone ? "gaps.othersZone" : "gaps.others") + (lost ? " " + t("gaps.unplaced", { n: lost }) : "");

  const xl = region && excelFile(country, { code: region.code, name: region.name }, currentLang());
  $("excel-wrap").hidden = !xl;
  if (xl) {
    $("excel").href = api(xl.path, ".xlsx");
    $("excel").download = xl.name;
    $("excel").textContent = t("links.excel", { region: region.name });
  }

  const sum = estimate(feats, all, s, !!region);
  const g = gaps(feats, s), vars = { ...amount(sum), n: g.sites };
  $("gaps-estimate").textContent = [t(sum.none ? "gaps.estimateNone" : "gaps.estimate", vars),
    sum.extra ? t("gaps.extra") : "", sum.excluded ? t("gaps.excluded", { n: sum.excluded }) : "",
    sum.idle ? t("gaps.idle", { n: sum.idle }) : ""].filter(Boolean).join(" ");
  const part = region && coverage(s, feats.length, place.region, place.municipality);
  const away = (s.zone || {}).unplaced_outside;             // senza luogo: potrebbero stare anche in questo territorio
  $("gaps-part").textContent = [part ? t("gaps.part", part) : "", away ? t("gaps.partMore", { n: away }) : ""].filter(Boolean).join(" ");
  $("gaps-part").hidden = !$("gaps-part").textContent;
  $("gaps-reliability").hidden = sum.none;
  $("gaps-reliability").textContent = t(!s.national_it_mw_reference ? "reliability.uncalibrated"
    : !region && !s.zone ? "reliability.calibrated" : "reliability.zone");
  $("can").textContent = t(sum.none ? "gaps.canNone" : "gaps.canText", vars);

  drawHave(feats, s);
  drawMissing(g, feats, region);
  drawChoice(g, feats, region ? (town ? town.name + " (" + region.name + ")" : region.name) : null);
  $("satellite").hidden = !g.checked;
  $("blind").replaceChildren(...["building", "air"].map((k) => {
    const d = el("div", undefined, "gaps-box");
    d.append(count(g[k], g.checked), el("p", t("gaps.count." + k)), el("p", t("gaps.weight." + k), "gaps-status"));
    return d;
  }));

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
  if (!sites0()) return;
  draw();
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
