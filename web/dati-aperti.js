/* Pagina «Dati aperti» (issue #66): una riga sullo stato attuale della mappa, letta dal riepilogo dell'API.
   Tutto entra come testo; se l'API non risponde la riga resta vuota e la pagina resta leggibile. */
import { locale, setLang, t } from "./i18n.js";
import { api } from "./api.js";

const lang = document.documentElement.lang === "en" ? "en" : "it";

(async function () {
  try { await setLang(lang, { remember: false }); } catch (e) { return; }
  const box = document.getElementById("live-status");
  try {
    // il paese dell'installazione: l'Italia se c'è, altrimenti il primo
    const list = await (await fetch(api("/api/countries"))).json();
    const country = list.includes("IT") ? "IT" : list[0];
    if (!country) return;
    const r = await fetch(api("/api/countries/" + country + "/summary"));
    if (!r.ok) return;
    const s = await r.json();
    const day = (d) => new Date(d).toLocaleDateString(locale());
    const parts = [t(s.zone ? "open.liveSitesZone" : country === "IT" ? "open.liveSites" : "open.liveSitesOther", { n: s.sites, date: s.osm_timestamp ? day(s.osm_timestamp) : "–" })];
    if (s.coverage && s.coverage.known) {
      parts.push(t("open.liveCoverage", { mapped: s.coverage.presente, known: s.coverage.known }));
    }
    box.textContent = parts.join(" ");
  } catch (e) { /* riga facoltativa */ }
})();
