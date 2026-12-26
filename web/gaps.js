/* Che cosa manca in un territorio e a chi chiederlo (issue #113 e #127). Funzioni pure, provate con Node in tests/test_gaps_page.py.
   Vale per ogni paese: le lacune si ricavano dai siti. Norme, enti e testi della richiesta stanno invece nel
   pacchetto del paese, web/countries/XX.json. */
import { DATA, datumState, EU, operatorOf, outOfEstimate, searchBehind, SEARCHED, shown, sureOperators } from "./facts.js";
import { outsideOf, subtotal } from "./sums.js";

// Paesi con un pacchetto proprio. Gli altri usano quello europeo o quello senza norme.
export const PACKS = ["IT", "FR"];
export const packFor = (country) => (PACKS.includes(country) ? country : EU.has(country) ? "EU" : "other");

// Dove manca il livello regionale (Irlanda) il primo territorio è la provincia.
const areaOf = (p) => { const a = p.place || {}; return a.region || a.province || null; };
const keyOf = (area) => (area ? area.code || area.name : "");

// Territori con almeno un sito, dal più popolato: regioni, e comuni dentro una regione.
function group(feats, area) {
  const out = new Map();
  for (const f of feats) {
    const a = area(f.properties), k = keyOf(a);
    if (!k) continue;
    if (!out.has(k)) out.set(k, { key: k, name: a.name, code: a.code || null, feats: [] });
    out.get(k).feats.push(f);
  }
  return [...out.values()].sort((a, b) => b.feats.length - a.feats.length || a.name.localeCompare(b.name));
}
export const regions = (feats) => group(feats, areaOf);
export const municipalities = (feats) => group(feats, (p) => (p.place || {}).municipality);
/* Un riquadro non segue i confini (issue #115): quanti siti del territorio si vedono, su quanti mappati in tutto il paese.
   `null` se non c'è un riquadro, se il territorio c'è tutto o se il riepilogo non porta il conteggio. */
export function coverage(s, n, region, town) {
  const a = (((s || {}).zone || {}).areas || {})[region], of = a && (town ? a.municipalities[town] : a.sites);
  return of > n ? { n, of } : null;
}
export const unplaced = (feats) => feats.filter((f) => !keyOf(areaOf(f.properties)));

export { DATA, shown };

/* Quanti siti non hanno ciascun dato e a che punto è la ricerca. `checked` dice quanti siti il satellite ha
   controllato: «non controllato» non è «non controllabile». */
export function gaps(feats, s) {
  const props = feats.map((f) => f.properties), data = {}, checks = props.map((p) => p.verification).filter(Boolean);
  for (const k of shown(s)) {
    const states = {}, left = props.map((p) => datumState(p, k, s)).filter((x) => x !== "known");
    left.filter(Boolean).forEach((x) => { states[x] = (states[x] || 0) + 1; });
    data[k] = { missing: left.length, states };
  }
  const rows = s.source_searches, hit = (rows || []).find((r) => r.datum === "list" && r.scope === "*");
  data.list = { missing: 1, states: rows ? { [hit ? SEARCHED[hit.status] : "unsearched"]: 1 } : {} };
  const blind = (x) => checks.filter((v) => v[x].result === "non_verificabile").length;
  return { sites: feats.length, checked: checks.length, building: blind("building"), air: blind("no2"), data };
}

/* Dove si è cercato un dato che a questi siti manca. Conta solo la ricerca da cui viene lo stato di almeno un sito:
   `n` dice quanti sono, `names` quali, se la ricerca riguardava siti precisi. La stessa pagina compare una volta. */
export function searchesFor(s, datum, feats) {
  if (datum === "list") return (s.source_searches || []).filter((r) => r.datum === datum && r.scope === "*").map((r) => ({ ...r, n: 0, names: [] }));
  const out = new Map();
  for (const { properties: p } of feats) {
    const r = searchBehind(p, datum, s);
    if (!r) continue;
    const k = r.url + r.note, hit = out.get(k) || { ...r, n: 0, names: [] };
    hit.n += 1;
    if (r.scope === p.id) hit.names.push([p.name, townOf(p) && (p.name ? "(" + townOf(p) + ")" : townOf(p))].filter(Boolean).join(" ") || p.id);
    out.set(k, hit);
  }
  return [...out.values()];
}

// Dati che ci sono già, con quanti siti li hanno e da quali fonti del riepilogo vengono.
const FROM = { position: ["openstreetmap.org"], size: ["openstreetmap.org"],
  power: ["declared_power.csv"], energy: ["declared_energy.csv"], opening: ["calibration_sites.csv"], ground_air: ["dati.lombardia.it"] };
