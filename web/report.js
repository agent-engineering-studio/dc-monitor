/* Pagina stampabile del report per paese (issue #23). Tutto il testo arriva dall'API ed entra solo
   con textContent: nessun HTML interpretato, nessuna risorsa da domini esterni. Il PDF si ottiene con
   la stampa del browser. */
import { currentLang, pickLang, setLang, t } from "./i18n.js";
import { api } from "./api.js";

const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
const country = (new URLSearchParams(window.location.search).get("paese") || "IT").toUpperCase();

// Una riga che inizia con "- " è una voce di elenco: le voci consecutive formano un elenco.
function block(lines) {
  const out = [];
  let ul = null;
  for (const line of lines) {
    if (line.startsWith("- ")) { ul = ul || el("ul"); ul.append(el("li", line.slice(2))); continue; }
    if (ul) { out.push(ul); ul = null; }
    if (line) out.push(el("p", line));       // la riga vuota serve solo al file .md
  }
  if (ul) out.push(ul);
  return out;
}

async function load() {
  const body = $("report-body");
  body.replaceChildren();
  if (!/^[A-Z]{2}$/.test(country)) { $("report-title").textContent = t("report.missing"); return; }
  let rep;
  try {
    const r = await fetch(api("/api/countries/" + encodeURIComponent(country) + "/report?lang=" + currentLang()));
    if (!r.ok) throw new Error("HTTP " + r.status);
    rep = await r.json();
  } catch (e) {
    $("report-title").textContent = t("report.missing");
    $("report-status").textContent = "";
    $("report-code").hidden = true;
    return;
  }
  document.title = rep.title;
  $("report-title").textContent = rep.title;
  const status = $("report-status");
  status.textContent = rep.public ? t("report.approved", { who: rep.approval.who, date: rep.approval.date }) : t("report.draft");
  status.dataset.public = String(rep.public);
  // il codice del testo caricato: chi approva la bozza lo indica con --read
  const code = $("report-code");
  code.hidden = rep.public;
  code.textContent = rep.public ? "" : t("report.code", { code: rep.content_hash.slice(0, 12) });
  $("report-meta").textContent = t("report.meta", { date: rep.data_generated_at.slice(0, 10) });
  for (const s of rep.sections) {
    const sec = el("section", undefined, "report-section");
    sec.append(el("h2", s.title), ...block(s.fixed));
    if (s.comment) {
      sec.append(el("p", s.comment.text, s.comment.by ? "report-comment ai" : "report-comment"));
      if (s.comment.by) sec.append(el("p", t("report.aiNote", s.comment.by), "report-note"));
    }
    body.append(sec);
  }
}

(async function init() {
  try { await setLang(pickLang(), { remember: false }); } catch (e) { /* testi italiani dell'HTML */ }
  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", async () => {
    try { await setLang(b.dataset.lang); } catch (e) { return; }
    load();
  }));
  $("report-print").addEventListener("click", () => window.print());
  load();
})();
