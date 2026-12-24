# dc-monitor: comandi per costruire, avviare, fermare e provare l'applicazione nei contenitori.
#
#   make build      costruisce le immagini
#   make run        avvia applicazione, base di dati, proxy, worker e server MCP (serve .env, vedi .env.example)
#   make down       ferma e rimuove i contenitori (i dati restano nei volumi)
#   make test       esegue i test in un contenitore senza rete
#   make pipeline   esegue la pipeline per un paese, es. make pipeline COUNTRY=IT NATIONAL_MW=609
#   make jobs       elenco dei lavori del worker (serve l'applicazione avviata)
#   make job        accoda un lavoro, es. make job KIND=paese COUNTRY=IT (KIND: paese, ember, riferimenti, entsoe)
#   make backup     copia di sicurezza della base di dati in backup/dcmonitor-AAAAMMGG-HHMM.dump
#                   (con DATA_ROOT: $DATA_ROOT/dc-monitor/backup/)
#   make restore    ripristina la base di dati da un file, es. make restore FILE=backup/dcmonitor-....dump
#   make logs       segue i registri di tutti i servizi
#   make smoke      controlla che il sito risponda tramite il proxy e sulla porta diretta
#   make tiles      scarica lo sfondo della mappa (PMTiles) per l'area BBOX fino a MAXZOOM
#   make data-init  prepara $DATA_ROOT/dc-monitor al primo uso (DATA_ROOT dall'ambiente o da .env)
#   make data-move  copia ./data in $DATA_ROOT/dc-monitor senza sovrascrivere né cancellare
#   make mac-start  su un Mac con DC_MONITOR_COLIMA=1: accende la macchina Colima sul disco esterno e avvia
#   make mac-stop   ferma applicazione e macchina; dati e base di dati restano
#   make mac-status macchina, contenitori e spazio sul disco
#   make mac-env    variabili per usare docker a mano: eval "$(make -s mac-env)"

COMPOSE     ?= docker compose
COUNTRY     ?= IT
NATIONAL_MW ?=
# Argomenti in più per la pipeline, es. ARGS="--verify"
ARGS        ?=
FILE        ?=
HTTPS_PORT  ?= 443
WEB_PORT    ?= 8000

# Sfondo della mappa: estratto della build Protomaps, Italia fino allo zoom 12 (circa 585 MB).
PROTOMAPS_BUILD ?= 20261212
BBOX            ?= 6.6,35.4,18.6,47.1
MAXZOOM         ?= 12
PMTILES_IMAGE   ?= protomaps/go-pmtiles:v1.31.2

# Cartella dei dati (issue #88). DATA_ROOT arriva dall'ambiente o, se manca, dalla sua riga in .env: .env non
# va incluso per intero, contiene password. Si tolgono le virgolette e gli eventuali commenti in coda.
HASH := \#
env_value = $(shell test -f .env && tr -d '\r' < .env | sed -nE 's/^[[:space:]]*(export[[:space:]]+)?$(1)[[:space:]]*=[[:space:]]*//p' | tail -n 1 | \
	sed -e "s/^\"\([^\"]*\)\".*/\1/;t" -e "s/^'\([^']*\)'.*/\1/;t" -e 's/[[:space:]]$(HASH).*//' -e 's/[[:space:]]*$$//')
ifeq ($(origin DATA_ROOT),undefined)
DATA_ROOT := $(call env_value,DATA_ROOT)
endif
ifeq ($(origin DC_MONITOR_COLIMA),undefined)
DC_MONITOR_COLIMA := $(call env_value,DC_MONITOR_COLIMA)
endif

# Mac con Colima (issue #101): tutti i comandi make parlano con la macchina di dc-monitor, mai con un altro Docker.
# PostGIS nativo per arm64 solo qui: altrove l'immagine non cambia sotto una base di dati esistente.
ifeq ($(strip $(DC_MONITOR_COLIMA)),1)
ifeq ($(strip $(DATA_ROOT)),)
$(error DC_MONITOR_COLIMA=1 richiede DATA_ROOT in .env, il percorso del disco esterno)
endif
export DATA_ROOT DC_MONITOR_COLIMA
export COLIMA_HOME := $(DATA_ROOT)/dc-monitor-colima
export COLIMA_CACHE_HOME := $(COLIMA_HOME)/cache
unexport LIMA_HOME
export DOCKER_HOST := unix://$(COLIMA_HOME)/dc-monitor/docker.sock
export DC_MONITOR_DB_IMAGE := imresamu/postgis:17-3.5
export DC_MONITOR_DB_PLATFORM := linux/arm64
endif

ifeq ($(strip $(DATA_ROOT)),)
DATA_DIR   := $(CURDIR)/data
BACKUP_DIR := backup
else
DATA_DIR   := $(DATA_ROOT)/dc-monitor
BACKUP_DIR := $(DATA_DIR)/backup
endif

.DEFAULT_GOAL := help
.PHONY: help build run down test pipeline jobs job backup restore logs smoke tiles check-data data-init data-move \
	mac-start mac-stop mac-status mac-env

