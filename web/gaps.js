/* Che cosa manca in un territorio e a chi chiederlo (issue #113 e #127). Funzioni pure, provate con Node in tests/test_gaps_page.py.
   Vale per ogni paese: le lacune si ricavano dai siti. Norme, enti e testi della richiesta stanno invece nel
   pacchetto del paese, web/countries/XX.json. */
import { datumState, EU, operatorOf, SEARCHED } from "./facts.js";
import { outsideOf, subtotal } from "./sums.js";

// Paesi con un pacchetto proprio. Gli altri usano quello europeo o quello senza norme.
export const PACKS = ["IT"];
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
export const unplaced = (feats) => feats.filter((f) => !keyOf(areaOf(f.properties)));

// Dati di ogni sito, dal più pesante per la stima. L'elenco ufficiale dei siti («list») riguarda invece tutto il paese.
export const DATA = ["power", "energy", "generators", "ground_air", "size", "opening", "operator"];
// Ciò che l'istantanea non ha mai letto non si chiama mancante: la pagina non ne parla.
export const shown = (s) => DATA.filter((k) => (k !== "opening" || !!s.cited) && (k !== "ground_air" || !!(s.air_stations || {}).performed));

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

// Dove si è cercato un dato che a questi siti manca: ogni pagina una volta sola.
export function searchesFor(s, datum, feats) {
  const left = datum === "list" ? [] : feats.map((f) => f.properties).filter((p) => datumState(p, datum, s) !== "known");
  const scopes = new Set(["*", ...left.flatMap((p) => [p.id, keyOf((p.place || {}).region)])]), seen = new Set();
  return (s.source_searches || []).filter((r) => r.datum === datum && scopes.has(r.scope)
    && !seen.has(r.url + r.note) && seen.add(r.url + r.note));
}

// Dati che ci sono già, con quanti siti li hanno e da quali fonti del riepilogo vengono.
const FROM = { position: ["openstreetmap.org"], size: ["openstreetmap.org"], operator: ["openstreetmap.org", "calibration_sites.csv"],
  power: ["declared_power.csv"], energy: ["declared_energy.csv"], opening: ["calibration_sites.csv"], ground_air: ["dati.lombardia.it"] };
export function available(feats, s) {
  const count = (k) => feats.filter((f) => datumState(f.properties, k, s) === "known").length;
  return ["position", "size", "operator", ...shown(s).filter((k) => k !== "size" && k !== "operator")]
    .map((k) => ({ datum: k, n: k === "position" ? feats.length : count(k),
      sources: (s.sources || []).filter((x) => (FROM[k] || []).some((u) => (x.url || "").includes(u))) }))
    .filter((x) => x.n > 0);
}

// Nome del gestore a cui si può scrivere: da OpenStreetMap o da una fonte citata.
const writeTo = (p) => { const o = operatorOf(p); return o.from === "probable" ? "" : o.name; };
const townOf = (p) => ((p.place || {}).municipality || {}).name || "";

/* La richiesta (issue #127): apertura e chiusura uguali per tutti; cambiano dati, norma e destinatario. Una voce per
   tipo di destinatario, e chiede solo ciò che manca. Con un territorio scelto (`place`) il testo elenca i siti, e
   gestori e Comuni hanno una lettera ciascuno con i soli siti propri: `skipped` conta quelli di cui non si sa il
   gestore. Senza territorio il testo è generale. Nessun segnaposto da riempire. */
export function letters({ pack, summary, feats, chosen, place, country, lang }) {
  const own = (v) => (typeof v === "string" ? v : v[lang]), txt = pack.request;
  const lacks = (f, k) => k === "list" || datumState(f.properties, k, summary) !== "known";
  const put = (v, vars) => own(v).replace(/\{(place|country|where)\}/g, (m, k) => vars[k]);
  const write = (r, asked, sites) => {
    const where = put(place ? txt.where : r.everywhere, { place, country });
    const list = !place || asked.every((k) => k === "list") ? [] : ["", own(txt.sites), ...sites.map(({ properties: p }) =>
      "- " + (p.name || own(txt.unnamed)) + (townOf(p) ? " (" + townOf(p) + ")" : "") + (p.osm_url ? ": " + p.osm_url : ""))];
    return [put(txt.open, { where }), ...asked.map((k) => "- " + own(pack.data[k].ask)), ...(r.basis ? ["", own(r.basis)] : []),
      ...list, "", own(txt.close)].join("\n");
  };
  const out = [];
  for (const [id, r] of Object.entries(pack.recipients)) {
    const mine = chosen.filter((k) => pack.data[k] && pack.data[k].recipient === id);
    const sites = feats.filter((f) => mine.some((k) => k !== "list" && lacks(f, k)));
    const asked = (some) => mine.filter((k) => k === "list" || some.some((f) => lacks(f, k)));
    const all = asked(sites);
    if (!all.length) continue;
    if (!place || !r.by) { out.push({ recipient: id, data: all, skipped: 0, letters: [{ name: "", text: write(r, all, sites) }] }); continue; }
    const groups = new Map(), name = r.by === "operator" ? writeTo : townOf;
    for (const f of sites) {
      const k = name(f.properties);
      if (k) groups.set(k, (groups.get(k) || []).concat(f));
    }
    const named = [...groups].sort((a, b) => a[0].localeCompare(b[0]));
    out.push({ recipient: id, data: all, skipped: sites.filter((f) => !name(f.properties)).length,
      letters: named.map(([k, some]) => ({ name: k, text: write(r, asked(some), some) })) });
  }
  return out;
}

// Territorio dall'indirizzo: #IT, #IT/IT-25, #IT/IT-25/015146. Un valore sconosciuto si ignora.
export function parseHash(hash) {
  let parts;
  try { parts = hash.replace(/^#/, "").split("/").map(decodeURIComponent); } catch (e) { parts = []; }
  return { country: /^[A-Z]{2}$/.test(parts[0] || "") ? parts[0] : null, region: parts[1] || "", municipality: parts[2] || "" };
}
export const makeHash = (country, region, municipality) =>
  "#" + [country, region, region && municipality].filter(Boolean).map(encodeURIComponent).join("/");
export const siteHash = (p, country) =>
  makeHash(country, keyOf(areaOf(p)), keyOf((p.place || {}).municipality));

/* Stima delle emissioni di un territorio in t/anno. Per il paese intero vale il totale pubblicato, che può comprendere
   potenza nazionale non attribuita ad alcun sito: `extra` lo dice. `excluded`: siti smentiti, fuori dalla stima. */
export function estimate(feats, all, s, picked) {
  const mt = s.total_mtco2_y, excluded = feats.filter((f) => (f.properties.verification || {}).status === "smentito").length;
  const sum = picked ? subtotal(feats, s, outsideOf(feats, all, s)) : { low: mt.low * 1e6, central: mt.central * 1e6, high: mt.high * 1e6 };
  return { ...sum, excluded, none: !(sum.high > 0), extra: !picked && s.unattributed_it_mw > 0 };
}
