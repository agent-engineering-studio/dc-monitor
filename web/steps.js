/* I passi con cui si arriva alle emissioni di un sito (issue #172). Funzioni pure, provate con Node in tests/test_site_steps.py.
   Qui non si stima nulla: i valori sono quelli scritti dalla pipeline. Fa eccezione la forbice della potenza «dalla
   superficie», di cui la pipeline scrive il solo valore centrale: si ricava dalle stesse ipotesi, che sono nel riepilogo. */
import { basis, documentedArea, outOfEstimate } from "./facts.js";
import { declaredView } from "./declared.js";

const spread = (central, r) => ({ low: (central * r.low) / r.central, central, high: (central * r.high) / r.central });

/* Passi del sito, dal dato di partenza alla CO₂. `origin`: «est» stimato, «decl» dichiarato da una fonte, `null` letto dalla
   mappa. `how` è la chiave della frase che spiega il passo. Vuoto se il sito è fuori dalla stima: zero non è un passo. */
export function steps(p, summary) {
  if (outOfEstimate(p)) return [];
  const out = [], how = basis(p), cb = p.calibration, a = (summary || {}).assumptions || {};
  const said = !!p.declared && p.declared.status === "used", drawn = p.kind === "building" || p.kind === "campus";
  if (!said) {
    const doc = documentedArea(p);
    out.push(doc ? { key: "areaDoc", m2: doc.area_m2, origin: "decl", how: "say.how.areaDoc" }
      : { key: drawn ? "area" : "point", m2: drawn ? p.footprint_m2 || null : null, origin: null,
        how: "say.how." + (drawn ? p.kind : "point") });
    const r = drawn ? a.density_kw_m2 : a.point_mw;
    if (cb && cb.geometry_mw > 0 && cb.factor !== 1 && r && r.central > 0) {
      out.push({ key: "geometry", origin: "est", unit: "MW", value: spread(cb.geometry_mw, r), how: null });
    }
  }
  const capped = /^say\.how\.(capped|scaledCap)/.test(how.key);
  out.push({ key: "power", origin: said ? "decl" : "est", unit: "MW", value: p.it_mw, mw: how.mw,
    how: said || capped ? how.key : how.scaled ? "say.how.scaled" : null });
  const e = p.declared_energy, used = !!e && e.status === "used";
  out.push({ key: "energy", origin: used ? "decl" : "est", unit: "MWh", value: p.mwh_y, how: used ? "say.how.energy" : null });
  out.push({ key: "co2", origin: "est", unit: "t", value: p.tco2_y, how: null });
  return out;
}

/* Potenza di una fonte che non prende il posto della stima: resta in vista accanto alla nostra, anche quando non va
   d'accordo. `limits`: è un massimo che il calcolo non supera, quindi non si può dire «non usata». */
export function unused(p) {
  const d = p.declared;
  if (!d || d.status === "used" || !(d.it_mw > 0)) return null;
  const { value, title } = declaredView(d, p.calibration);
  return { mw: d.it_mw, value, limits: ["declared.cap", "declared.capLoose", "declared.capElectric", "declared.capLooseElectric", "declared.oldCap"].includes(title) };
}

// Scala comune dei passi in MW, da zero al valore più alto: così le barre e il valore della fonte si confrontano a occhio.
export function megawattScale(list, other) {
  return Math.max(0, ...list.filter((s) => s.unit === "MW").map((s) => s.value.high), other ? other.mw : 0);
}

/* Posizioni da 0 a 100 dell'NO2 della zona fra il valore più basso e il più alto dei siti. La soglia nostra è sempre dentro
   la scala. `null` senza un termine di paragone. */
export function airScale(umol, span, limit) {
  if (umol == null || !span || !(limit > 0)) return null;
  const low = Math.min(span.low, limit, umol), high = Math.max(span.high, limit, umol);
  const at = (v) => (100 * (v - low)) / (high - low);
  return high > low ? { low, high, site: at(umol), limit: at(limit) } : null;
}
