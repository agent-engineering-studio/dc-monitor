/* Che cosa si sa davvero di un sito, a parole (issue #113). Funzione pura, senza pagina: la prova tests/test_site_facts.py.
   Restituisce chiavi dei testi. Il satellite racconta fatti (edificio visto, aria confrontata), mai una conferma
   della stima: per questo `seen` finisce sempre con la frase che lo dice. */
import { declaredView } from "./declared.js";

// Stati dove vale l'obbligo di pubblicazione della direttiva (UE) 2023/1791.
export const EU = new Set("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split(" "));

// Da che cosa viene la potenza usata nella stima: la frase cambia, il fatto che sia un calcolo no.
// `scaled`: la potenza è stata riportata al totale nazionale noto, e la scheda lo dice.
export function basis(p) {
  const d = p.declared, cb = p.calibration, { limit } = declaredView(d, cb);
  if (d && d.status === "used") return { key: "say.how.declared", scaled: false };
  if (limit && limit.key !== "calib.rangeLimited") {
    return { key: limit.key === "calib.capped" ? "say.how.capped" : "say.how.cappedOld", mw: limit.mw, scaled: false };
  }
  return { key: "say.how." + (p.kind in { building: 1, campus: 1 } ? p.kind : "point"),
    scaled: !!cb && cb.factor != null && cb.factor !== 1 };
}
// Che cosa dice davvero la fonte di una potenza dichiarata, in una frase.
export function declaredRole(p) {
  const { title } = declaredView(p.declared, p.calibration);
  return { "declared.used": "say.declared.used", "declared.cap": "say.declared.max", "declared.capLoose": "say.declared.max",
    "declared.target": "say.declared.target", "declared.oldCap": "say.declared.old" }[title] || "say.declared.other";
}
// Chi gestisce il sito: prima OpenStreetMap, poi una fonte citata (issue #126). `from` dice da dove viene il nome;
// «probable» è un legame dedotto da noi fra fonte e sito, e non basta a dire che il gestore è noto.
export function operatorOf(p) {
  if (p.operator) return { name: p.operator, from: "osm" };
  const c = (p.cited || {}).operator, all = c ? [c, ...(c.others || [])] : [];
  const sure = all.filter((x) => x.site_link === "certo"), names = (sure.length ? sure : all).map((x) => x.value).join(", ");
  return { name: names, from: sure.length ? "cited" : all.length ? "probable" : null };
}
// Che cosa ha misurato il satellite su questo sito: tutti e due, solo il terreno, solo l'aria o nulla di utile.
export function satellite(p) {
  const v = p.verification, ok = (x) => !!v && v[x].result !== "non_verificabile";
  return ok("building") ? (ok("no2") ? "meas" : "ground") : ok("no2") ? "air" : "nomeas";
}
// Lo storico è «rimasto uguale» solo se in tutte le esecuzioni lo sono valore centrale e forbice.
export function historyKey(rows) {
  const same = (k) => rows.every((r) => r.tco2_y[k] === rows[0].tco2_y[k]);
  if (!same("central")) return "history.caption";
  return same("low") && same("high") ? "history.same" : "history.range";
}

export function siteFacts(p, country) {
  const v = p.verification, d = p.declared;
  const seen = !v ? ["say.notRun"] : ["say.building." + v.building.result, "say.air." + v.no2.result, "say.notProof"];
  const unknown = [];
  if (!(d && d.status === "used")) unknown.push("say.unknown.power");
  unknown.push("say.unknown.energy");                         // nessuna fonte del progetto dà il consumo di un sito
  if (p.kind === "point") unknown.push("say.unknown.size");
  if (!["osm", "cited"].includes(operatorOf(p).from)) unknown.push("say.unknown.operator");
  // una centrale di rete accanto non dice nulla sui generatori del sito
  if (!Object.keys((p.onsite_generation || {}).by_class || {}).length) unknown.push("say.unknown.generators");
  return { seen, unknown, who: EU.has(country) ? "say.who" : "say.whoElsewhere" };
}
