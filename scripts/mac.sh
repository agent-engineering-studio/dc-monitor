#!/usr/bin/env bash
# dc-monitor su un Mac con una macchina Colima propria, su un disco esterno (issue #101). Si usa tramite make, che
# legge DATA_ROOT e DC_MONITOR_COLIMA da .env:
#
#   make mac-start    accende la macchina (la crea la prima volta) e avvia l'applicazione
#   make mac-stop     ferma applicazione e macchina; dati e base di dati restano. Prima di espellere il disco
#   make mac-status   macchina, contenitori e spazio; legge soltanto
#   make mac-env      variabili per usare docker e colima a mano: eval "$(make -s mac-env)"
#
# La macchina sta in $DATA_ROOT/dc-monitor-colima, fuori dalla cartella dei dati che i contenitori vedono. Docker
# Desktop, il contesto Docker attivo e gli altri profili Colima non cambiano.
# Misure della macchina: DC_MONITOR_MAC_CPU (4), DC_MONITOR_MAC_MEMORY_GB (6) e DC_MONITOR_MAC_DISK_GB (60: il disco
# virtuale occupa solo ciò che usa, si può ingrandire e mai rimpicciolire).
set -euo pipefail

PROFILE=dc-monitor
REPO=$(cd "$(dirname "$0")/.." && pwd -P)

stop() { echo "$*" >&2; exit 1; }

[ "${DC_MONITOR_COLIMA:-}" = 1 ] || stop "in .env serve DC_MONITOR_COLIMA=1 (vedi la guida, «Mac con Colima»)"
[ -n "${DATA_ROOT:-}" ] || stop "in .env serve DATA_ROOT, il percorso del disco esterno"
: "${COLIMA_HOME:?}" "${COLIMA_CACHE_HOME:?}" "${DOCKER_HOST:?}"          # le imposta il Makefile, uguali per tutti i comandi make
DATA_DIR="$DATA_ROOT/dc-monitor"

check() {
  [ "$(uname -s)" = Darwin ] || stop "questi comandi servono solo su macOS: altrove basta make run"
  command -v colima >/dev/null || stop "manca Colima: brew install colima"
  # senza la cartella non si crea nulla: con il disco scollegato si scriverebbe sul disco interno
  [ -d "$DATA_DIR" ] || stop "cartella dei dati non trovata: $DATA_DIR. Forse il disco non è collegato; al primo uso: make data-init"
  # macOS limita a 104 caratteri il percorso dei socket: Colima ne aggiunge una cinquantina
  [ "${#COLIMA_HOME}" -le 52 ] || stop "percorso troppo lungo per Colima: $COLIMA_HOME (al massimo 52 caratteri)"
  diskutil info "$(df -P "$DATA_DIR" | awk 'END { print $1 }')" | grep -q 'File System Personality:.*APFS' ||
    stop "il disco di $DATA_ROOT non è APFS: la macchina virtuale non ci può stare. Non lo formatto."
}

# Senza la sua cartella Colima userebbe ~/.colima, che non è nostra: in quel caso non la si interroga nemmeno.
# «Accesa» è la macchina virtuale, «pronta» quella con Docker che risponde: dopo un avvio interrotto è accesa e basta.
powered() { [ -d "$COLIMA_HOME" ] && colima list 2>/dev/null | awk -v p="$PROFILE" '$1 == p && $2 == "Running" { f = 1 } END { exit !f }'; }
ready() { powered && colima status "$PROFILE" >/dev/null 2>&1 && docker ps -q >/dev/null 2>&1; }

# Una macchina accesa da un'altra copia del progetto non vede questa cartella: l'istantanea finirebbe al suo interno.
sees_repo() {
  colima ssh -p "$PROFILE" -- test -d "$REPO/pages/data" </dev/null ||
    stop "la macchina è stata accesa da un'altra copia del progetto: fermala con make mac-stop e ripeti"
}

case "${1:-}" in
  start)
    check
    if ready; then sees_repo; echo "macchina già accesa"; exit 0; fi
    ! powered || stop "la macchina è accesa ma Docker non risponde, forse per un avvio interrotto: make mac-stop, poi ripeti"
    mkdir -p "$COLIMA_HOME" "$COLIMA_CACHE_HOME"
    # la macchina vede solo i dati e la cartella dell'istantanea pubblica
    colima start "$PROFILE" --activate=false --ssh-config=false --vm-type vz --mount-type virtiofs \
      --mount "$DATA_DIR:w" --mount "$REPO/pages/data:w" \
      --cpus "${DC_MONITOR_MAC_CPU:-4}" --memory "${DC_MONITOR_MAC_MEMORY_GB:-6}" --disk "${DC_MONITOR_MAC_DISK_GB:-60}"
    ;;
  stop)
    check
    if powered; then
      # i contenitori si fermano con ordine: il worker rimette in coda il lavoro, PostGIS chiude i file. Se Docker non
      # risponde si spegne comunque
      { docker ps -q | xargs docker stop >/dev/null; } || echo "Docker non risponde: spengo comunque la macchina" >&2
      colima stop "$PROFILE" || colima stop --force "$PROFILE" || true
      ! powered || stop "la macchina è ancora accesa: NON espellere il disco. Riprova con make mac-stop"
    fi
    echo "dc-monitor è fermo: dati e base di dati restano su $DATA_ROOT"
    ;;
  status)
    check
    if ready; then
      echo "macchina: accesa"
      docker ps -a --format 'table {{.Names}}\t{{.Status}}'
    elif powered; then
      echo "macchina: accesa, ma Docker non risponde (make mac-stop, poi make mac-start)"
    else
      echo "macchina: spenta"
    fi
    df -h "$DATA_DIR"
    ;;
  env)
    printf 'export %s=%q\n' DATA_ROOT "$DATA_ROOT" COLIMA_HOME "$COLIMA_HOME" \
      COLIMA_CACHE_HOME "$COLIMA_CACHE_HOME" DOCKER_HOST "$DOCKER_HOST" \
      DC_MONITOR_DB_IMAGE "$DC_MONITOR_DB_IMAGE" DC_MONITOR_DB_PLATFORM "$DC_MONITOR_DB_PLATFORM"
    ;;
  *) stop "uso: make mac-start, mac-stop, mac-status oppure mac-env" ;;
esac
