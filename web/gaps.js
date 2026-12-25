/* Che cosa manca in un territorio (issue #113). Funzioni pure, provate con Node in tests/test_gaps_page.py.
   Vale per ogni paese: le lacune si ricavano dai siti. Norme, enti e testi della richiesta stanno invece nel
   pacchetto del paese, web/countries/XX.json. */
import { EU, siteFacts } from "./facts.js";

// Paesi con un pacchetto proprio. Gli altri usano quello europeo o quello senza norme.
export const PACKS = ["IT"];
export const packFor = (country) => (PACKS.includes(country) ? country : EU.has(country) ? "EU" : "other");

const keyOf = (area) => (area ? area.code || area.name : "");

// Territori con almeno un sito, dal più popolato: regioni, e comuni dentro una regione.
function group(feats, level) {
  const out = new Map();
  for (const f of feats) {
    const a = (f.properties.place || {})[level], k = keyOf(a);
    if (!k) continue;
    if (!out.has(k)) out.set(k, { key: k, name: a.name, code: a.code || null, feats: [] });
    out.get(k).feats.push(f);
  }
  return [...out.values()].sort((a, b) => b.feats.length - a.feats.length || a.name.localeCompare(b.name));
}
export const regions = (feats) => group(feats, "region");
export const municipalities = (feats) => group(feats, "municipality");
export const unplaced = (feats) => feats.filter((f) => !keyOf((f.properties.place || {}).region));

/* Siti a cui manca ciascun dato. `checked` dice quanti siti il satellite ha controllato: senza verifica
   le due voci del satellite non si contano, perché «non controllato» non è «non controllabile». */
export function gaps(feats, country) {
  const n = { power: 0, operator: 0, size: 0, generators: 0, building: 0, air: 0 };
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
  makeHash(country, keyOf((p.place || {}).region), keyOf((p.place || {}).municipality));

// Riempie i segnaposto {region}, {municipality} e {country}; dove il territorio non è scelto resta il testo di ripiego.
export const fill = (text, vars) => text.replace(/\{(region|municipality|country)\}/g, (m, k) => vars[k]);
