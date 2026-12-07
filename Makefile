# Kurzbefehle für die Entwicklung. Aufruf: make <ziel>, z. B. make dev
# Läuft unter Windows (GNU make, z. B. aus MSYS2 oder Git for Windows) und Linux/macOS.

PORT ?= 8501

ifeq ($(OS),Windows_NT)
  VENV_BIN := .venv/Scripts
  PYTHON_SYS ?= py -3
else
  VENV_BIN := .venv/bin
  PYTHON_SYS ?= python3
endif

PYTHON := $(VENV_BIN)/python
FLASHCARDS := $(VENV_BIN)/flashcards
RUFF := $(VENV_BIN)/ruff

.DEFAULT_GOAL := help
.PHONY: help dev probe install test lint format check venv-pruefen

help: ## Zeigt diese Hilfe
	@echo "Ziele:"
	@echo "  make dev       Web-Oberfläche starten (http://localhost:$(PORT), nur dieser Rechner)"
	@echo "  make probe     Web-Oberfläche im Probemodus (Platzhalterbilder, nichts an Google)"
	@echo "  make install   virtuelle Umgebung .venv anlegen und Pakete installieren"
	@echo "  make test      alle Tests"
	@echo "  make lint      ruff prüfen (Lint und Formatierung)"
	@echo "  make format    ruff formatieren und Importe sortieren"
	@echo "  make check     lint und test"
	@echo ""
	@echo "Anderer Port: make dev PORT=8502"

venv-pruefen:
	@test -x "$(PYTHON)" || test -x "$(PYTHON).exe" || 	  (echo "Keine virtuelle Umgebung gefunden. Zuerst: make install"; exit 1)

dev: venv-pruefen ## Web-Oberfläche starten
	$(FLASHCARDS) web --port $(PORT)

probe: venv-pruefen ## Web-Oberfläche im Probemodus starten
	$(FLASHCARDS) web --probe --port $(PORT)

install: ## .venv anlegen und Pakete installieren
	@test -d .venv || $(PYTHON_SYS) -m venv .venv
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -e ".[dev]"

test: venv-pruefen ## Alle Tests
	$(PYTHON) -m pytest -q

lint: venv-pruefen ## ruff prüfen
	$(RUFF) check src tests
	$(RUFF) format --check src tests

format: venv-pruefen ## ruff formatieren
	$(RUFF) check --fix src tests
	$(RUFF) format src tests

check: lint test ## lint und test