help:
	@sed -n 's/^#   //p' $(MAKEFILE_LIST)

build:
	$(COMPOSE) build

# Con DATA_ROOT la cartella deve esistere già: se il disco non è collegato non si crea nulla.
check-data:
ifeq ($(strip $(DATA_ROOT)),)
	@mkdir -p "$(DATA_DIR)"
else
	@test -d "$(DATA_DIR)" || { echo "cartella dei dati non trovata: $(DATA_DIR)"; \
		echo "Forse il disco indicato da DATA_ROOT non è collegato; al primo uso: make data-init"; exit 1; }
endif

data-init:
ifeq ($(strip $(DATA_ROOT)),)
	@echo "DATA_ROOT non è impostata: i dati restano in ./data, niente da preparare."
else
	@test -d "$(DATA_ROOT)" || { echo "DATA_ROOT non esiste: $(DATA_ROOT). Forse il disco non è collegato."; exit 1; }
	@for d in osm cache tiles no2 backup; do mkdir -p "$(DATA_DIR)/$$d" || exit 1; done
	@echo "cartella dei dati pronta: $(DATA_DIR)"
endif

# Porta nella nuova cartella i dati già raccolti, compreso il registro Copernicus (cache/cdse). L'origine resta.
data-move: check-data
ifeq ($(strip $(DATA_ROOT)),)
	@echo "DATA_ROOT non è impostata: non c'è una destinazione."; exit 1
else
	rsync -rlt --ignore-existing --exclude=.gitkeep "$(CURDIR)/data/" "$(DATA_DIR)/"
	@echo "copia finita in $(DATA_DIR); ./data non è stata toccata"
endif

# Nei contenitori non c'è git: la versione del codice, per il manifesto dell'istantanea, si passa da qui.
run: check-data build
	DC_MONITOR_VERSION="$${DC_MONITOR_VERSION:-$$(git rev-parse HEAD 2>/dev/null)}" $(COMPOSE) up -d --remove-orphans
	@echo "dc-monitor avviato: https://$${DC_MONITOR_DOMAIN:-localhost} (diretto: http://127.0.0.1:$(WEB_PORT))"

down:
	$(COMPOSE) --profile tools down --remove-orphans

# I test non usano la rete e non servono .env né la base di dati.
test:
	docker build --target test -t dc-monitor-test .
	docker run --rm --network none dc-monitor-test

pipeline: check-data build
	$(COMPOSE) run --rm pipeline --country $(COUNTRY) $(if $(NATIONAL_MW),--national-mw $(NATIONAL_MW)) --export-files $(ARGS)

jobs:
	$(COMPOSE) exec -T worker python -m pipeline.jobs list

# Il paese si passa solo al lavoro "paese": gli altri non ne vogliono.
job:
	@test -n "$(KIND)" || { echo "indica il tipo: make job KIND=paese COUNTRY=IT"; exit 1; }
	$(COMPOSE) exec -T worker python -m pipeline.jobs add --kind $(KIND) $(if $(filter paese,$(KIND)),--country $(COUNTRY))

backup: check-data
	mkdir -p "$(BACKUP_DIR)"
	$(COMPOSE) exec -T db pg_dump -U dcmonitor -d dcmonitor -Fc > "$(BACKUP_DIR)/dcmonitor-$$(date +%Y%m%d-%H%M).dump"
	@ls -l "$(BACKUP_DIR)" | tail -1

restore:
	@test -n "$(FILE)" || (echo "indica il file: make restore FILE=backup/...dump" && exit 1)
	@test -f "$(FILE)" || { echo "file non trovato: $(FILE)"; exit 1; }
	$(COMPOSE) stop web worker mcp
	$(COMPOSE) exec -T db pg_restore -U dcmonitor -d dcmonitor --clean --if-exists --no-owner < "$(FILE)"
	$(COMPOSE) start web worker mcp

logs:
	$(COMPOSE) logs -f

tiles: check-data
	mkdir -p "$(DATA_DIR)/tiles"
	docker run --rm -v "$$(cd "$(DATA_DIR)/tiles" && pwd):/out" $(PMTILES_IMAGE) extract \
		https://build.protomaps.com/$(PROTOMAPS_BUILD).pmtiles /out/basemap.pmtiles --bbox=$(BBOX) --maxzoom=$(MAXZOOM)

mac-start: check-data
	@scripts/mac.sh start
	@$(MAKE) --no-print-directory run

mac-stop mac-status mac-env:
	@scripts/mac.sh $(@:mac-%=%)

# Controllo rapido che il sito risponda tramite il proxy e sulla porta diretta: pagina e salute dell'API.
smoke:
	@curl -fsSk -o /dev/null https://localhost:$(HTTPS_PORT)/ && echo "pagina: ok"
	@curl -fsSk https://localhost:$(HTTPS_PORT)/api/health && echo "  <- /api/health: ok"
	@curl -fsS -o /dev/null http://127.0.0.1:$(WEB_PORT)/ && echo "porta diretta $(WEB_PORT): ok"
