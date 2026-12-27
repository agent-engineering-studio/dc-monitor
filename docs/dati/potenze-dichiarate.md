# Potenze dichiarate dagli operatori

A volte chi gestisce un data center dice in un comunicato quanta potenza ha, o quanta ne avrà. Sono frasi preziose, ma non dicono tutte la stessa cosa. Il progetto le raccoglie a mano, con la citazione, e decide con regole scritte che uso farne.

## In breve

- **Chi lo pubblica**: i singoli operatori. Il progetto li raccoglie in un file.
- **Indirizzo**: https://github.com/agent-engineering-studio/dc-monitor/blob/main/data_reference/declared_power.csv
- **Registrazione**: non serve.
- **Chiave**: nessuna.
- **Costo**: nessun pagamento.
- **Licenza**: dati citati, ciascuno con la sua fonte.
- **Quanto spesso cambia**: quando una persona aggiunge o corregge una riga. Oggi le righe sono quattordici.
- **Letto il**: dal 24 al 27 dicembre 2026.

## A che cosa serve qui

Un dato **idoneo** sostituisce la stima ricavata da [OpenStreetMap](openstreetmap.md): il sito ha affidabilità alta, con forbice di ±{{c:DECLARED.range|%}}, e il resto del [totale nazionale](potenza-nazionale.md) si ripartisce fra gli altri.

Un dato che è un **massimo** documentato non sostituisce la stima, ma la limita dall'alto. Vedi [come funziona](../come-funziona.md).

Quattordici righe: quattro, quella del CINECA e tre di Aruba, sono potenze installate e sostituiscono la stima; quella di Eni la limita. Le altre nove si mostrano e basta: la fonte parla di un obiettivo o di un campus intero, o non dice che potenza sia. Due esempi, con le stime calcolate il {{es:generated_at|data}}:

- **Noviglio**: {{es:noviglio.declared_it_mw|0}} MW annunciati da Compass. La frase è «The 2.3 million square foot Noviglio-located site aims to support 48MW+ of IT load with construction to begin in 2023.» È un obiettivo, e il «+» ne fa un minimo: non sostituisce e non limita. La stima resta di {{es:noviglio.it_mw.central|0}} MW, con forbice da {{es:noviglio.it_mw.low|0}} a {{es:noviglio.it_mw.high|0}} e affidabilità bassa.
- **Eni Ferrera Erbognone**: «5.200 mq utili, fino a 30MW di potenza IT, concentrazione di potenza elettrica fino a 50kW/mq». È un massimo di progetto: senza, il valore centrale della stima sarebbe {{es:eni.calibration.calibrated_mw|0}} MW; con il limite è {{es:eni.it_mw.central|0}}, con forbice da {{es:eni.it_mw.low|0}} a {{es:eni.it_mw.high|0}} e affidabilità media.

## Come si ottiene

1. Trova una fonte pubblica, con indirizzo https: comunicato, documento autorizzativo, bilancio di sostenibilità.
2. Copia la frase alla lettera e annota perimetro, tipo di valore e date.
3. Aggiungi la riga a `data_reference/declared_power.csv` con una pull request.
4. Esegui la pipeline, che legge il file da sola:

        python -m pipeline.run --country IT --national-mw {{s:national_it_mw_reference|cmd}}

5. In `sites_IT.geojson` ogni sito abbinato ha il blocco `declared`, con esito e motivo.

Un assistente collegato al server MCP (un canale fra il progetto e un modello linguistico) può leggere una fonte e proporre la riga. La proposta va in `proposals/proposed_power.csv`: la stima non la legge, e solo una persona la copia nel file.

## Come lo usa il progetto

Il modulo è [pipeline/declared.py](https://github.com/agent-engineering-studio/dc-monitor/blob/main/pipeline/declared.py).

Campi principali: `osm_id`, `it_mw`, `power_kind`, `value_type`, `perimeter`, `pue`, `reference_date`, `published_date`, `source_url`, `quote`, `read_at`, `note`, `bound_kind`, `scope_check`, `scope_note` e `scope_source_url`.

Un dato è **idoneo** solo se:

- è potenza IT, cioè dei computer;
- è potenza installata, non un obiettivo, autorizzata o a regime;
- riguarda lo stesso perimetro del sito;
- ha una data non successiva al {{s:declared_power.reference_date|data}} e non più vecchia di {{c:DECLARED.max_age_days|0}} giorni;
- ha una fonte https.

Un dato **limita** la stima solo se:

- è potenza IT, con una fonte https;
- la fonte lo dà come massimo («fino a»);
- è una potenza a regime o autorizzata;
- vale per il sito o per un perimetro che lo contiene;
- una persona lo ha verificato (`scope_check`), con una nota in due lingue e una fonte.

Anche una **potenza elettrica totale** può limitare la stima, perché quella dei computer ne è una parte. Basta un valore puntuale, e può essere anche quella installata; il resto delle condizioni non cambia.

Due massimi diversi per lo stesso sito non limitano nulla. Ciò che il limite toglie non va agli altri siti: resta «non attribuito». Un sito smentito dal satellite, o [non ancora in funzione](../algoritmi/calibrazione.md#i-siti-non-ancora-in-funzione) alla data della stima, resta a zero, qualunque dato abbia.

## Se manca

Senza il file, o senza una riga per un sito, vale la stima dalla geometria calibrata. Un dato escluso resta visibile nella scheda con il motivo. Una riga che non trova il suo sito finisce fra quelle non abbinate nel riepilogo.

## Limiti

- Oggi quattro dati sono potenze IT installate con perimetro e data, tutti del 2025: CINECA a Casalecchio di Reno (1,85 MW), Aruba IT1 e IT2 ad Arezzo (2 e 1,2 MW) e Aruba Data Center A a Roma (3 MW). Aruba calcola il suo dato come la massima potenza IT erogabile: quella usata può essere più bassa.
- Per il CINECA, nel 2024 la fonte escludeva una sala; per il 2025 non dice se è compresa.
- Per Eni la configurazione è cambiata nel 2024, con l'annuncio di un potenziamento. Il comunicato non dà un nuovo massimo: l'assenza di prove contrarie non è un consenso dell'operatore. Chi non la ritiene sufficiente toglie `verificato` dalla riga.
- Uno scenario a parte chiede che cosa cambierebbe se Noviglio valesse proprio {{es:noviglio.declared_it_mw|0}} MW. È un'ipotesi del progetto, fuori dalla stima principale, e non si calcola quando il sito stesso è fuori dalla stima.
