# Agentic AI Shopping Assistant — dev/run shortcuts
#
# Local setup: native Windows PostgreSQL 16 (not docker-compose Postgres —
# see README's Docker Desktop note) + Redis via docker-compose. For normal use:
#     make redis && make run
#
# Override the interpreter if you are not using the shared venv:
#     make run PY=python

PY   ?= ../venv/Scripts/python.exe
HOST ?= 127.0.0.1
PORT ?= 8000
PGHOST ?= localhost
PGUSER ?= postgres
PGDB   ?= ecommerce_agent

.DEFAULT_GOAL := help

.PHONY: help install redis redis-stop db-reset seed reseed run dev health docs clean deploy destroy

help:                ## Show this help
	@echo "Agentic AI Shopping Assistant - available targets:"
	@echo "  make install    Install Python dependencies into the shared venv"
	@echo "  make redis      Start the Redis container (docker-compose)"
	@echo "  make redis-stop Stop the Redis container"
	@echo "  make db-reset   Drop/recreate the local database, pgvector, and roles (prompts for the postgres password)"
	@echo "  make seed       Populate the catalog/users/orders/reviews/embeddings"
	@echo "  make reseed     db-reset + seed in one step"
	@echo "  make run        Run the app (backend + bundled frontend) on port $(PORT)"
	@echo "  make dev        Same as run, with auto-reload"
	@echo "  make health     Curl the health endpoint"
	@echo "  make docs       Print the Swagger UI URL"
	@echo "  make clean      Remove __pycache__ caches"
	@echo "  make deploy     terraform apply (AWS, not yet proven -- see infra/README.md)"
	@echo "  make destroy    terraform destroy (tear down between sessions!)"

install:             ## Install dependencies
	$(PY) -m pip install -r requirements.txt

redis:               ## Start Redis (docker-compose)
	docker compose up -d redis

redis-stop:          ## Stop Redis
	docker compose stop redis

db-reset:            ## Drop/recreate the DB + pgvector + sql_agent_readonly role
	psql -U $(PGUSER) -h $(PGHOST) -c "DROP DATABASE IF EXISTS $(PGDB);"
	psql -U $(PGUSER) -h $(PGHOST) -c "CREATE DATABASE $(PGDB);"
	psql -U $(PGUSER) -h $(PGHOST) -d $(PGDB) -c "CREATE EXTENSION IF NOT EXISTS vector;"
	psql -U $(PGUSER) -h $(PGHOST) -d $(PGDB) -c "DO \$$\$$ BEGIN IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'sql_agent_readonly') THEN CREATE ROLE sql_agent_readonly LOGIN PASSWORD 'sql_agent_readonly'; END IF; END \$$\$$;"
	psql -U $(PGUSER) -h $(PGHOST) -d $(PGDB) -c "GRANT CONNECT ON DATABASE $(PGDB) TO sql_agent_readonly; GRANT USAGE ON SCHEMA public TO sql_agent_readonly;"

seed:                ## Populate the dummy dataset + knowledge embeddings
	$(PY) -m data.seed.seed_runner

reseed:              ## db-reset + seed
	$(MAKE) db-reset
	$(MAKE) seed

run:                 ## Backend serving the UI (recommended)
	$(PY) -m uvicorn backend.app.main:app --host $(HOST) --port $(PORT)

dev:                 ## Backend + UI with hot reload
	$(PY) -m uvicorn backend.app.main:app --host $(HOST) --port $(PORT) --reload

health:              ## Check the running server
	@curl -s http://localhost:$(PORT)/api/health || echo "server not reachable on $(PORT)"

docs:                ## Print the Swagger UI URL
	@echo "http://localhost:$(PORT)/docs"

clean:               ## Remove __pycache__ caches
	@$(PY) -c "import shutil,glob; [shutil.rmtree(p,ignore_errors=True) for p in glob.glob('**/__pycache__',recursive=True)]; print('cleaned')"

# --- AWS (PRD 12). Default posture is DOWN; destroy between sessions. ---
deploy:              ## Stand up the AWS stack (terraform apply) -- see infra/README.md first
	terraform -chdir=infra/envs/dev init && terraform -chdir=infra/envs/dev apply

destroy:             ## Tear the AWS stack down
	terraform -chdir=infra/envs/dev destroy
