# dc-monitor: comandi per costruire, avviare, fermare e provare l'applicazione nei contenitori.
#
#   make build      costruisce l'immagine
#   make run        avvia API e mappa su http://127.0.0.1:8000
#   make down       ferma e rimuove i contenitori
#   make test       esegue i test nel contenitore (senza rete)
#   make pipeline   esegue la pipeline per un paese, es. make pipeline COUNTRY=IT NATIONAL_MW=609

COMPOSE     ?= docker compose
PORT        ?= 8000
COUNTRY     ?= IT
NATIONAL_MW ?=
# Argomenti in più per la pipeline, es. ARGS="--verify"
ARGS        ?=

export PORT

.DEFAULT_GOAL := help
.PHONY: help build run down test pipeline logs smoke

help:
	@sed -n 's/^#   //p' $(MAKEFILE_LIST)

build:
	$(COMPOSE) build web

run: build
	$(COMPOSE) up -d web
	@echo "dc-monitor in ascolto su http://127.0.0.1:$(PORT)"

down:
	$(COMPOSE) --profile tools down --remove-orphans

test: build
	$(COMPOSE) run --rm test

pipeline: build
	$(COMPOSE) run --rm pipeline --country $(COUNTRY) $(if $(NATIONAL_MW),--national-mw $(NATIONAL_MW)) $(ARGS)

logs:
	$(COMPOSE) logs -f web

# Controllo rapido che l'applicazione avviata risponda: pagina e API.
smoke:
	@curl -fsS -o /dev/null http://127.0.0.1:$(PORT)/ && echo "pagina: ok"
	@curl -fsS http://127.0.0.1:$(PORT)/api/countries && echo "  <- /api/countries: ok"
