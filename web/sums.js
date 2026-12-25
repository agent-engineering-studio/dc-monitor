// Somma delle emissioni di un gruppo di siti (issue #115): la stessa regola di pipeline/analysis.py, subtotal e
// subset_powers. Funzione pura, provata con Node contro il calcolo in Python.
//
// Con il totale nazionale noto, un gruppo può valere di più solo se gli altri siti valgono di meno, e viceversa: la
// forbice della potenza si ferma lì. Senza altri siti contano solo carico e PUE; con un sito solo vale la sua forbice.

const power = (feats, k) => feats.reduce((acc, f) => acc + f.properties.it_mw[k], 0);

// `outside`: somma delle potenze {low, central, high} dei siti del paese che non sono nel gruppo.
export function subtotal(feats, s, outside = { low: 0, central: 0, high: 0 }) {
  const a = s.assumptions;
  if (!a || !a.load_factor || !a.pue) {   // dati senza ipotesi: somma semplice delle emissioni dei siti
    const tsum = (k) => feats.reduce((acc, f) => acc + f.properties.tco2_y[k], 0);
    return { low: tsum("low"), central: tsum("central"), high: tsum("high") };
  }
  const room = { low: outside.high - outside.central, central: 0, high: outside.central - outside.low };
  const share = (k) => {
    if (!s.national_it_mw_reference) return 1;
    const gap = Math.abs(power(feats, k) - power(feats, "central"));
    return gap > 0 ? Math.min(1, room[k] / gap) : 0;
  };
  // Sito per sito, perché un sito con PUE dichiarato (issue #5) usa il suo al posto della forbice ipotizzata.
  const tco2 = (k) => {
    const w = share(k);
    return feats.reduce((acc, f) => {
      const q = f.properties, d = q.declared;
      const pue = d && d.status === "used" && d.pue ? d.pue : a.pue[k];
      const ci = q.ci_g_kwh || s.carbon_intensity_g_kwh;   // intensità del sito: regionale dove c'è (issue #14)
      const mw = q.it_mw.central + w * (q.it_mw[k] - q.it_mw.central);
      return acc + mw * a.load_factor[k] * pue * 8760 * ci / 1000;
    }, 0);
  };
  return { low: tco2("low"), central: tco2("central"), high: tco2("high") };
}

// Potenze dei siti del paese fuori dal gruppo mostrato: quelli filtrati, più quelli fuori dalla zona se ce n'è una.
export function outsideOf(shown, all, s) {
  const base = (s.zone && s.zone.outside_it_mw) || { low: 0, central: 0, high: 0 };
  const sum = (k) => Math.max(0, base[k] + power(all, k) - power(shown, k));
  return shown.length === all.length ? base : { low: sum("low"), central: sum("central"), high: sum("high") };
}
