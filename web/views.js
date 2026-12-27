/* Immagini Sentinel-2 prima e dopo i lavori (issue #185): che cosa mostra la scheda del sito, come funzione pura.
   null: il sito non ha un cambiamento rilevato, o i dati sono di prima della issue, e la scheda non ne parla.
   missing: il sito è adatto ma manca almeno un'immagine; non dice nulla sull'edificio. */

export function pair(p) {
  const v = p.views;
  if (!v) return null;
  if (!v.before || !v.after) return { missing: true };
  const years = [...new Set([v.before.day.slice(0, 4), v.after.day.slice(0, 4)])];
  return { before: v.before.day, after: v.after.day, outline: v.outline || [], years: years.join(", ") };
}
