# BI stack: docker + compose + make. Stock metabase + its own postgres metadata; on prod also
# nginx-tls (build, TLS DNS-01). One command `make up`, mode picked by `ENV=local|prod` (default
# local) — modes differ in the set of compose files, not in separate targets. Config is in
# docker-compose.makefile*.yaml (defaults ${VAR:-...}); `.env` — secrets ONLY (see .env.example).
# Compose files with the `.makefile.` infix run only via make (not auto-detected by docker).
BUILD_DATE ?= $(shell date -u +"%Y-%m-%dT%H:%M:%S+00:00")
VCS_REF    ?= $(shell git rev-parse --short HEAD 2>/dev/null || echo unknown)
VERSION    ?= $(shell git describe --tags --always --abbrev=7 2>/dev/null || echo dev)
DOCKER_BUILDKIT ?= 1

ENV ?= local
export ENV

DOCKER_COMPOSE := \
	DOCKER_BUILDKIT="$(DOCKER_BUILDKIT)" \
	COMPOSE_DOCKER_CLI_BUILD="$(DOCKER_BUILDKIT)" \
	BUILD_DATE="$(BUILD_DATE)" \
	VCS_REF="$(VCS_REF)" \
	VERSION="$(VERSION)" \
	docker compose

BASE := -f docker-compose.makefile.yaml
ifeq ($(ENV),prod)
FILES := $(BASE) -f docker-compose.makefile.prod.yaml
else
FILES := $(BASE) -f docker-compose.makefile.local.yaml
endif

.PHONY: help
help: ## Print help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "%-16s %s\n", $$1, $$2}' | sort

# --- Start (ENV=local|prod, default local). Order is held by depends_on + the nested targets below ---
.PHONY: up up-bi-postgres up-metabase up-nginx-tls
up: ## Start the stack (ENV=local|prod, default local); waits each service healthy
	@scripts/preflight.sh $(ENV)
ifeq ($(ENV),prod)
	@$(MAKE) --no-print-directory up-nginx-tls
else
	@$(MAKE) --no-print-directory up-metabase
endif

up-bi-postgres: ## Start metadata Postgres (waits healthy)
	@$(DOCKER_COMPOSE) $(FILES) up -d --wait bi-postgres

up-metabase: up-bi-postgres ## Start Metabase after Postgres (waits healthy)
	@$(DOCKER_COMPOSE) $(FILES) up -d --wait metabase

up-nginx-tls: up-metabase ## Start nginx-tls after Metabase (ENV=prod; renders cert config)
	@scripts/render-tls-config.sh
	@$(DOCKER_COMPOSE) $(FILES) up -d --wait nginx-tls

# --- Build of the nginx-tls image (nginx-certbot + Spaceship DNS-01 plugin), separate from start ---
.PHONY: build
build: ## Build the nginx-tls image (nginx-certbot + Spaceship DNS-01 plugin)
	@$(DOCKER_COMPOSE) $(BASE) -f docker-compose.makefile.prod.yaml build nginx-tls

# --- Maintenance ---
.PHONY: config htpasswd backup restore
config: ## Render final compose (ENV=local|prod, default local)
	@$(DOCKER_COMPOSE) $(FILES) config

htpasswd: ## Add/replace a basic-auth user for prod nginx-tls (USER=name; hidden input; keeps others)
	@scripts/htpasswd-add.sh "$(USER)"

backup: ## Encrypted dump of metadata DB → backups/ (needs BI_BACKUP_ENCRYPT_PASSWORD in .env)
	@scripts/db-backup.sh

restore: ## ⚠ DESTRUCTIVE: restore metadata from backups/FILE (FILE=metabase_db_...enc)
	@scripts/db-restore.sh "$(FILE)"

# --- Metabase as code (./mbc — dashboards/questions as files, see docs/metabase-as-code.md) ---
.PHONY: mbc-validate mbc-diff mbc-test
mbc-validate: ## Offline validation of the Metabase YAML tree (cards/dashboards/collections)
	@./mbc validate

mbc-diff: ## Compare the YAML tree against the live instance (exit 2 = drift)
	@./mbc diff

mbc-test: ## Run the mbcode pytest suite
	@.venv/bin/pytest

.PHONY: check-english
check-english: ## Fail if any tracked or new file contains Cyrillic
	@scripts/check-english.sh

# --- Stop (at the bottom: down is rare, destroy is destructive) ---
.PHONY: down destroy
down: ## Stop and remove containers of both modes (metadata volume kept)
	@$(DOCKER_COMPOSE) $(BASE) -f docker-compose.makefile.local.yaml -f docker-compose.makefile.prod.yaml down --remove-orphans

destroy: ## ⚠ DESTRUCTIVE: down + drop the metadata volume (bi-pgdata) — Metabase data lost
	@$(DOCKER_COMPOSE) $(BASE) down -v
