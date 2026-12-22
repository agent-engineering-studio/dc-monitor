# dc-monitor: comandi per costruire, avviare, fermare e provare l'applicazione nei contenitori.
#
#   make build      costruisce le immagini
#   make run        avvia applicazione, base di dati, proxy e pianificazione (serve .env, vedi .env.example)
#   make down       ferma e rimuove i contenitori (i dati restano nei volumi)
#   make test       esegue i test in un contenitore senza rete
#   make pipeline   esegue la pipeline per un paese, es. make pipeline COUNTRY=IT NATIONAL_MW=609
#   make backup     copia di sicurezza della base di dati in backup/dcmonitor-AAAAMMGG-HHMM.dump
#   make restore    ripristina la base di dati da un file, es. make restore FILE=backup/dcmonitor-....dump
#   make logs       segue i registri di tutti i servizi
#   make smoke      controlla che il sito risponda tramite il proxy e sulla porta diretta
#   make tiles      scarica lo sfondo della mappa (PMTiles) per l'area BBOX fino a MAXZOOM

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

.DEFAULT_GOAL := help
.PHONY: help build run down test pipeline backup restore logs smoke tiles

help:
	@sed -n 's/^#   //p' $(MAKEFILE_LIST)

build:
	$(COMPOSE) build

run: build
	$(COMPOSE) up -d
	@echo "dc-monitor avviato: https://$${DC_MONITOR_DOMAIN:-localhost} (diretto: http://127.0.0.1:$(WEB_PORT))"

down:
	$(COMPOSE) --profile tools down --remove-orphans

# I test non usano la rete e non servono .env né la base di dati.
test:
	docker build --target test -t dc-monitor-test .
	docker run --rm --network none dc-monitor-test

pipeline: build
	$(COMPOSE) run --rm pipeline --country $(COUNTRY) $(if $(NATIONAL_MW),--national-mw $(NATIONAL_MW)) --export-files $(ARGS)

backup:
	mkdir -p backup
	$(COMPOSE) exec -T db pg_dump -U dcmonitor -d dcmonitor -Fc > backup/dcmonitor-$$(date +%Y%m%d-%H%M).dump
	@ls -l backup | tail -1

restore:
	@test -n "$(FILE)" || (echo "indica il file: make restore FILE=backup/...dump" && exit 1)
	$(COMPOSE) stop web scheduler
	$(COMPOSE) exec -T db pg_restore -U dcmonitor -d dcmonitor --clean --if-exists --no-owner < $(FILE)
	$(COMPOSE) start web scheduler

logs:
	$(COMPOSE) logs -f

tiles:
	mkdir -p data/tiles
	docker run --rm -v "$(CURDIR)/data/tiles:/out" $(PMTILES_IMAGE) extract \
		https://build.protomaps.com/$(PROTOMAPS_BUILD).pmtiles /out/basemap.pmtiles --bbox=$(BBOX) --maxzoom=$(MAXZOOM)

# Controllo rapido che il sito risponda tramite il proxy e sulla porta diretta: pagina e salute dell'API.
smoke:
	@curl -fsSk -o /dev/null https://localhost:$(HTTPS_PORT)/ && echo "pagina: ok"
	@curl -fsSk https://localhost:$(HTTPS_PORT)/api/health && echo "  <- /api/health: ok"
	@curl -fsS -o /dev/null http://127.0.0.1:$(WEB_PORT)/ && echo "porta diretta $(WEB_PORT): ok"
