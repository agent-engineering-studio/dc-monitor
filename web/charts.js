/* Grafici di «Cosa manca» e del riquadro della mappa (issue #177). Funzioni pure, provate con Node in tests/test_charts.py;
   solo `spanBar` disegna. Qui non si stima nulla: si contano i siti e si leggono i valori scritti dalla pipeline. */
import { basis, datumState, missingOf, outOfEstimate, shown } from "./facts.js";
import { regions, unplaced } from "./gaps.js";
import { outsideOf, subtotal } from "./sums.js";

/* Una barra per dato, dal più noto al meno noto: quanti siti per ogni stato. La somma delle parti è il numero dei siti.
   Un'istantanea senza registro delle ricerche dà «missing»: manca, e non sappiamo se è stato cercato. */
export const PARTS = ["known", "partial", "closed", "notfound", "unsearched", "missing"];
export function datumBars(feats, s) {
  return shown(s).map((datum) => {
    const n = {};
    feats.forEach((f) => { const x = datumState(f.properties, datum, s) || "missing"; n[x] = (n[x] || 0) + 1; });
    return { datum, known: n.known || 0, parts: PARTS.filter((x) => n[x]).map((x) => [x, n[x]]) };
  }).sort((a, b) => b.known - a.known);
}

// Regioni per dati: quanti siti di ogni regione hanno il dato. Le colonne seguono l'ordine delle barre.
export function regionGrid(feats, s) {
  const data = datumBars(feats, s).map((x) => x.datum);
  return { data, rows: regions(feats).map((r) => ({ key: r.key, name: r.name, total: r.feats.length,
    known: data.map((k) => r.feats.filter((f) => datumState(f.properties, k, s) === "known").length) })) };
}

/* Il calcolo in riquadri: da dove viene ogni valore. `from` è declared, estimated, mixed, assumption o published.
   `n` conta i siti con una potenza o un PUE dichiarati, `energy` quelli in cui il consumo dichiarato prende il posto dei
   primi tre passi. I siti fuori dalla stima non si contano. */
export function calcBoxes(feats, s) {
  const inside = feats.map((f) => f.properties).filter((p) => !outOfEstimate(p));
  if (!inside.length) return null;
  const a = s.assumptions || {}, uses = (p, k) => !!p[k] && p[k].status === "used";
  const energy = inside.filter((p) => uses(p, "declared_energy")).length, rest = inside.filter((p) => !uses(p, "declared_energy"));
  const from = (n, other) => (n === 0 ? other : n === rest.length ? "declared" : "mixed");
  const power = rest.filter((p) => uses(p, "declared")).length, pue = rest.filter((p) => uses(p, "declared") && p.declared.pue).length;
  const grid = inside.map((p) => p.ci_g_kwh || s.carbon_intensity_g_kwh);
  const span = (r) => (r ? { low: r.low, high: r.high } : null);
  const first = rest.length ? [
    { box: "power", from: from(power, "estimated"), n: power },
    { box: "servers", from: "assumption", span: span(a.load_factor) },
    { box: "cooling", from: from(pue, "assumption"), n: pue, span: span(a.pue) },
  ] : [{ box: "energy", from: "declared", n: energy }];
  return { energy, boxes: [...first, { box: "grid", from: "published", span: { low: Math.min(...grid), high: Math.max(...grid) } }] };
}

/* Un sito con il consumo dichiarato accanto a uno di grandezza simile con la potenza stimata dalla superficie: il più
   vicino per valore centrale, in proporzione, fra quelli con un nome. `null` se uno dei due non c'è. */
export function pair(feats) {
  const list = feats.map((f) => f.properties).filter((p) => p.name && !outOfEstimate(p) && p.tco2_y.central > 0);
  const big = (a, b) => b.tco2_y.central - a.tco2_y.central;
  const declared = list.filter((p) => p.declared_energy && p.declared_energy.status === "used").sort(big)[0];
  if (!declared) return null;
  const far = (p) => Math.abs(Math.log(p.tco2_y.central / declared.tco2_y.central));
  const estimated = list.filter((p) => p !== declared && !(p.declared_energy && p.declared_energy.status === "used")
    && basis(p).key === "say.how.building").sort((a, b) => far(a) - far(b))[0];
  return estimated ? { declared, estimated } : null;
}

// Quanti dei dati che servono si hanno per un sito, e la classe di colore sulla mappa: 4 vuol dire «4 o più».
export const knownCount = (p, s) => shown(s || {}).length - missingOf(p, s).length;
export const knownClass = (p, s) => String(Math.min(4, knownCount(p, s)));

/* CO₂ stimata per regione, dalla più alta: la stessa somma che si legge scegliendo la regione. `none`: non c'è una stima,
   che non è zero. `lost` conta i siti senza territorio. */
export function regionTotals(all, s) {
  const rows = regions(all).map((r) => {
    const tco2 = subtotal(r.feats, s, outsideOf(r.feats, all, s));
    return { key: r.key, name: r.name, level: (r.feats[0].properties.place || {}).region ? "regione" : "provincia", sites: r.feats.length, tco2, none: !(tco2.high > 0) };
  }).sort((a, b) => b.tco2.central - a.tco2.central);
  return { rows, max: Math.max(0, ...rows.map((r) => r.tco2.high)), lost: unplaced(all).length };
}

// L'NO₂ si vede solo con «Aria della zona», e mai nella vista mondiale dove i dati non ci sono.
export const showsNo2 = (mode, tint) => mode === "country" && tint === "zone";

// Dove cominciano e finiscono barra e tacca, in percentuale di una scala da zero a `max`.
export function spanAt(r, max) {
  const at = (x) => (max > 0 ? Math.min(100, Math.max(0, (100 * x) / max)) : 0);
  return { left: at(r.low), width: at(r.high) - at(r.low), mid: at(r.central) };
}
export function spanBar(r, max) {
  const track = document.createElement("div"), at = spanAt(r, max);
  track.className = "step-bar";
  track.setAttribute("aria-hidden", "true");            // le cifre stanno sempre scritte accanto
  for (const [cls, css] of [["sb-range", { left: at.left, width: at.width }], ["sb-mid", { left: at.mid }]]) {
    const x = document.createElement("span");
    x.className = cls;
    Object.entries(css).forEach(([k, v]) => { x.style[k] = v + "%"; });
    track.append(x);
  }
  return track;
}
