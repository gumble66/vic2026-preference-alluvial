.DEFAULT_GOAL := help
.PHONY: help install scrape rebuild dev pages test lint fix

PORT ?= 8080

help: ## List targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

install: ## Install dependencies (uv sync)
	uv sync

scrape: ## Fresh live scrape of VEC results into output/ (DISTRICT="Albert Park" for one)
	uv run python vic2026_preference_alluvial.py $(if $(DISTRICT),--district "$(DISTRICT)")

rebuild: ## Rebuild dashboard from output/ CSV without contacting the VEC
	uv run python vic2026_preference_alluvial.py --from-csv output/victoria_2026_preference_flows.csv

dev: ## Serve output/ on the first free port from 8080 and print the URL
	@port=$(PORT); while uv run python -c "import socket,sys; s=socket.socket(); sys.exit(s.connect_ex(('127.0.0.1',$$port))!=0)"; do port=$$((port+1)); done; \
	echo "Dashboard: http://localhost:$$port/victoria_2026_preference_flows.html"; \
	uv run python -m http.server $$port --bind 127.0.0.1 --directory output

pages: ## Copy the dashboard into github-pages/index.html
	cp output/victoria_2026_preference_flows.html github-pages/index.html

test: ## Run tests
	uv run pytest -q

lint: ## Check code with ruff
	uv run ruff check .
	uv run ruff format --check .

fix: ## Auto-fix lint and format
	uv run ruff check --fix .
	uv run ruff format .
