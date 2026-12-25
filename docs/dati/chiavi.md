# Le chiavi: quali servono e come averle

Per guardare la mappa e leggere questa wiki non serve nessuna chiave. Servono solo a chi installa la versione completa, e solo per due fonti. Sono gratuite e personali.

- **Copernicus**, per la verifica dal satellite e le immagini dell'NO₂.
- **ENTSO-E**, per ricalcolare l'intensità della rete per zona. È facoltativa.

Tutte le altre fonti si leggono senza registrarsi. Il progetto non usa chiavi di modelli di intelligenza artificiale.

## Dove si mettono

Nel file `.env`, nella cartella del progetto. Si crea copiando l'esempio:

    cp .env.example .env

Quel file resta sul tuo computer: è escluso dal repository. Non mandarlo a nessuno e non copiarne il contenuto in una segnalazione. Dopo una modifica, `make run` riavvia il programma con i valori nuovi.

## Copernicus

Si ottengono due valori: un identificativo e un segreto.

1. Registrati su [dataspace.copernicus.eu](https://dataspace.copernicus.eu): pulsante «Login», poi «Register».
2. Apri la [dashboard di Sentinel Hub](https://shapps.dataspace.copernicus.eu/dashboard/), scheda «User Settings», sezione «OAuth clients», pulsante «Create». Scegli un nome e una scadenza.
3. Copia subito i due valori in `.env`. Il segreto si vede una volta sola.

        CDSE_CLIENT_ID=il tuo identificativo
        CDSE_CLIENT_SECRET=il tuo segreto

4. Avvia un calcolo e controlla che la verifica sia stata eseguita, come spiega la [guida](../guida.md).

La quota gratuita è di 10.000 unità di elaborazione al mese. L'ultima verifica pubblicata ne ha usate {{s:verification.cdse_usage.processing_units|0}}. Istruzioni ufficiali: [autenticazione](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html) e [quote](https://documentation.dataspace.copernicus.eu/Quotas.html).

Se il segreto scade o lo perdi, creane uno nuovo nella stessa pagina. A che cosa servono questi dati è spiegato nella scheda [Copernicus](copernicus.md).

## ENTSO-E

Si ottiene un solo valore, il *token*. Va chiesto con un messaggio.

1. Registrati su [transparency.entsoe.eu](https://transparency.entsoe.eu): «Login», poi «Register». Conferma l'indirizzo dal messaggio che ricevi.
2. Scrivi a transparency@entsoe.eu con oggetto «RESTful API access» e, nel testo, l'indirizzo con cui ti sei registrato. **Senza questo passo il pulsante per creare il token non compare.**
3. Attendi la conferma: secondo il centro assistenza arriva entro tre giorni lavorativi.
4. Entra di nuovo, apri «My Account Settings» e premi «Generate a new token».
5. Metti in `.env` il token e accendi la modalità personale:

        ENTSOE_API_TOKEN=il tuo token
        DC_MONITOR_PERSONAL_DATA=1

Istruzioni ufficiali: [come ottenere il token](https://transparencyplatform.zendesk.com/hc/en-us/articles/12845911031188-How-to-get-security-token). I valori orari calcolati con il tuo token sono per uso personale e non vanno pubblicati; il progetto pubblica solo medie annue e mensili: la scheda [ENTSO-E](entsoe.md) spiega perché.

## La password della base di dati

Non è una chiave da chiedere: la scegli tu, ed è l'unico valore obbligatorio per avviare la versione completa. Deve essere lunga e casuale, con sole cifre e lettere:

    openssl rand -hex 32

Il risultato va in `DC_MONITOR_DB_PASSWORD`. Un carattere come `/` romperebbe l'indirizzo di connessione.

## Senza chiavi

- **Senza Copernicus** la stima si calcola lo stesso. Mancano la verifica dei siti e le immagini dell'NO₂.
- **Senza ENTSO-E** non cambia nulla nella stima. Restano visibili le medie per zona già pubblicate.
