# Feedback loop: `make check` must pass before every commit. No GPU or mic needed.
PY := .venv/bin/python

.PHONY: check lint fmt test config-example smoke install dev

check: lint test ## lint + tests

lint: ## ruff lint and format check
	$(PY) -m ruff check src tests
	$(PY) -m ruff format --check src tests

fmt: ## auto-fix lint and format
	$(PY) -m ruff check --fix src tests
	$(PY) -m ruff format src tests

test: ## unit tests (pure logic, no hardware)
	$(PY) -m pytest -q

config-example: ## regenerate config.example.toml from src/dictado/config.py
	$(PY) -m dictado.cli config-example > config.example.toml

smoke: ## manual end-to-end check with real hardware (needs mic + X11)
	bin/dictado quit; sleep 1
	bin/dictado en; sleep 6; bin/dictado status
	bin/dictado mic; sleep 1; bin/dictado status
	bin/dictado stop; sleep 1; bin/dictado status
	@echo "Now press your dictation key and speak; check 'bin/dictado log'."

install: ## set up .venv, config, command and shortcuts
	./install.sh

dev: ## install + dev tools (pytest, ruff)
	./install.sh --no-shortcuts
	uv pip install -q -p .venv pytest ruff