export function available(feats, s) {
  const from = (k) => (k !== "operator" ? FROM[k] : Object.entries({ osm: "openstreetmap.org", cited: "calibration_sites.csv" })
    .filter(([w]) => feats.some((f) => operatorOf(f.properties).from === w)).map(([, u]) => u));
  const count = (k) => feats.filter((f) => datumState(f.properties, k, s) === "known").length;
  return ["position", "size", "operator", ...shown(s).filter((k) => k !== "size" && k !== "operator")]
    .map((k) => ({ datum: k, n: k === "position" ? feats.length : count(k),
      sources: (s.sources || []).filter((x) => (from(k) || []).some((u) => (x.url || "").includes(u))) }))
    .filter((x) => x.n > 0);
}

// A che punto siamo (pagina Manifesto): siti con un valore dichiarato, sul totale.
export function declaredCounts(feats, s) {
  const have = available(feats, s), n = (k) => (have.find((x) => x.datum === k) || { n: 0 }).n;
  return { power: n("power"), energy: n("energy"), total: feats.length };
}

const townOf = (p) => ((p.place || {}).municipality || {}).name || "";
/* Chi riceve una lettera propria, come coppie chiave e nome: «S.p.A» e «S.p.A.» sono lo stesso gestore, due gestori
   certi dello stesso sito ne ricevono una ciascuno, due Comuni omonimi restano distinti. */
const PARTIES = {
  operator: (p) => sureOperators(p).map((n) => [n.toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""), n]),
  municipality: (p) => [[keyOf((p.place || {}).municipality), townOf(p)]],
  province: (p) => [[keyOf((p.place || {}).province), ((p.place || {}).province || {}).name || ""]],
};
const partiesOf = (by, p) => new Map(PARTIES[by](p).filter(([k]) => k));

/* Chi autorizza cambia con la Regione: dove il pacchetto lo dice (`regions`), la regola vale al posto di quella generale.
   Vuoto se i siti stanno in più Regioni. */
export function ruleFor(r, feats) {
  const codes = new Set(feats.map((f) => (areaOf(f.properties) || {}).code));
  return (codes.size === 1 && (r.regions || {})[[...codes][0]]) || {};
}

/* La richiesta (issue #127): apertura e chiusura uguali per tutti; cambiano dati, norma e destinatario. Una voce per
   tipo di destinatario, e chiede solo ciò che manca. Con un territorio scelto (`place`) il testo elenca i siti, e
   gestori e Comuni hanno una lettera ciascuno con i soli siti propri: `skipped` conta quelli di cui non si sa il
   gestore. I siti sono numerati: accanto a un dato che manca solo ad alcuni ci sono i loro numeri. Ogni lettera porta
   i propri dati (`data`). Senza territorio il testo è generale. Nessun segnaposto da riempire. Con `one` la lettera riguarda un sito solo. `area` porta le chiavi del
   territorio scelto: se il riquadro dell'installazione lo taglia, sotto l'elenco si dice che non è completo. */
