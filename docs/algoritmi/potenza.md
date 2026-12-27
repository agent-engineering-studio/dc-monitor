# Dalla mappa alla potenza

Quanta potenza hanno i computer di un data center? Quasi nessuno lo pubblica. La mappa però dice quanto è grande l'edificio, e da lì si parte.

## L'idea

Più superficie, più computer, più potenza. Il conto usa una **densità**: quanti kilowatt di computer stanno in un metro quadrato. È un'ipotesi con tre valori, basso, centrale e alto, perché da un data center all'altro la densità cambia molto.

La potenza trovata qui è solo un punto di partenza: serve a dire quanto pesa un sito rispetto agli altri. Il livello giusto arriva con la [calibrazione](calibrazione.md).

## I tre casi

**Edificio.** Si conosce il contorno, e a volte il numero di piani.

    superficie = impronta × piani
    potenza    = superficie × densità

Se OpenStreetMap non dice quanti piani ci sono, se ne conta {{s:assumptions.default_levels|0}}.

**Contorno più grande del data center.** A volte sulla mappa c'è un intero complesso, e il data center ne è solo una parte. Se una fonte ne dice la superficie e una persona l'ha approvata, il conto usa quella. La scheda del sito mostra tutte e due le misure.

**Campus.** È mappato solo il terreno, non gli edifici. Si suppone che ne sia costruito il {{s:assumptions.campus_coverage|%}}.

    superficie = terreno × {{s:assumptions.campus_coverage}}
    potenza    = superficie × densità

**Punto.** Il sito è un segno sulla mappa, senza dimensioni. Se una fonte non dichiara la potenza installata, riceve un valore uguale per tutti: {{s:assumptions.point_mw.low}}, {{s:assumptions.point_mw.central}} o {{s:assumptions.point_mw.high}} MW.

La densità ipotizzata è {{s:assumptions.density_kw_m2.low}}, {{s:assumptions.density_kw_m2.central}} o {{s:assumptions.density_kw_m2.high}} kW per m².

## Prima si tolgono i doppioni

Lo stesso data center può comparire più volte nella mappa. Prima del conto:

1. un punto dentro un poligono si toglie: è lo stesso sito;
2. un campus che contiene edifici di data center lascia il posto agli edifici;
3. un edificio dentro un altro edificio si toglie.

## Come si misura l'area

Le coordinate sono gradi, non metri. Si proiettano su un piano locale, attorno al centro del sito, e l'area si calcola dal contorno con la formula di Gauss. I cortili interni si sottraggono. Alla scala di un edificio l'errore della proiezione è trascurabile.

## Che cosa danno i dati di oggi

La sola geometria dà {{s:raw_it_mw_from_geometry|1}} MW per {{s:sites}} siti. Il totale nazionale noto è {{s:national_it_mw_reference|0}} MW. Il divario può avere almeno due cause, che i dati non permettono di separare: data center che mancano dalla mappa, e densità ipotizzate troppo basse.

## Nel codice

Funzione `raw_power_mw` in [estimate.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/estimate.py); lettura, aree e doppioni in [osm.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/osm.py); ipotesi in [config.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/config.py), classe `Assumptions`.

## Limiti

- Una sala con vecchi server e una per l'intelligenza artificiale possono avere densità molto diverse.
- Il numero di piani conta quanto l'impronta, e spesso manca.
- Un edificio può contenere anche uffici o magazzini: il conto non lo sa.
