PYTHON ?= python

.PHONY: setup test lint build build-python qc all reproduce

setup:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .

# Compile Python sources; the website has its own build command.
build: build-python

build-python:
	$(PYTHON) -m compileall -q src

qc:
	$(PYTHON) scripts/raw_store.py restore
	$(PYTHON) scripts/normalize_openalex.py

reproduce:
	$(PYTHON) scripts/rebuild_from_fixtures.py

all: lint test build
