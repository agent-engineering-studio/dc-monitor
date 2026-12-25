// Somma delle emissioni di un gruppo di siti (issue #115): la stessa regola di pipeline/analysis.py, subtotal e
// subset_powers. Funzione pura, provata con Node contro il calcolo in Python.
//
// Con il totale nazionale noto, un gruppo può valere di più solo se gli altri siti valgono di meno, e viceversa: la
// forbice della potenza si ferma lì. Senza altri siti contano solo carico e PUE; con un sito solo vale la sua forbice.

const power = (feats, k) => feats.reduce((acc, f) => acc + f.properties.it_mw[k], 0);

// Potenza IT (MW), energia (MWh/anno) ed emissioni (t/anno) del gruppo, ognuna con la sua forbice.
// `outside`: somma delle potenze {low, central, high} dei siti del paese che non sono nel gruppo.
export function totals(feats, s, outside = { low: 0, central: 0, high: 0 }) {
  const a = s.assumptions, each = (f) => ({ low: f("low"), central: f("central"), high: f("high") });
  if (!a || !a.load_factor || !a.pue) {   // dati senza ipotesi: somma semplice dei valori dei siti
    const plain = (field) => each((k) => feats.reduce((acc, f) => acc + ((f.properties[field] || {})[k] || 0), 0));
    return { mw: plain("it_mw"), mwh: plain("mwh_y"), tco2: plain("tco2_y") };
  }
  const room = { low: outside.high - outside.central, central: 0, high: outside.central - outside.low };
  const share = (k) => {
    if (!s.national_it_mw_reference) return 1;
    const gap = Math.abs(power(feats, k) - power(feats, "central"));
    return gap > 0 ? Math.min(1, room[k] / gap) : 0;
  };
  const w = each(share);
  const mw = (q, k) => q.it_mw.central + w[k] * (q.it_mw[k] - q.it_mw.central);
  // Sito per sito, perché un sito con PUE dichiarato (issue #5) usa il suo al posto della forbice ipotizzata.
  // Un consumo dichiarato e usato (issue #126) è già nel sito, con la sua forbice.
  const mwh = (q, k) => q.declared_energy && q.declared_energy.status === "used" ? q.mwh_y[k] : mw(q, k) * a.load_factor[k] * (q.declared && q.declared.status === "used" && q.declared.pue ? q.declared.pue : a.pue[k]) * 8760;
  const sum = (value) => each((k) => feats.reduce((acc, f) => acc + value(f.properties, k), 0));
  return {
    mw: sum(mw), mwh: sum(mwh),
    tco2: sum((q, k) => mwh(q, k) * (q.ci_g_kwh || s.carbon_intensity_g_kwh) / 1000),   // intensità regionale dove c'è (issue #14)
  };
}
export const subtotal = (feats, s, outside) => totals(feats, s, outside).tco2;

// Potenze dei siti del paese fuori dal gruppo mostrato: quelli filtrati, più quelli fuori dalla zona se ce n'è una.
export function outsideOf(shown, all, s) {
  const base = (s.zone && s.zone.outside_it_mw) || { low: 0, central: 0, high: 0 };
  const sum = (k) => Math.max(0, base[k] + power(all, k) - power(shown, k));
  return shown.length === all.length ? base : { low: sum("low"), central: sum("central"), high: sum("high") };
}
