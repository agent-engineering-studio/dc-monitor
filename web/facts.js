/* Che cosa si sa davvero di un sito, a parole (issue #113). Funzione pura, senza pagina: la prova tests/test_site_facts.py.
   Restituisce chiavi dei testi. Il satellite racconta fatti (edificio visto, aria confrontata), mai una conferma
   della stima: per questo `seen` finisce sempre con la frase che lo dice. */
import { declaredView } from "./declared.js";

// Stati dove vale l'obbligo di pubblicazione della direttiva (UE) 2023/1791.
export const EU = new Set("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split(" "));

// Da che cosa viene la potenza usata nella stima: la frase cambia, il fatto che sia un calcolo no.
export function basis(p) {
  const d = p.declared, { limit } = declaredView(d, p.calibration);
  if (d && d.status === "used") return { key: "say.how.declared" };
  if (limit && limit.key === "calib.capped") return { key: "say.how.capped", mw: limit.mw };
  return { key: "say.how." + (p.kind in { building: 1, campus: 1 } ? p.kind : "point") };
}
// Che cosa dice davvero la fonte di una potenza dichiarata, in una frase.
export function declaredRole(p) {
  const { title } = declaredView(p.declared, p.calibration);
  return { "declared.used": "say.declared.used", "declared.cap": "say.declared.max", "declared.capLoose": "say.declared.max",
    "declared.target": "say.declared.target" }[title] || "say.declared.other";
}
// Il satellite ha misurato qualcosa di utile su questo sito?
export const measured = (p) => !!p.verification
  && [p.verification.building.result, p.verification.no2.result].some((r) => r !== "non_verificabile");

export function siteFacts(p, country) {
  const v = p.verification, d = p.declared;
  const seen = !v ? ["say.notRun"] : ["say.building." + v.building.result, "say.air." + v.no2.result, "say.notProof"];
  const unknown = [];
  if (!(d && d.status === "used")) unknown.push("say.unknown.power");
  unknown.push("say.unknown.energy");                         // nessuna fonte del progetto dà il consumo di un sito
  if (p.kind === "point") unknown.push("say.unknown.size");
  // con una fonte citata nella scheda il gestore si legge lì: manca solo su OpenStreetMap
  if (!p.operator && !(d && d.source_url)) unknown.push("say.unknown.operator");
  // una centrale di rete accanto non dice nulla sui generatori del sito
  if (!Object.keys((p.onsite_generation || {}).by_class || {}).length) unknown.push("say.unknown.generators");
  return { seen, unknown, who: EU.has(country) ? "say.who" : "say.whoElsewhere" };
}
