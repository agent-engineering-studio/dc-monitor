/* Che cosa si sa davvero di un sito, a parole (issue #113). Funzione pura, senza pagina: la prova tests/test_site_facts.py.
   Restituisce chiavi dei testi. Il satellite racconta fatti (edificio visto, aria confrontata), mai una conferma
   della stima: per questo `seen` finisce sempre con la frase che lo dice. */
// Stati dove vale l'obbligo di pubblicazione della direttiva (UE) 2023/1791.
export const EU = new Set("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split(" "));

export function siteFacts(p, country) {
  const v = p.verification, d = p.declared;
  const seen = !v ? ["say.notRun"] : ["say.building." + v.building.result, "say.air." + v.no2.result, "say.notProof"];
  const unknown = [];
  if (!(d && d.status === "used")) unknown.push("say.unknown.power");
  unknown.push("say.unknown.energy");                         // nessuna fonte del progetto dà il consumo di un sito
  if (p.kind === "point") unknown.push("say.unknown.size");
  if (!p.operator) unknown.push("say.unknown.operator");
  // una centrale di rete accanto non dice nulla sui generatori del sito
  if (!Object.keys((p.onsite_generation || {}).by_class || {}).length) unknown.push("say.unknown.generators");
  return { seen, unknown, who: EU.has(country) ? "say.who" : "say.whoElsewhere" };
}
