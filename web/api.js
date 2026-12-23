/* Indirizzi dei dati e dei file della pagina (issue #69).
   Servita dall'API, la pagina chiede /api/...; pubblicata come sito statico su GitHub Pages legge le risposte
   salvate da scripts/build_pages.py accanto alla pagina. La pagina statica lo dichiara con
   <meta name="dc-monitor-static">, che solo lo script aggiunge. */

export const isStatic = document.querySelector('meta[name="dc-monitor-static"]') !== null;

// Risposta dell'API: "/api/countries/IT/summary" resta tale, oppure diventa "api/countries/IT/summary.json".
// Il parametro lang entra nel nome del file ("report.en.json"); un indirizzo che ha già un'estensione la tiene.
export function api(path, ext) {
  if (!isStatic) return path;
  const [p, q] = path.split("?");
  const lang = q ? new URLSearchParams(q).get("lang") : null;
  const last = p.slice(p.lastIndexOf("/") + 1);
  const suffix = ext !== undefined ? ext : (last.includes(".") ? "" : ".json");
  return p.replace(/^\//, "") + (lang ? "." + lang : "") + suffix;
}

// File della pagina (font, simboli, tile) come indirizzo assoluto, relativo alla cartella della pagina:
// dall'API è la radice del sito, da GitHub Pages è /dc-monitor/mappa/.
export function asset(path) {
  return new URL(path.replace(/^\//, ""), document.baseURI).href;
}
