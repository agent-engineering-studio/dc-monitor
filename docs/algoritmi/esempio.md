# Un sito, passo per passo

Rifacciamo il conto di un sito vero: il data center di **Noviglio**, vicino a Milano. È il più grande della mappa e uno dei più incerti, quindi mostra bene sia il metodo sia i suoi limiti. Serve solo una calcolatrice.

I numeri sono quelli del calcolo del {{es:generated_at|data}}, tenuti fermi perché i passaggi tornino sempre. La mappa può già mostrarne di più recenti.

## 1. Che cosa dice la mappa

OpenStreetMap ne disegna il terreno, non gli edifici: per il programma è un campus. L'area è di {{es:noviglio.footprint_m2|0}} m².

## 2. Dalla superficie alla potenza

Si suppone costruito il {{es:s.assumptions.campus_coverage|%}} del terreno, con {{es:s.assumptions.density_kw_m2.central}} kW di computer per m².

    {{es:noviglio.footprint_m2|0}} m² × {{es:s.assumptions.campus_coverage}} × {{es:s.assumptions.density_kw_m2.central}} kW/m² / 1000 = {{es:noviglio.calibration.geometry_mw|1}} MW

## 3. La calibrazione

La somma di tutti i siti va portata a {{es:s.national_it_mw_reference|0}} MW. Il fattore è uguale per tutti.

    {{es:noviglio.calibration.geometry_mw|1}} MW × {{es:noviglio.calibration.factor|3}} = {{es:noviglio.it_mw.central|1}} MW

L'operatore ha annunciato nel 2022 un obiettivo di «48MW+». È un minimo e riguarda il futuro, quindi non sostituisce la stima e non la limita. Le regole sono nella pagina sulla [calibrazione](calibrazione.md).

## 4. L'elettricità di un anno

    {{es:noviglio.it_mw.central|1}} MW × {{es:s.assumptions.load_factor.central}} (carico) × {{es:s.assumptions.pue.central}} (PUE) × 8760 ore = {{es:noviglio.mwh_y.central|0}} MWh

## 5. La CO₂

Il sito è in Lombardia. L'intensità è quella nazionale, corretta per la regione:

    {{es:s.carbon_intensity_g_kwh|2}} × {{es:s.ratio_lombardia|4}} = {{es:noviglio.ci_g_kwh|1}} g/kWh

    {{es:noviglio.mwh_y.central|0}} MWh × {{es:noviglio.ci_g_kwh|1}} g/kWh / 1000 = {{es:noviglio.tco2_y.central|0}} t di CO₂ all'anno

I prodotti possono differire di poco nelle ultime cifre, perché il programma arrotonda solo alla fine.

## 6. La forbice

Con densità, carico e PUE tutti bassi o tutti alti si ottiene:

- **Potenza:** da {{es:noviglio.it_mw.low|1}} a {{es:noviglio.it_mw.high|1}} MW.
- **Emissioni stimate:** da {{es:noviglio.tco2_y.low|0}} a {{es:noviglio.tco2_y.high|0}} tonnellate all'anno.

È una forbice enorme, e non comprende tutto: la quota di terreno costruita resta ferma al {{es:s.assumptions.campus_coverage|%}}. Per questo l'affidabilità è **bassa**. C'è anche uno sfasamento: il sito ha aperto nel 2026, mentre il totale nazionale da dividere è di fine 2025. È il caso previsto dalla regola sui [siti non ancora in funzione](calibrazione.md#i-siti-non-ancora-in-funzione), che toglie un sito dalla stima quando una persona approva la fonte. Il conto qui sopra mostra il metodo, senza quella regola. Il valore centrale non va letto come «Noviglio emette questa quantità»: è la quota che gli spetta con queste ipotesi.

## 7. Il satellite

- **Edificio.** L'indice di vegetazione recente è {{es:noviglio.verification.building.ndvi_recent|2}}, sotto la soglia di {{es:s.rules.ndvi_built|2}}. La vegetazione è sparita da {{es:noviglio.verification.building.built_since|mese}}: prima lì c'era un campo.
- **Aria.** Il data center ha aperto a settembre 2026. Per il confronto servono {{es:s.rules.no2_after_gap_months}} mesi di avviamento e almeno altri {{es:s.rules.min_months}} di osservazioni: fino ad allora questo controllo non si può fare.

Lo stato è **coerente**, «edificio visto» sulla mappa: il satellite non ha trovato contraddizioni. Non dice nulla sulle tonnellate.

## 8. E se valesse 48 MW?

È uno scenario, tenuto fuori dalla stima. Se il sito avesse {{es:noviglio.sensitivity.it_mw|0}} MW, con forbice da {{es:noviglio.sensitivity.scenario_it_mw.low|0}} a {{es:noviglio.sensitivity.scenario_it_mw.high|0}}, altri {{es:noviglio.sensitivity.moved_mw|1}} passerebbero alla potenza non attribuita e le sue emissioni stimate sarebbero {{es:noviglio.sensitivity.scenario_tco2_y.central|0}} tonnellate all'anno, da {{es:noviglio.sensitivity.scenario_tco2_y.low|0}} a {{es:noviglio.sensitivity.scenario_tco2_y.high|0}}. La potenza nazionale resterebbe uguale.

## Che cosa insegna

Il dato mancante è la potenza installata, con la sua data. Con quel numero, pubblicato dall'operatore, la forbice della potenza scenderebbe a ±{{c:DECLARED.range|%}}. Quella delle emissioni resterebbe larga finché non si conoscono anche il PUE e il carico, o direttamente l'energia consumata. La pagina [Cosa manca](https://agentengineering.it/dc-monitor/mappa/cosa-manca.html?lang=it) spiega che la legge ne prevede già la pubblicazione.

Puoi aprire [la scheda di Noviglio sulla mappa](https://agentengineering.it/dc-monitor/#paese=IT&sito=way/945724439) e leggere che cosa se ne sa oggi.
