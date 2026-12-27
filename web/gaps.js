/* Che cosa manca in un territorio e chi lo sa (issue #113 e #177). Funzioni pure, provate con Node in tests/test_gaps_page.py.
   Vale per ogni paese: i dati mancanti si ricavano dai siti. Norme ed enti stanno invece nel pacchetto del paese,
   web/countries/XX.json. */
import { DATA, datumState, EU, operatorOf, outOfEstimate, searchBehind, SEARCHED, shown } from "./facts.js";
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

/* Perché il satellite non ha potuto controllare un sito (issue #183). La causa si ricava dal motivo scritto dalla verifica,
   che c'è anche nelle istantanee vecchie; un motivo sconosciuto vale «other», mai una causa sbagliata. */
const CAUSES = { building: [["point", /mapped as a point/], ["small", /^footprint below/], ["lot", /^the outline is a plot of land/]],
  air: [["weak", /below sensitivity/], ["time", /opening date|months/], ["refuted", /site refuted/]] };
export function blindCause(p, k) {
  const v = (p.verification || {})[k === "air" ? "no2" : k];
  if (!v || v.result !== "non_verificabile") return null;
  return (CAUSES[k].find(([, re]) => re.test(v.reason_en || "")) || ["other"])[0];
}
export function blindCauses(feats, k) {
  const all = feats.map((f) => blindCause(f.properties, k)).filter(Boolean);
  return [...CAUSES[k].map(([c]) => c), "other"].map((cause) => ({ cause, n: all.filter((c) => c === cause).length })).filter((x) => x.n);
}

// Le due mappe Copernicus del costruito, contate sui siti per cui la pipeline le ha chieste; `null` se non c'è nessuna lettura.
export function builtCounts(feats) {
  const read = feats.map((f) => f.properties.built).filter(Boolean), out = {};
  for (const layer of ["land_cover", "height"]) {
    const rows = read.map((b) => b[layer]).filter(Boolean), n = {};
    rows.forEach((r) => { n[r.result] = (n[r.result] || 0) + 1; });
    out[layer] = { of: rows.length, year: (rows[0] || {}).year, n };
  }
  return read.length ? out : null;
}

/* Che cosa manca su OpenStreetMap: `null` se l'istantanea non lo dice ancora. `inside` e `near` contano i punti con un edificio
   già disegnato attorno o vicino; `looked` quanti punti sono stati letti. */
export function osmGaps(feats) {
  const props = feats.map((f) => f.properties).filter((p) => p.osm_missing);
  if (!props.length) return null;
  const looked = props.filter((p) => p.osm_candidates), inside = looked.filter((p) => p.osm_candidates.some((c) => c.contains)).length;
  return { of: props.length, sites: feats.filter((f) => (f.properties.osm_missing || []).length),
    items: ["outline", "name", "operator", "levels"].map((item) => ({ item, n: props.filter((p) => p.osm_missing.includes(item)).length })).filter((x) => x.n),
    looked: looked.length, inside, near: looked.filter((p) => p.osm_candidates.length).length - inside };
}
const OSM_KIND = { n: "node", w: "way", r: "relation" };
export function osmLinks(id) {
  const m = /^([nwr])(\d+)$/.exec(id || "");
  return m && { page: `https://www.openstreetmap.org/${OSM_KIND[m[1]]}/${m[2]}`, edit: `https://www.openstreetmap.org/edit?${OSM_KIND[m[1]]}=${m[2]}` };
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

// A che punto siamo (pagina «Cosa manca» e riquadro della mappa): siti con un valore dichiarato, sul totale.
export function declaredCounts(feats, s) {
  const have = available(feats, s), n = (k) => (have.find((x) => x.datum === k) || { n: 0 }).n;
  return { power: n("power"), energy: n("energy"), total: feats.length };
}

const townOf = (p) => ((p.place || {}).municipality || {}).name || "";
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
