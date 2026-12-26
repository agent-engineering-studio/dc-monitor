// Territorio scelto sulla mappa (issue #115): regione, provincia o comune, dai luoghi letti da OpenStreetMap.
// Funzioni pure, provate con Node in tests/test_territory.py. Valgono in ogni paese: dove un livello manca
// (l'Irlanda non ha regioni) si comincia dal successivo, e senza luoghi non si propone alcuna scelta.
import { outsideOf, totals } from "./sums.js";

export const LEVELS = { regione: "region", provincia: "province", comune: "municipality" };
const NAMES = Object.keys(LEVELS);
export const NOWHERE = { regione: "", provincia: "", comune: "" };

const area = (f, level) => (f.properties.place || {})[LEVELS[level]] || null;
const keyOf = (a) => (a ? a.code || a.name : "");
export const only = (v) => Object.fromEntries(NAMES.map((k) => [k, v[k] || ""]));
export const picked = (v) => NAMES.some((k) => v[k]);
export const inside = (feats, v) => feats.filter((f) => NAMES.every((k) => !v[k] || keyOf(area(f, k)) === v[k]));

// Voci di un livello con il numero di siti, in ordine alfabetico.
function options(feats, level) {
  const out = new Map();
  for (const f of feats) {
    const a = area(f, level), k = keyOf(a);
    if (!k) continue;
    if (!out.has(k)) out.set(k, { key: k, name: a.name, n: 0 });
    out.get(k).n += 1;
  }
  return [...out.values()].sort((a, b) => a.name.localeCompare(b.name));
}

/* Che cosa si può scegliere ora. Il primo livello che esiste c'è sempre; gli altri compaiono quando qualcosa è
   scelto, ciascuno ristretto ai livelli sopra. */
export function choices(feats, v) {
  const out = {}, above = { ...NOWHERE };
  let first = true;
  for (const k of NAMES) {
    const list = options(inside(feats, above), k);
    out[k] = first || picked(v) ? list : [];
    if (list.length) first = false;
    above[k] = v[k];
  }
  return out;
}

/* Scelta valida per questi siti, anche da un indirizzo scritto a mano: dal primo valore che non trova siti in poi si
   ignora, e il primo livello si completa (dal solo comune si ricava la regione). La provincia non si aggiunge: un
   filtro che nessuno ha scelto ridurrebbe l'elenco dei comuni senza dirlo. */
export function clean(feats, v) {
  const ok = { ...NOWHERE };
  let found = feats;
  for (const k of NAMES) {
    if (!v[k]) continue;
    const next = inside(found, { [k]: v[k] });
    if (!next.length) break;
    ok[k] = v[k]; found = next;
  }
  if (picked(ok)) {
    const first = NAMES.find((k) => found.some((f) => area(f, k)));
    ok[first] = ok[first] || keyOf(area(found.find((f) => area(f, first)), first));
  }
  return ok;
}

// Una scelta nuova a un livello azzera i livelli sotto.
export function choose(feats, v, level, key) {
  const next = only(v);
  next[level] = key;
  NAMES.slice(NAMES.indexOf(level) + 1).forEach((k) => { next[k] = ""; });
  return clean(feats, next);
}

export function nameOf(feats, v) {
  const level = NAMES.filter((k) => v[k]).pop(), f = level && inside(feats, v)[0];
  return f ? area(f, level).name : "";
}

// Territorio per la pagina delle lacune, che ha due livelli: regione (o provincia, dove manca) e comune.
export const forGaps = (v) => [v.regione || v.provincia, v.comune];

/* Riepilogo del solo territorio, con la forma di quello del paese. Le voci che valgono solo per il paese intero
   (copertura, cambi, potenza non attribuita) si tolgono: attribuirle a un territorio sarebbe un'invenzione. */
export function summaryOf(s, all, v) {
  const feats = inside(all, v), t = totals(feats, s, outsideOf(feats, all, s));
  const kinds = { building: 0, campus: 0, point: 0 };
  feats.forEach((f) => { kinds[f.properties.kind] += 1; });
  const each = (x) => ({ low: x, central: x, high: x });     // potenza non attribuita, con la rete media del paese
  const scale = (r, k) => ({ low: r.low * k, central: r.central * k, high: r.high * k });
  // il totale del paese rifatto dai siti, non quello arrotondato del riepilogo: conta nei paesi piccoli
  const whole = s.zone ? s.zone.national.total_mtco2_y.central
    : totals(s.unattributed_it_mw ? [...all, { properties: { it_mw: each(s.unattributed_it_mw) } }] : all, s).tco2.central * 1e-6;
  const mt = scale(t.tco2, 1e-6);
  return {
    ...s, zone: undefined, sites: feats.length, sites_by_kind: kinds, total_mtco2_y: mt, total_it_mw: t.mw,
    total_twh_y: scale(t.mwh, 1e-6), coverage: null, changes: null, unattributed_it_mw: 0,
    ...(s.service ? { service: { ...s.service, not_in_service: feats.filter((f) => f.properties.service).map((f) => f.properties.id) } } : {}),
    territory: { name: nameOf(all, v), level: NAMES.filter((k) => v[k]).pop(), boxed: !!s.zone, share: whole > 0 ? mt.central / whole : null },
  };
}

/* File Excel di una regione (issue #129): risposta dell'API e nome da dare al file, lo stesso di file_name in
   pipeline/workbook.py. Senza un codice non c'è un file. */
export function excelFile(country, region, lang) {
  if (!region || !/^[A-Z]{2}-[A-Z0-9]{1,3}$/.test(region.code || "")) return null;
  const slug = region.name.normalize("NFKD").replace(/[^\x00-\x7f]/g, "").replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return { path: "/api/countries/" + encodeURIComponent(country) + "/regions/" + region.code + "/excel?lang=" + lang,
    name: "dc-monitor_" + region.code + (slug ? "_" + slug : "") + ".xlsx" };
}
// Regione del territorio scelto; dove le regioni non ci sono, la provincia.
export function regionOf(feats, v) {
  if (!picked(v)) return null;
  const f = inside(feats, v)[0], a = f ? f.properties.place : {};
  return a.region || a.province || null;
}
