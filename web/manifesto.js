/* Pagina Manifesto (issue #128): a che punto siamo, contato dai dati pubblicati con le stesse regole della pagina «Cosa manca».
   Il resto della pagina è testo fisso. Tutto entra come testo. */
import { locale, setLang, t } from "./i18n.js";
import { api } from "./api.js";
import { declaredCounts } from "./gaps.js";

const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
async function getJson(url) {
  const r = await fetch(api(url));
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

(async function () {
  // La pagina è già nella sua lingua: si carica solo il dizionario, senza salvare una scelta.
  try { await setLang(document.documentElement.lang, { remember: false }); } catch (e) { return; }
  try {
    const list = await getJson("/api/countries"), country = list.includes("IT") ? "IT" : list[0];
    if (!country) throw new Error("nessun paese");
    const base = "/api/countries/" + encodeURIComponent(country);
    const [s, sites] = await Promise.all([getJson(base + "/summary"), getJson(base + "/sites")]);
    const n = declaredCounts(sites.features, s), f = new Intl.NumberFormat(locale());
    $("now").replaceChildren(...["power", "energy"].map((k) => {
      const box = el("div", undefined, "gaps-box"), big = el("p", f.format(n[k]) + " ", "gaps-n");
      big.append(el("span", t("manifesto.of", { total: f.format(n.total) })));
      box.append(big, el("p", t("manifesto." + k)));
      return box;
    }));
    $("now").hidden = false;
    $("now-note").textContent = t("manifesto.date", { country: s.zone && s.zone.name ? s.zone.name : new Intl.DisplayNames([locale()], { type: "region" }).of(country),
      date: new Date(s.generated_at).toLocaleDateString(locale()) });
  } catch (e) { $("now-note").textContent = t("manifesto.noData"); }
})();