export function letters({ pack, summary, feats, chosen, place, country, lang, area = {}, one = false }) {
  const own = (v) => (typeof v === "string" ? v : v[lang]), txt = pack.request;
  const lacks = (f, k) => k === "list" || datumState(f.properties, k, summary) !== "known";
  const put = (v, vars) => own(v).replace(/\{(place|country|where)\}/g, (m, k) => vars[k]);
  const cut = !!coverage(summary, feats.length, area.region, area.municipality);
  const write = (r, asked, sites) => {
    const where = put(one ? txt.whereSite : place ? txt.where : r.everywhere, { place, country });
    const basis = [r.basis, ...asked.map((k) => pack.data[k].basis)].filter(Boolean).map(own);
    const list = !place || asked.every((k) => k === "list") ? [] : ["", own(txt.sites), ...sites.map(({ properties: p }, i) =>
      (i + 1) + ". " + (p.name || own(txt.unnamed)) + (townOf(p) ? " (" + townOf(p) + ")" : "") + (p.osm_url ? ": " + p.osm_url : "")), ...(cut ? [own(txt.part)] : [])];
    const only = (k) => {
      const n = sites.flatMap((f, i) => (lacks(f, k) ? [i + 1] : []));
      return !list.length || n.length === sites.length ? "" : " " + own(txt.only).replace("{n}", n.join(", "));
    };
    return [put(txt.open, { where }), ...asked.map((k) => "- " + own(pack.data[k].ask) + only(k)), ...(basis.length ? ["", basis.join(" ")] : []),
      ...list, "", own(txt.close)].join("\n");
  };
  const out = [], known = [...shown(summary), "list"];
  for (const [id, r] of Object.entries(pack.recipients)) {
    const mine = chosen.filter((k) => known.includes(k) && pack.data[k] && pack.data[k].recipient === id);
    const sites = feats.filter((f) => mine.some((k) => k !== "list" && lacks(f, k)));
    const asked = (some) => mine.filter((k) => k === "list" || some.some((f) => lacks(f, k)));
    const all = asked(sites);
    if (!all.length) continue;
    const by = r.by || (place && ruleFor(r, sites).by);
    if (!place || !by) { out.push({ recipient: id, data: all, skipped: 0, letters: [{ key: "", name: "", data: all, text: write(r, all, sites) }] }); continue; }
    const groups = new Map();
    for (const f of sites) {
      for (const [k, name] of partiesOf(by, f.properties)) {
        if (!groups.has(k)) groups.set(k, { key: k, name, some: [] });
        groups.get(k).some.push(f);
      }
    }
    const named = [...groups.values()].sort((a, b) => a.name.localeCompare(b.name));
    out.push({ recipient: id, by, data: all, skipped: sites.filter((f) => !partiesOf(by, f.properties).size).length,
      letters: named.map(({ key, name, some }) => ({ key, name, data: asked(some), text: write(r, asked(some), some) })) });
  }
  return out;
}
// Destinatari per cui c'è davvero un testo: dove non si conosce alcun gestore non c'è a chi scrivere.
export const ready = (list) => list.filter((x) => x.letters.length).map((x) => x.recipient);
// Lettera da mostrare: quella già scelta, se c'è ancora, altrimenti la prima.
export const pickLetter = (list, key) => Math.max(0, list.findIndex((y) => y.key === key));

// Territorio dall'indirizzo: #IT, #IT/IT-25, #IT/IT-25/015146, oppure un sito solo: #IT/sito/w123. Un valore sconosciuto si ignora.
const SITE = "sito";
export function parseHash(hash) {
  let parts;
  try { parts = hash.replace(/^#/, "").split("/").map(decodeURIComponent); } catch (e) { parts = []; }
  const country = /^[A-Z]{2}$/.test(parts[0] || "") ? parts[0] : null;
  if (parts[1] === SITE) return { country, region: "", municipality: "", site: parts[2] || "" };
  return { country, region: parts[1] || "", municipality: parts[2] || "" };
}
export const makeHash = (country, region, municipality) =>
  "#" + [country, region, region && municipality].filter(Boolean).map(encodeURIComponent).join("/");
export const siteHash = (p, country) => (p.id ? makeHash(country, SITE, p.id) : makeHash(country));
export const placeHash = (p, country) =>
  makeHash(country, keyOf(areaOf(p)), keyOf((p.place || {}).municipality));

/* Stima delle emissioni di un territorio in t/anno. Per il paese intero vale il totale pubblicato, che può comprendere
   potenza nazionale non attribuita ad alcun sito: `extra` lo dice. `excluded`: siti smentiti, fuori dalla stima. */
export function estimate(feats, all, s, picked) {
  const mt = s.total_mtco2_y, out = feats.map((f) => outOfEstimate(f.properties));
  const excluded = out.filter((x) => x === "refuted").length, idle = out.filter((x) => x === "idle").length;
  const sum = picked ? subtotal(feats, s, outsideOf(feats, all, s)) : { low: mt.low * 1e6, central: mt.central * 1e6, high: mt.high * 1e6 };
  return { ...sum, excluded, idle, none: !(sum.high > 0), extra: !picked && s.unattributed_it_mw > 0 };
}
// Sito aperto dall'indirizzo: `null` se non c'è, e la pagina resta sul paese.
export const siteOf = (features, id) => (id && features.find((f) => f.properties.id === id)) || null;
// Quale dato dichiarato stringerebbe ancora la forbice di un sito: `null` se potenza e consumo ci sono già.
export function narrowing(p) {
  const need = ["power", "energy"].filter((k) => datumState(p, k, {}) !== "known");
  return need.length ? "gaps.narrow." + (need.length === 2 ? "both" : need[0]) : null;
}
/* La stima di un sito solo è quella della sua scheda: sommarla con la regola dei territori darebbe un'altra forbice. */
export function siteEstimate(p) {
  const out = outOfEstimate(p);
  return { ...p.tco2_y, excluded: out === "refuted" ? 1 : 0, idle: out === "idle" ? 1 : 0, none: !!out || !(p.tco2_y.high > 0), extra: false };
}
