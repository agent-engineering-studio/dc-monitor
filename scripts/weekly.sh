#!/usr/bin/env bash
# Controllo settimanale dei dati del sito (issue #92). Si usa tramite make:
#
#   make site-weekly          se c'è un aggiornamento da fare, Claude lo esegue con la skill dc-monitor e apre la pull
#                             request; altrimenti finisce subito, senza accendere nulla e senza usare Claude
#   make site-weekly-plist    stampa l'attività pianificata per macOS
#
# Claude può eseguire solo i comandi elencati qui sotto: non può accettare differenze oltre soglia, approvare report
# o unire pull request. Lavora solo da un checkout pulito di main, che prima aggiorna con «git pull --ff-only».
set -euo pipefail
cd "$(dirname "$0")/.."
REPO=$(pwd -P)
COUNTRY=${2:-IT}
[[ "$COUNTRY" =~ ^[A-Z]{2}$ ]] || { echo "COUNTRY richiede un codice ISO a due lettere, es. IT" >&2; exit 1; }

tell() {      # nel registro e, su macOS, in una notifica
  echo "$(date '+%Y-%m-%d %H:%M') $1"
  if [ "$(uname -s)" = Darwin ]; then
    osascript -e 'on run a' -e 'display notification (item 1 of a) with title "dc-monitor"' -e 'end run' "$1" >/dev/null 2>&1 || true
  fi
}

weekly() {
  local out colima=${DC_MONITOR_COLIMA:-} was_off=0 code=0
  out=$(make -s site-due COUNTRY="$COUNTRY" 2>&1) || true
  echo "$out"
  case "$out" in
    *"esito: niente-da-fare"*) return 0 ;;
    *"esito: dovuto"*) ;;
    *) tell "Controllo settimanale non riuscito: leggi il registro."; return 1 ;;
  esac
  command -v claude >/dev/null || { tell "Dati da aggiornare, ma manca il comando claude."; return 1; }
  if [ "$(git branch --show-current)" != main ] || [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    tell "Dati da aggiornare, ma il progetto non è su main senza modifiche."; return 1
  fi
  git pull --quiet --ff-only origin main || { tell "Dati da aggiornare, ma main non si allinea a GitHub."; return 1; }

  out=$(make -s mac-status 2>&1) || true
  case "$out" in
    *"macchina: spenta"*) colima=1 was_off=1 ;;
    *"macchina: accesa"*) colima=1 ;;
    *DC_MONITOR_COLIMA=1*) colima="" ;;
    *) echo "$out"; tell "Dati da aggiornare, ma l'ambiente non è pronto. Il disco è collegato?"; return 1 ;;
  esac
  local allowed=("Bash(make site-due COUNTRY=$COUNTRY)" "Bash(make site-status COUNTRY=$COUNTRY)"
    "Bash(make site-status COUNTRY=$COUNTRY WAIT=540)" "Bash(make job KIND=paese COUNTRY=$COUNTRY)"
    "Bash(make site-prepare COUNTRY=$COUNTRY)" "Bash(make site-pr COUNTRY=$COUNTRY)")
  if [ -n "$colima" ]; then allowed+=("Bash(make mac-status)" "Bash(make mac-start)")
  else allowed+=("Bash(make run)"); fi

  # solo le impostazioni del progetto e nessun server MCP: i permessi personali di chi pianifica non si sommano
  claude -p "/dc-monitor Esecuzione pianificata: aggiorna i dati del sito per $COUNTRY." \
    --permission-mode dontAsk --setting-sources project --strict-mcp-config \
    --allowedTools "Skill(dc-monitor)" "${allowed[@]}" </dev/null || code=$?

  # si spegne qui, non da Claude: vale anche se si è interrotto
  if [ "$was_off" = 1 ]; then make -s mac-stop || { tell "La macchina non si è spenta: make mac-stop."; code=1; }; fi
  out=$(make -s site-due COUNTRY="$COUNTRY" 2>&1) || true
  case "$out" in
    *"pull request di dati aperta: "*) tell "Pull request dei dati da rileggere: $(sed -n 's/.*aperta: //p' <<<"$out")" ;;
    *) tell "Dati non aggiornati: serve una persona, leggi il registro."; code=1 ;;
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
