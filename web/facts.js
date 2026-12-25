/* Che cosa si sa davvero di un sito, a parole (issue #113). Funzione pura, senza pagina: la prova tests/test_site_facts.py.
   Restituisce chiavi dei testi. Il satellite racconta fatti (edificio visto, aria confrontata), mai una conferma
   della stima: per questo `seen` finisce sempre con la frase che lo dice. */
export function siteFacts(p) {
  const v = p.verification, d = p.declared;
  const seen = !v ? ["say.notRun"] : ["say.building." + v.building.result, "say.air." + v.no2.result, "say.notProof"];
  const unknown = [];
  if (!(d && d.status === "used")) unknown.push("say.unknown.power");
  unknown.push("say.unknown.energy");                         // nessuna fonte del progetto dà il consumo di un sito
  if (p.kind === "point") unknown.push("say.unknown.size");
  if (!p.operator) unknown.push("say.unknown.operator");
  if (!p.onsite_generation) unknown.push("say.unknown.generators");
  return { seen, unknown };
}
