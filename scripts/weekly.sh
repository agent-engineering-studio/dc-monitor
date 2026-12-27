#!/usr/bin/env bash
# Controllo settimanale dei dati del sito (issue #92). Si usa tramite make:
#
#   make site-weekly          se c'è un aggiornamento da fare accende dc-monitor, attende i calcoli, fa leggere le
#                             differenze a Claude, che apre la pull request, e spegne; altrimenti finisce subito
#   make site-weekly-plist    stampa l'attività pianificata per macOS
#
# Ambiente, attese e spegnimento li gestisce questo script. Claude riceve solo i tre comandi elencati sotto: non può
# accettare differenze oltre soglia né unire pull request, cioè approvare dati e report. Si lavora solo da un checkout di main
# senza modifiche né commit propri, che prima si aggiorna con «git pull --ff-only».
set -euo pipefail
# make passa ai figli le variabili della riga di comando: un ACCEPT=1 non deve arrivare fin qui
unset MAKEFLAGS MFLAGS MAKEOVERRIDES GNUMAKEFLAGS ACCEPT DRY NOTE WAIT KIND REPORT
cd "$(dirname "$0")/.."
REPO=$(pwd -P)
COUNTRY=${2:-IT}
[[ "$COUNTRY" =~ ^[A-Z]{2}$ ]] || { echo "COUNTRY richiede un codice ISO a due lettere, es. IT" >&2; exit 1; }
JOBS_MAX_S=${WEEKLY_JOBS_MAX_S:-10800}        # attesa massima dei calcoli: la prima verifica Copernicus è lunga
CLAUDE_MAX_S=${WEEKLY_CLAUDE_MAX_S:-1800}     # tempo massimo per Claude

child="" turn_off="" OUT=""

tell() {      # nel registro e, su macOS, in una notifica
  echo "$(date '+%Y-%m-%d %H:%M') $1"
  if [ "$(uname -s)" = Darwin ]; then
    osascript -e 'on run a' -e 'display notification (item 1 of a) with title "dc-monitor"' -e 'end run' "$1" >/dev/null 2>&1 || true
  fi
}
fail() { tell "$1"; exit 1; }

# bash esegue i trap solo fra un comando e l'altro: i comandi lunghi vanno in sottofondo, con wait
run() {
  local code=0
  "$@" </dev/null & child=$!
  wait "$child" || code=$?
  child=""
  return "$code"
}
ask() {       # esegue, mostra l'uscita e la tiene in OUT; l'esito si legge dal testo
  run "$@" >"$TMP" 2>&1 || true
  OUT=$(cat "$TMP"); echo "$OUT"
}

cleanup() {
  local code=$?
  trap - EXIT
  trap '' INT TERM HUP                        # lo spegnimento non si interrompe
  [ -z "$child" ] || kill "$child" 2>/dev/null || true
  rm -f "$TMP"
  if [ -n "$turn_off" ] && ! make -s "$turn_off"; then
    tell "dc-monitor non si è spento: esegui make $turn_off."
    [ "$code" != 0 ] || code=1
  fi
  exit "$code"
}

wait_for_data() {     # calcoli del mese: attende, e se nessuno li ha chiesti li accoda una volta sola
  local start=$SECONDS asked=""
  while [ $((SECONDS - start)) -lt "$JOBS_MAX_S" ]; do
    ask make -s site-status COUNTRY="$COUNTRY" WAIT=540
    case "$OUT" in
      *"esito: pronto"*) return 0 ;;
      *"esito: in-corso"*) ;;
      *"esito: non-pronto"*)
        case "$OUT" in *"lavoro paese di questo mese: sì"*) return 1 ;; esac
        # all'avvio il worker accoda da solo i lavori scaduti: gli si dà il tempo di farlo
        if [ -z "$asked" ]; then asked=wait; run sleep "${WEEKLY_PAUSE_S:-45}"
        elif [ "$asked" = wait ]; then asked=yes; ask make -s job KIND=paese COUNTRY="$COUNTRY"
        else return 1; fi ;;
      *) return 1 ;;
    esac
  done
  return 1
}

