/* Pagina delle lacune per territorio (issue #113). Legge i siti già pubblicati, quindi segue la zona
   dell'installazione, e il pacchetto del paese. Tutto entra come testo. */
import { apply, currentLang, locale, pickLang, setLang, t } from "./i18n.js";
import { api } from "./api.js";
import { outsideOf, subtotal } from "./sums.js";
import { fill, gaps, makeHash, municipalities, packFor, parseHash, regions, unplaced } from "./gaps.js";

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
const own = (v) => (typeof v === "string" ? v : v[currentLang()]);   // testo del pacchetto nella lingua della pagina

let countries = [], data = null, holder = 0, place = { region: "", municipality: "" };

async function getJson(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}
const countryName = (c) => {
  try { return new Intl.DisplayNames([currentLang()], { type: "region" }).of(c) || c; } catch (e) { return c; }
};
function state(key) {
  $("gaps-state").hidden = !key;
  $("gaps-body").hidden = !!key;
  if (key) $("gaps-state").textContent = t(key);
}

function amount(v) {
  const small = v.high < 1e5, k = small ? 1 : 1e-6;
  const f = new Intl.NumberFormat(locale(), small ? { maximumSignificantDigits: 2 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return { v: f.format(v.central * k), low: f.format(v.low * k), high: f.format(v.high * k), unit: t(small ? "gaps.unitT" : "gaps.unitMt") };
}

function drawRegions(list, all) {
  const box = $("regions");
  box.replaceChildren();
  const item = (key, name, n) => {
    const b = el("button");
    b.type = "button";
    b.setAttribute("aria-pressed", String(place.region === key));
    b.append(el("span", name), el("span", String(n)));
    b.addEventListener("click", () => go(key, ""));
    box.append(b);
  };
  item("", wholeName(), all.length);
  list.forEach((r) => item(r.key, r.name, r.feats.length));
  const lost = unplaced(all).length;
  box.append(el("p", !list.length ? t("gaps.noPlaces") : t("gaps.others") + (lost ? " " + t("gaps.unplaced", { n: lost }) : "")));
}
const wholeName = () => {
  const z = data.summary.zone;
  return z ? z.name || t("gaps.zone") : countryName(data.country);
};

function drawHolder(vars, region) {
  const { pack } = data, h = pack.holders[holder], box = $("holder");
  $("holders").replaceChildren(...pack.holders.map((x, i) => {
    const b = el("button", own(x.title));
    b.type = "button";
    b.setAttribute("aria-pressed", String(i === holder));
    b.addEventListener("click", () => { holder = i; draw(); $("holders").children[i].focus(); });
    return b;
  }));
  box.replaceChildren(...h.items.map((it) => {
    const d = el("div", undefined, "gaps-item");
    d.append(el("h4", own(it.title)), el("p", own(it.why)));
    if (it.register && region) {
      const r = (pack.registers || {})[region.code], p = el("p", undefined, "gaps-status");
      p.append(el("b", t(r && r.status === "public" ? "gaps.regPublic" : "gaps.regUnknown")), " ");
      if (r && r.note) p.append(own(r.note) + " ");
      if (r && r.url) p.append(link(t("gaps.regLink"), r.url));
      else p.append(t("gaps.regUnknownText"));
      d.append(p);
    }
    if (it.laws && it.laws.length) {
      const p = el("p", undefined, "gaps-law");
      it.laws.forEach((l, i) => { if (i) p.append(" · "); p.append(link(own(l.text), own(l.url))); });
      d.append(p);
    }
    return d;
  }));
  const req = el("div", undefined, "gaps-item"), text = el("blockquote", fill(own(h.request), vars), "gaps-request");
  if (typeof h.request === "string") text.lang = pack.lang;
  const copy = el("button", t("gaps.copy"), "button"), done = el("span", "", "gaps-done");
  copy.type = "button";
  done.setAttribute("role", "status");
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(text.textContent); done.textContent = t("gaps.copied"); }
    catch (e) { window.getSelection().selectAllChildren(text); done.textContent = t("gaps.selected"); }   // senza HTTPS gli appunti non ci sono
  });
  req.append(el("h4", t("gaps.request")));
  if (typeof h.request === "string" && pack.lang !== currentLang()) req.append(el("p", t("gaps.requestLang"), "gaps-status"));
  req.append(text, copy, done);
  if (h.how) req.append(el("p", own(h.how), "gaps-status"));
  if (h.request_laws && h.request_laws.length) {
    const p = el("p", t("gaps.requestLaw") + " ", "gaps-law");
    h.request_laws.forEach((l) => p.append(link(own(l.text), own(l.url))));
    req.append(p);
  }
  box.append(req);
}

