/* Riempie la pagina di metodologia (italiana o inglese) con i valori del riepilogo. Tutto entra come testo.
   La lingua è quella della pagina (<html lang>); i testi vengono da i18n/it.json e i18n/en.json. */
import { locale, setLang, t } from "./i18n.js";
import { api } from "./api.js";

const $ = (id) => document.getElementById(id);
const lang = document.documentElement.lang === "en" ? "en" : "it";
const pick = (o, field) => (lang === "en" && o[field + "_en"]) || o[field];
function el(tag, text) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; return e; }
function link(url, text) {
  if (!/^https:\/\/[^\s"<>]+$/.test(url || "")) return el("span", text);
  const a = el("a", text); a.href = url; a.target = "_blank"; a.rel = "noopener"; return a;
}

(async function () {
  // La pagina è già nella sua lingua: si carica solo il dizionario, senza salvare una scelta.
  try { await setLang(lang, { remember: false }); } catch (e) { return; }
  const n = (x, d = 2) => new Intl.NumberFormat(locale(), { maximumFractionDigits: d }).format(x);
  const r = (o, unit) => n(o.low) + " / " + n(o.central) + " / " + n(o.high) + (unit ? " " + unit : "");
  const day = (d) => new Date(d).toLocaleDateString(locale());
  const params = new URLSearchParams(location.search);
  const country = (params.get("paese") || params.get("country") || "IT").toUpperCase().replace(/[^A-Z]/g, "").slice(0, 2);
  try {
    const res = await fetch(api("/api/countries/" + country + "/summary"));
    if (!res.ok) throw new Error("HTTP " + res.status);
    const s = await res.json();
    const a = s.assumptions;
    $("assumptions").replaceChildren(
      el("li", t("doc.density", { v: r(a.density_kw_m2, "kW") })),
      el("li", t("doc.load", { v: r(a.load_factor) })),
      el("li", t("doc.pue", { v: r(a.pue) })),
      el("li", t("doc.point", { v: r(a.point_mw, "MW") })),
      el("li", t("doc.coverage", { v: n(a.campus_coverage * 100, 0) })),
      el("li", t("doc.ci", { v: n(s.carbon_intensity_g_kwh, 0), year: s.carbon_intensity_year })),
    );
    const rc = s.carbon_intensity_regional;
    if (rc && rc.performed) $("assumptions").append(el("li", t("doc.ciRegional", { year: rc.reference_year })));
    $("calibration").textContent = s.national_it_mw_reference
      ? t("doc.calibration", { ref: n(s.national_it_mw_reference, 0), raw: n(s.raw_it_mw_from_geometry, 0) })
      : t("doc.calibrationNone");
    $("verification").textContent = s.verification && s.verification.performed
      ? t("doc.verificationDone", { from: day(s.verification.from), to: day(s.verification.to) })
      : t("doc.verificationNone");
    const ul = $("sources");
    ul.replaceChildren();
    (s.sources || []).forEach((src) => {
      const li = el("li", pick(src, "attribution") + ". " + pick(src, "name") + ". " + t("sources.license") + " ");
      li.append(link(src.license_url, pick(src, "license")));
      if (src.read_at) li.append(el("span", ". " + t("doc.readAt", { date: day(src.read_at) })));
      li.append(el("span", "."));
      ul.append(li);
    });
    $("download").href = api("/api/countries/" + country + "/download", ".zip");
    $("updated").textContent = t("doc.updated", { date: day(s.generated_at), country });
  } catch (e) {
    $("assumptions").replaceChildren(el("li", t("doc.noValues")));
    $("sources").replaceChildren(el("li", t("doc.noSources")));
  }
})();
