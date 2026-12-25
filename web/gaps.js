/* Che cosa manca in un territorio (issue #113). Funzioni pure, provate con Node in tests/test_gaps_page.py.
   Vale per ogni paese: le lacune si ricavano dai siti. Norme, enti e testi della richiesta stanno invece nel
   pacchetto del paese, web/countries/XX.json. */
import { EU, siteFacts } from "./facts.js";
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

/* Siti a cui manca ciascun dato. `checked` dice quanti siti il satellite ha controllato: senza verifica
   le due voci del satellite non si contano, perché «non controllato» non è «non controllabile». */
export function gaps(feats, country) {
  const n = { power: 0, energy: 0, operator: 0, size: 0, generators: 0, building: 0, air: 0 };
  let checked = 0;
  for (const { properties: p } of feats) {
    for (const k of siteFacts(p, country).unknown) {
      const id = k.slice("say.unknown.".length);
      if (id in n) n[id] += 1;
    }
    if (!p.verification) continue;
    checked += 1;
    if (p.verification.building.result === "non_verificabile") n.building += 1;
    if (p.verification.no2.result === "non_verificabile") n.air += 1;
  }
  return { sites: feats.length, checked, n };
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

// Riempie i segnaposto {region}, {municipality} e {country}; dove il territorio non è scelto resta il testo di ripiego.
export const fill = (text, vars) => text.replace(/\{(region|municipality|country)\}/g, (m, k) => vars[k]);
