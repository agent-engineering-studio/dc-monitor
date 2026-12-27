/* Che cosa si sa davvero di un sito, a parole (issue #113). Funzione pura, senza pagina: la prova tests/test_site_facts.py.
   Restituisce chiavi dei testi. Il satellite racconta fatti (edificio visto, aria confrontata), mai una conferma
   della stima: la scheda lo dice sempre, con `say.notProof`. */
import { declaredView } from "./declared.js";

// Stati dove vale l'obbligo di pubblicazione della direttiva (UE) 2023/1791.
export const EU = new Set("AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK".split(" "));

/* Un sito fuori dal calcolo vale zero, e zero non è la sua stima: «refuted», il satellite vede ancora vegetazione;
   «idle», alla data della stima non era ancora in funzione (issue #140). */
export const outOfEstimate = (p) => ((p.verification || {}).status === "smentito" ? "refuted" : p.service ? "idle" : null);

// Superficie del data center secondo una fonte, se la stima la usa al posto del contorno (issue #199).
export const documentedArea = (p) => (p.documented_area && p.documented_area.status === "used" ? p.documented_area : null);

/* Che cosa fa la stima di quella superficie, come chiave del testo. Un sito a zero o con una potenza dichiarata non la usa. */
export function areaRole(p) {
  const d = p.documented_area;
  if (outOfEstimate(p)) return "area.out";
  if (p.declared && p.declared.status === "used") return "area.declared";
  return d.status === "used" ? "area.used" : "area.reason." + d.reason;
}
// Perché l'affidabilità è quella: «la superficie è nota» non vale dove il contorno è più grande del data center.
export const confidenceHelp = (p) => "confidenceHelp." + (p.confidence === "media" && documentedArea(p) ? "mediaArea" : p.confidence);

