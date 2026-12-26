// Stima e dato dichiarato dal gestore (issue #167). Funzioni pure, provate con Node in tests/test_estimate_vs_declared.py.
//
// `estimate_without_declared` è ciò che il modello direbbe del sito senza il suo dato. Lo scrive la pipeline: qui non si
// calcola nessuna stima. Dentro o fuori dalla forbice si decide sulle cifre mostrate, così la pagina non si contraddice:
// la potenza dichiarata come la scrive la fonte, il consumo in MWh interi, la forbice con i decimali della pagina.
const round = (x, decimals) => Math.round(x * 10 ** decimals) / 10 ** decimals;

function line(what, declared, estimate, decimals) {
  return { what, declared, estimate, change: estimate.central / declared - 1,
    inside: round(estimate.low, decimals) <= declared && declared <= round(estimate.high, decimals) };
}

export function comparisons(p) {
  const w = p.estimate_without_declared || {}, d = p.declared, e = p.declared_energy, rows = [];
  if (w.mwh_y && e && e.status === "used" && e.energy_mwh > 0) rows.push(line("energy", Math.round(e.energy_mwh), w.mwh_y, 0));
  if (w.it_mw && d && d.status === "used" && d.it_mw > 0) rows.push(line("power", d.it_mw, w.it_mw, 1));
  return rows;
}

// Il doppio e la metà sono ugualmente lontani: si ordina sul rapporto, non sulla differenza in percentuale.
const distance = (rows) => Math.max(...rows.map((r) => Math.abs(Math.log(r.change + 1))));

export const compared = (features) => features.map((f) => ({ p: f.properties, rows: comparisons(f.properties) }))
  .filter((x) => x.rows.length).sort((a, b) => distance(b.rows) - distance(a.rows));

// Che cosa mostra la sezione: null se i dati pubblicati non hanno il confronto, altrimenti i siti del territorio scelto.
export const section = (summary, features) => (summary.declared_comparison && summary.declared_comparison.performed
  ? { total: features.length, sites: compared(features) } : null);
