/* Riempie la pagina di metodologia con i valori del riepilogo. Tutto entra come testo. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const n = (x, d = 2) => new Intl.NumberFormat("it-IT", { maximumFractionDigits: d }).format(x);
  const r = (o, unit) => n(o.low) + " / " + n(o.central) + " / " + n(o.high) + (unit ? " " + unit : "");
  function el(tag, text) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; return e; }
  function link(url, text) {
    if (!/^https:\/\/[^\s"<>]+$/.test(url || "")) return el("span", text);
    const a = el("a", text); a.href = url; a.target = "_blank"; a.rel = "noopener"; return a;
  }

  const country = (new URLSearchParams(location.search).get("paese") || "IT").toUpperCase().replace(/[^A-Z]/g, "").slice(0, 2);
  fetch("/api/countries/" + country + "/summary").then((res) => {
    if (!res.ok) throw new Error("HTTP " + res.status);
    return res.json();
  }).then((s) => {
    const a = s.assumptions;
    $("assumptions").replaceChildren(
      el("li", "Potenza dei server per metro quadro di pavimento: " + r(a.density_kw_m2, "kW") + " (basso / centrale / alto)."),
      el("li", "Quota di utilizzo media dei server: " + r(a.load_factor) + "."),
      el("li", "Consumo totale dell'edificio rispetto ai soli server (PUE): " + r(a.pue) + "."),
      el("li", "Potenza di un sito disegnato solo come punto: " + r(a.point_mw, "MW") + "."),
      el("li", "Quota costruita di un campus di cui è disegnato solo il terreno: " + n(a.campus_coverage * 100, 0) + "%."),
      el("li", "CO₂ per kWh della rete elettrica: " + n(s.carbon_intensity_g_kwh, 0) + " g (" + s.carbon_intensity_year + ")."),
    );
    $("calibration").textContent = s.national_it_mw_reference
      ? "La somma dei siti viene poi riportata al totale nazionale noto di " + n(s.national_it_mw_reference, 0) +
        " MW. La sola mappa ne darebbe " + n(s.raw_it_mw_from_geometry, 0) + ": i valori dei singoli siti sono quindi una ripartizione di quel totale, non misure."
      : "Per questo paese non c'è un totale nazionale noto: i valori derivano solo dalla superficie mappata e dalle ipotesi.";
    $("verification").textContent = s.verification && s.verification.performed
      ? "Per questo paese la verifica è stata eseguita su osservazioni dal " + s.verification.from + " al " + s.verification.to + "."
      : "Per questo paese la verifica satellitare non è ancora stata eseguita.";
    const ul = $("sources");
    ul.replaceChildren();
    (s.sources || []).forEach((src) => {
      const li = el("li", src.attribution + ". " + src.name + ". Licenza: ");
      li.append(link(src.license_url, src.license));
      if (src.read_at) li.append(el("span", ". Letta il " + new Date(src.read_at).toLocaleDateString("it-IT")));
      li.append(el("span", "."));
      ul.append(li);
    });
    $("download").href = "/api/countries/" + country + "/download";
    $("updated").textContent = "Valori dell'elaborazione del " + new Date(s.generated_at).toLocaleDateString("it-IT") + " per il paese " + country + ".";
  }).catch(() => {
    $("assumptions").replaceChildren(el("li", "Valori non disponibili: i dati di questo paese non sono ancora stati elaborati."));
    $("sources").replaceChildren(el("li", "Fonti non disponibili finché i dati non sono elaborati."));
  });
})();
