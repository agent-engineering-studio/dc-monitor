/* Lingua della pagina (issue #38). I testi stanno in i18n/it.json e i18n/en.json, con le stesse chiavi.
   Entrano nella pagina solo come testo: nessun valore dei dizionari viene interpretato come HTML.

   Scelta della lingua, in quest'ordine: parametro ?lang= dell'indirizzo, scelta salvata nel browser,
   lingua del browser (italiano se la preferisce, altrimenti inglese). */
export const LANGS = ["it", "en"];
const LOCALE = { it: "it-IT", en: "en-GB" };
const KEY = "dc-monitor-lang";
const cache = {};
let lang = "it";
let dict = {};

function stored() {
  try { return window.localStorage.getItem(KEY); } catch (e) { return null; }
}

export function pickLang() {
  const fromUrl = new URLSearchParams(window.location.search).get("lang");
  if (LANGS.includes(fromUrl)) return fromUrl;
  const saved = stored();
  if (LANGS.includes(saved)) return saved;
  const prefs = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || ""];
  return prefs.some((l) => /^it\b/i.test(l)) ? "it" : "en";
}

export const currentLang = () => lang;
export const locale = () => LOCALE[lang];

/* Testo per una chiave, con i segnaposto {nome} sostituiti. Una chiave mancante si mostra com'è. */
export function t(key, params) {
  const s = Object.prototype.hasOwnProperty.call(dict, key) ? dict[key] : key;
  return params ? s.replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m)) : s;
}

/* Applica i testi agli elementi marcati: data-i18n (testo), data-i18n-aria (aria-label), data-i18n-href (href). */
export function apply(root) {
  const scope = root || document;
  scope.querySelectorAll("[data-i18n]").forEach((e) => { e.textContent = t(e.dataset.i18n); });
  scope.querySelectorAll("[data-i18n-aria]").forEach((e) => { e.setAttribute("aria-label", t(e.dataset.i18nAria)); });
  scope.querySelectorAll("[data-i18n-href]").forEach((e) => { e.setAttribute("href", t(e.dataset.i18nHref)); });
  scope.querySelectorAll("[data-lang]").forEach((b) => { b.setAttribute("aria-pressed", String(b.dataset.lang === lang)); });
}

/* Carica il dizionario e lo applica. Salva la scelta e la scrive nell'indirizzo, senza ricaricare. */
export async function setLang(next, { remember = true } = {}) {
  const l = LANGS.includes(next) ? next : "it";
  if (!cache[l]) {
    const r = await fetch("i18n/" + l + ".json");
    if (!r.ok) throw new Error("HTTP " + r.status);
    cache[l] = await r.json();
  }
  lang = l;
  dict = cache[l];
  document.documentElement.lang = l;
  apply(document);
  if (remember) {
    try { window.localStorage.setItem(KEY, l); } catch (e) { /* archivio non disponibile: si ricorda solo nell'indirizzo */ }
    const url = new URL(window.location.href);
    url.searchParams.set("lang", l);
    window.history.replaceState(null, "", url);
  }
  return l;
}
