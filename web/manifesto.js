/* Pagina Manifesto (issue #128): a che punto siamo, contato dai dati pubblicati con le stesse regole della pagina Lacune.
   Il resto della pagina è testo fisso. Tutto entra come testo. */
import { locale, setLang, t } from "./i18n.js";
import { api } from "./api.js";
import { available } from "./gaps.js";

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
  try { await setLang(document.documentElement.lang, { remember: false }); } catch (e) { $("now-note").textContent = ""; return; }
  try {
    const list = await getJson("/api/countries"), country = list.includes("IT") ? "IT" : list[0];
    if (!country) throw new Error("nessun paese");
    const base = "/api/countries/" + encodeURIComponent(country);
    const [s, sites] = await Promise.all([getJson(base + "/summary"), getJson(base + "/sites")]);
    const have = available(sites.features, s), f = new Intl.NumberFormat(locale());
    $("now").replaceChildren(...["power", "energy"].map((k) => {
      const box = el("div", undefined, "gaps-box"), n = el("p", f.format((have.find((x) => x.datum === k) || { n: 0 }).n) + " ", "gaps-n");
      n.append(el("span", t("manifesto.of", { total: f.format(sites.features.length) })));
      box.append(n, el("p", t("manifesto." + k)));
      return box;
    }));
    $("now").hidden = false;
    $("now-note").textContent = t("manifesto.date", { country: s.zone && s.zone.name ? s.zone.name : new Intl.DisplayNames([locale()], { type: "region" }).of(country),
      date: new Date(s.generated_at).toLocaleDateString(locale()) });
  } catch (e) { $("now-note").textContent = t("manifesto.noData"); }
})();