function draw() {
  const { summary: s, country, pack } = data, all = data.sites.features;
  const list = regions(all), region = list.find((r) => r.key === place.region);
  const towns = region ? municipalities(region.feats) : [], town = towns.find((m) => m.key === place.municipality);
  place = { region: region ? region.key : "", municipality: town ? town.key : "" };
  const feats = (town || region || { feats: all }).feats, name = (town || region || { name: wholeName() }).name;
  drawRegions(list, all);
  $("place").textContent = name;
  document.title = t("gaps.title") + " · " + name;
  $("town-box").hidden = !towns.length;
  $("town").replaceChildren(new Option(t("gaps.allTowns"), ""), ...towns.map((m) => new Option(m.name + " (" + m.feats.length + ")", m.key)));
  $("town").value = place.municipality;

  const mt = s.total_mtco2_y, whole = feats.length === all.length;
  const sum = whole ? { low: mt.low * 1e6, central: mt.central * 1e6, high: mt.high * 1e6 } : subtotal(feats, s, outsideOf(feats, all, s));
  const g = gaps(feats, country), vars = { ...amount(sum), n: g.sites };
  $("gaps-estimate").textContent = t("gaps.estimate", vars);
  $("gaps-reliability").textContent = t(!s.national_it_mw_reference ? "reliability.uncalibrated"
    : whole && !s.zone ? "reliability.calibrated" : "reliability.zone");
  $("can").textContent = t("gaps.canText", vars);
  const kinds = ["power", "operator", "generators", "size"].concat(g.checked ? ["building", "air"] : []);
  $("counts").replaceChildren(...kinds.map((k) => {
    const d = el("div", undefined, "gaps-box"), n = el("p", String(g.n[k]), "gaps-n");
    n.append(el("span", " " + t("gaps.of", { n: k === "building" || k === "air" ? g.checked : g.sites })));
    d.append(n, el("p", t("gaps.count." + k)), el("p", t("gaps.weight." + k), "gaps-status"));
    return d;
  }));

  $("pack-note").hidden = data.packId === country;
  $("pack-note").textContent = t(data.packId === "EU" ? "gaps.packEu" : "gaps.packOther", { country: countryName(country) });
  $("pack-date").textContent = t("gaps.packDate", { date: new Date(pack.checked_at + "T12:00:00").toLocaleDateString(locale()) });
  const blank = pack.placeholders;
  drawHolder({ region: region ? region.name : own(blank.region), municipality: town ? town.name : own(blank.municipality), country: countryName(country) }, region);
}

function go(region, municipality) {
  const h = makeHash(data.country, region, municipality);
  if (window.location.hash === h) return;
  window.location.hash = h;                       // il disegno segue l'indirizzo: «Indietro» torna al territorio precedente
}

async function load(country) {
  state("state.loadingData");
  const packId = packFor(country), base = "/api/countries/" + encodeURIComponent(country);
  try {
    const [summary, sites, pack] = await Promise.all([getJson(api(base + "/summary")), getJson(api(base + "/sites")), getJson("countries/" + packId + ".json")]);
    data = { country, packId, pack, summary, sites };
    holder = 0;
  } catch (e) { data = null; state("state.errorText"); return; }
  if (!sites0()) { state(data.summary.zone ? "state.noSitesZone" : "state.noSitesText"); return; }
  state(null);
}
const sites0 = () => data && data.sites.features.length;

async function follow() {
  const h = parseHash(window.location.hash), country = countries.includes(h.country) ? h.country : countries.includes("IT") ? "IT" : countries[0];
  $("country").value = country;
  const moved = !data || data.country !== country;
  if (moved) await load(country);
  place = { region: h.region, municipality: h.municipality };
  if (!sites0()) return;
  const focus = document.activeElement, back = !moved && $("regions").contains(focus);
  draw();
  if (back) $("place").focus();                   // l'elenco è stato ridisegnato: il fuoco va al territorio scelto
}

(async function () {
  await setLang(pickLang(), { remember: false });
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", async () => {
    await setLang(b.dataset.lang);
    fillCountries();
    if (sites0()) draw(); else if (!data) state("state.errorText");
  }));
  $("town").addEventListener("change", (e) => go(place.region, e.target.value));
  $("country").addEventListener("change", (e) => { window.location.hash = makeHash(e.target.value); });
  try { countries = await getJson(api("/api/countries")); } catch (e) { /* gestito sotto */ }
  if (!countries.length) { state("state.noDataText"); return; }
  fillCountries();
  window.addEventListener("hashchange", follow);
  await follow();
})();

function fillCountries() {
  const v = $("country").value;
  $("country-box").hidden = countries.length < 2;
  $("country").replaceChildren(...countries.map((c) => new Option(countryName(c), c)));
  if (v) $("country").value = v;
  apply(document);
}
