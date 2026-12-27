/* Che cosa dice la scheda di una potenza dichiarata (issue #103). Funzione pura, senza pagina: la prova
   tests/test_declared_card.py. d: `declared` del sito; cb: `calibration`. Restituisce chiavi dei testi.

   Un dato è un massimo documentato solo se lo dicono i dati. Le istantanee vecchie non hanno `bound_kind`:
   lì una stima fermata si descrive com'è, senza presentare la fonte come un massimo.
   Una potenza elettrica totale limita quella IT, che ne è una parte (issue #195): ha testi suoi, perché la fonte non la
   presenta come un massimo di progetto. */
export function declaredView(d, cb) {
  const electric = !!(d && d.cap && d.power_kind === "elettrica");
  const documented = electric || !!(d && d.cap && d.bound_kind === "superiore");
  const kind = electric ? "Electric" : "";
  const stopped = cb ? (cb.capped_at_mw != null ? cb.capped_at_mw : cb.range_limit_mw) : null;
  const old = stopped != null && !documented;
  const used = !!d && d.status === "used";
  // con `range_scale` il massimo è il limite alto della forbice, e tutta la stima è ridotta in proporzione (issue #197)
  const limit = stopped == null ? null
    : cb.range_scale != null && !old ? { mw: stopped, key: "calib.scaled" + kind }
    : { mw: stopped, key: old ? "calib.cappedOld" : (cb.capped_at_mw != null ? "calib.capped" : "calib.rangeLimited") + kind };
  if (!d) return { limit, title: null, notes: [], value: null, installedUnknown: false };
  const title = used ? "declared.used" : old ? "declared.oldCap"
    : documented ? (stopped != null ? "declared.cap" : "declared.capLoose") + kind
      : d.value_type === "obiettivo" ? "declared.target" : "declared.excluded";
  const notes = [];
  if (documented) notes.push("declared.capNote" + kind);
  else if (!used && !old) {
    notes.push("declaredReason." + d.reason);
    // il motivo per cui non limita si aggiunge solo quando dice qualcosa in più
    if (d.cap_reason && d.cap_reason !== d.reason) notes.push("declaredCap." + d.cap_reason);
  }
  const value = d.bound_kind === "inferiore" ? "declared.atLeast" : d.bound_kind === "superiore" ? "declared.upTo" : "declared.plain";
  return { limit, title, notes, value, installedUnknown: !used };
}
