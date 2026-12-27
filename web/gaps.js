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

// Che cosa manca su OpenStreetMap a un sito (issue #183). Stesse regole di pipeline/osm_missing.py: un test le confronta.
export function osmMissing(p) {
  const point = p.kind === "point";
  const lacks = { outline: point, name: !p.name, operator: !p.operator, levels: p.kind === "building" && !p.levels };
  return ["outline", "name", "operator", "levels"].filter((k) => lacks[k]);
}
// Collegamento all'editor di OpenStreetMap sull'oggetto del sito: null se l'indirizzo non è quello di un oggetto OSM.
export function osmEditUrl(url) {
  const m = /^https:\/\/www\.openstreetmap\.org\/(node|way|relation)\/(\d+)$/.exec(url || "");
  return m ? "https://www.openstreetmap.org/edit?" + m[1] + "=" + m[2] : null;
}
// Perché il satellite non ha controllato, e quindi che cosa può colmare il limite: conteggi per causa.
const airCause = (r) => (/^potenza stimata/.test(r) ? "power" : /^(data di apertura|mesi insufficienti|entrata in esercizio)/.test(r) ? "months" : "other");
// La causa dell'aria viene dal motivo scritto dalla pipeline: la potenza di un sito fuori dal calcolo è zero e inganna.
export function blindCauses(feats) {
  const out = { building: { point: 0, small: 0, other: 0 }, air: { power: 0, months: 0, other: 0 } };
  for (const { properties: p } of feats) {
    const v = p.verification;
    if (!v) continue;
    if (v.building.result === "non_verificabile")
      out.building[p.kind === "point" ? "point" : /^impronta sotto/.test(v.building.reason || "") ? "small" : "other"] += 1;
    if (v.no2.result === "non_verificabile") out.air[airCause(v.no2.reason || "")] += 1;
  }
  return out;
}