// Da che cosa viene la potenza usata nella stima: la frase cambia, il fatto che sia un calcolo no.
// `scaled`: la potenza è stata riportata al totale nazionale noto, e la scheda lo dice.
export function basis(p) {
  const d = p.declared, cb = p.calibration, { limit } = declaredView(d, cb);
  if (d && d.status === "used") return { key: "say.how.declared", scaled: false };
  if (limit && !limit.key.startsWith("calib.rangeLimited")) {
    return { key: limit.key.replace("calib.", "say.how.").replace("how.scaled", "how.scaledCap"), mw: limit.mw, scaled: false };
  }
  return { key: "say.how." + (documentedArea(p) ? "areaDoc" : p.kind in { building: 1, campus: 1 } ? p.kind : "point"),
    scaled: !!cb && cb.factor != null && cb.factor !== 1 };
}
// Che cosa dice davvero la fonte di una potenza dichiarata, in una frase.
export function declaredRole(p) {
  const { title } = declaredView(p.declared, p.calibration);
  return { "declared.used": "say.declared.used", "declared.cap": "say.declared.max", "declared.capLoose": "say.declared.max",
    "declared.capElectric": "say.declared.maxElectric", "declared.capLooseElectric": "say.declared.maxElectric",
    "declared.target": "say.declared.target", "declared.oldCap": "say.declared.old" }[title] || "say.declared.other";
}
// Una fonte si cita solo se il collegamento si può mostrare: stesso controllo di safeLink in app.js.
export const cited = (d) => !!d && /^https:\/\/[^\s"<>]+$/.test(d.source_url || "");
// Chi gestisce il sito: prima OpenStreetMap, poi una fonte citata (issue #126). `from` dice da dove viene il nome;
// «probable» è un legame dedotto da noi fra fonte e sito, e non basta a dire che il gestore è noto.
export function operatorOf(p) {
  if (p.operator) return { name: p.operator, from: "osm" };
  const c = (p.cited || {}).operator, all = c ? [c, ...(c.others || [])] : [];
  const sure = all.filter((x) => x.site_link === "certo"), names = (sure.length ? sure : all).map((x) => x.value).join(", ");
  return { name: names, from: sure.length ? "cited" : all.length ? "probable" : null };
}
// NO2 misurato da Sentinel-5P nella zona del sito, media degli ultimi mesi: è l'aria di tutti, non l'emissione del sito.
// `high` è il segnale «aria» della pipeline, così la soglia sta in un posto solo (CRITICALITY in config.py).
export function airZone(p) {
  const c = p.criticality;
  return c && c.air_umol_m2 != null ? { umol: c.air_umol_m2, high: c.signals.some((x) => x.code === "aria") } : null;
}
// Il valore più basso e il più alto fra i siti: danno un termine di paragone a quello di un sito.
export function airSpan(list) {
  const v = list.map(airZone).filter(Boolean).map((a) => a.umol);
  return v.length > 1 ? { low: Math.min(...v), high: Math.max(...v) } : null;
}
// Che cosa ha misurato il satellite su questo sito: tutti e due, solo il terreno, solo l'aria o nulla di utile.
export function satellite(p) {
  const v = p.verification, ok = (x) => !!v && v[x].result !== "non_verificabile";
  const air = ok("no2") || !!airZone(p);
  return ok("building") ? (air ? "meas" : "ground") : air ? "air" : "nomeas";
}
// Lo storico è «rimasto uguale» solo se in tutte le esecuzioni lo sono valore centrale e forbice.
export function historyKey(rows) {
  const same = (k) => rows.every((r) => r.tco2_y[k] === rows[0].tco2_y[k]);
  if (!same("central")) return "history.caption";
  return same("low") && same("high") ? "history.same" : "history.range";
}

/* Stato di un dato su un sito (issue #127), uguale nella scheda e nella pagina «Cosa manca»: `known`; `partial`, una fonte
   c'è ma non basta per la stima; `closed`, pubblico ma non riusabile; `notfound`; `unsearched`. Per gli ultimi tre serve
   il registro delle ricerche: un'istantanea che non lo ha dà `null`, mai «non ancora cercato». */
const openedAt = (p) => (p.cited || {}).in_service || {};
const HAVE = {
  power: (p) => !!p.declared && p.declared.status === "used",
  energy: (p) => !!p.declared_energy && p.declared_energy.status === "used",
  generators: () => false,                 // potenza termica, combustibile e ore: OpenStreetMap non le dà
  ground_air: (p) => !!p.air_station && p.air_station.no2_ug_m3 != null,
  size: (p) => p.kind !== "point",
  opening: (p) => openedAt(p).site_link === "certo" && openedAt(p).precision !== "prevista",
  operator: (p) => ["osm", "cited"].includes(operatorOf(p).from),
};
const combustion = (p) => !!((p.onsite_generation || {}).by_class || {}).combustione;
const PART = { power: (p) => cited(p.declared), energy: (p) => cited(p.declared_energy), generators: combustion, ground_air: (p) => !!p.air_station,
  opening: (p) => !!openedAt(p).value, operator: (p) => operatorOf(p).from === "probable" };
export const STATES = ["partial", "closed", "notfound", "unsearched"];
export const SEARCHED = { pubblico_non_riusabile: "closed", non_trovato: "notfound" };
// Ricerca che vale per il sito: la riga più precisa fra sito, regione e paese.
const searchFor = (p, datum, rows) => [p.id, ((p.place || {}).region || {}).code, "*"]
  .map((k) => k && rows.find((r) => r.scope === k && r.datum === datum)).find(Boolean);
export function datumState(p, datum, summary) {
  if (HAVE[datum](p)) return "known";
  if (PART[datum] && PART[datum](p)) return "partial";
  const rows = (summary || {}).source_searches;
  if (!Array.isArray(rows)) return null;
  const hit = searchFor(p, datum, rows);
  return hit ? SEARCHED[hit.status] : "unsearched";
}
// La riga da cui viene lo stato del sito; `null` se lo stato non viene da una ricerca.
export const searchBehind = (p, datum, summary) =>
  (Object.values(SEARCHED).includes(datumState(p, datum, summary)) ? searchFor(p, datum, summary.source_searches) : null);

// Dati di ogni sito, dal più pesante per la stima. L'elenco ufficiale dei siti («list») riguarda invece tutto il paese.
export const DATA = ["power", "energy", "generators", "ground_air", "size", "opening", "operator"];
// Ciò che l'istantanea non ha mai letto non si chiama mancante: le pagine non ne parlano.
export const shown = (s) => DATA.filter((k) => (k !== "opening" || !!s.cited) && (k !== "ground_air" || !!(s.air_stations || {}).performed));
// I dati che mancano a un sito: la scheda ne dice il numero, la pagina «Cosa manca» aperta sul sito li elenca (issue #172).
export const missingOf = (p, s) => shown(s || {}).filter((k) => datumState(p, k, s) !== "known");

/* Che cosa ha visto il satellite: `building` sempre; `air`, il confronto prima e dopo l'apertura, solo dove è riuscito. Il
   motivo per cui altrove manca sta fra i dettagli mese per mese e nella pagina «Cosa manca». */
export function seenBy(p) {
  const v = p.verification;
  if (!v) return null;
  return { building: "seen.building." + v.building.result, air: v.no2.result === "non_verificabile" ? null : "seen.air." + v.no2.result };
}

/* Lato in gradi della cella di cui la pipeline legge l'NO2 (CRITICALITY["air_cell_deg"] in config.py, un test li confronta).
   Il sito sta dentro la cella, non per forza al centro. Restituisce [ovest, sud, est, nord]. */
export const AIR_CELL_DEG = 0.1;
// Lati in km della cella: in altezza circa 11, in larghezza sempre meno andando verso nord (8 a Milano).
export const airCellKm = (lat, step = AIR_CELL_DEG) => ({ h: Math.round(step * 111.32), w: Math.round(step * 111.32 * Math.cos((lat * Math.PI) / 180)) });
export function airCell([lon, lat], step = AIR_CELL_DEG) {
  // come round() di Python: a metà esatta vale il numero pari, altrimenti sul bordo si disegnerebbe la cella accanto
  const even = (x) => (Math.abs(x % 1) === 0.5 ? 2 * Math.round(x / 2) : Math.round(x));
  const mid = (x) => even(x / step) * step, cut = (x) => Math.round(x * 1e4) / 1e4;
  return [cut(mid(lon) - step / 2), cut(mid(lat) - step / 2), cut(mid(lon) + step / 2), cut(mid(lat) + step / 2)];
}