weekly() {
  TMP=$(mktemp)
  trap cleanup EXIT
  trap 'echo "interrotto" >&2; exit 143' INT TERM HUP
  ask make -s site-due COUNTRY="$COUNTRY"
  case "$OUT" in
    *"esito: niente-da-fare"*) exit 0 ;;
    *"esito: dovuto"*) ;;
    *) fail "Controllo settimanale non riuscito: leggi il registro." ;;
  esac
  command -v claude >/dev/null || fail "Dati da aggiornare, ma manca il comando claude."
  if [ "$(git branch --show-current)" != main ] || [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    fail "Dati da aggiornare, ma il progetto non è su main senza modifiche."
  fi
  run git pull --quiet --ff-only origin main || fail "Dati da aggiornare, ma main non si allinea a GitHub."
  [ "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" ] || fail "Dati da aggiornare, ma main ha commit non inviati."

  # si riavvia sempre, anche se è già acceso: i contenitori devono avere il codice appena aggiornato. Alla fine si
  # spegne solo ciò che era spento
  local start=mac-start
  ask make -s mac-status
  case "$OUT" in
    *"macchina: accesa, ma"*) fail "Dati da aggiornare, ma la macchina è accesa a metà: make mac-stop." ;;
    *"macchina: accesa"*) ;;
    *"macchina: spenta"*) turn_off=mac-stop ;;
    *"DC_MONITOR_COLIMA=1"*)
      start=run
      docker info >/dev/null 2>&1 || fail "Dati da aggiornare, ma Docker è spento."
      [ -n "$(docker ps -q --filter name=dc-monitor-worker)" ] || turn_off=down ;;
    *) fail "Dati da aggiornare, ma l'ambiente non è pronto. Il disco è collegato?" ;;
  esac
  run make -s "$start" || fail "Dati da aggiornare, ma dc-monitor non si avvia: leggi il registro."
  wait_for_data || fail "Calcolo dei dati non riuscito o troppo lungo: leggi il registro."

  # Solo le impostazioni del progetto e nessun server MCP: i permessi personali di chi pianifica non si sommano
  local watchdog
  claude -p "/dc-monitor Scheduled run: the data for $COUNTRY are calculated, prepare them and open the pull request." \
    --permission-mode dontAsk --setting-sources project --strict-mcp-config \
    --disallowedTools "Read(./.env)" "Read(./data/personal/**)" "Edit" "Write" "WebFetch" "WebSearch" \
    --allowedTools "Skill(dc-monitor)" "Bash(make site-status COUNTRY=$COUNTRY)" \
    "Bash(make site-prepare COUNTRY=$COUNTRY)" "Bash(make site-pr COUNTRY=$COUNTRY)" </dev/null & child=$!
  ( trap 'kill "$nap" 2>/dev/null; exit' TERM; sleep "$CLAUDE_MAX_S" & nap=$!; wait "$nap"
    echo "Claude oltre il tempo massimo: interrotto" >&2; kill "$child" ) & watchdog=$!
  local code=0
  wait "$child" || code=$?
  child=""
  kill "$watchdog" 2>/dev/null || true

  ask make -s site-due COUNTRY="$COUNTRY"
  case "$OUT" in
    *"pull request di dati aperta: "*) tell "Pull request dei dati da rileggere: $(sed -n 's/.*aperta: //p' <<<"$OUT")" ;;
    *"esito: errore"*) fail "Esito da controllare su GitHub: la verifica finale non è riuscita." ;;
    *) fail "Dati non aggiornati: serve una persona, leggi il registro." ;;
  esac
  return "$code"
}

plist() {
  local log="$HOME/Library/Logs/dc-monitor-weekly.log" repo
  repo=$(sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' <<<"$REPO")
  cat <<XML
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>dc-monitor.weekly</string>
  <key>ProgramArguments</key>
  <array><string>/usr/bin/make</string><string>-C</string><string>$repo</string><string>site-weekly</string><string>COUNTRY=$COUNTRY</string></array>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
  <key>StartCalendarInterval</key>
  <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>9</integer><key>Minute</key><integer>0</integer></dict>
  <key>ExitTimeOut</key><integer>120</integer>
  <key>StandardOutPath</key><string>$log</string>
  <key>StandardErrorPath</key><string>$log</string>
</dict></plist>
XML
}

case "${1:-}" in
  run) weekly ;;
  plist) plist ;;
  *) echo "uso: make site-weekly oppure make site-weekly-plist" >&2; exit 2 ;;
esac
