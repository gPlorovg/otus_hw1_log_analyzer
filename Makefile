# Переменные
MODE ?= run
PYTHON := uv run python
PYTEST := uv run python -m pytest
SRC := log_analyzer.py
TESTS := tests.py

.PHONY: all install lint test test-cov run docker-run docker-test docker-build

all: lint test

install:
	uv sync

lint:
	@echo "Running analysis..."
	uv run ruff check .
	uv run mypy .

test:
	@echo "Running tests..."
	$(PYTEST) $(TESTS)

test-cov:
	@echo "Running tests with coverage..."
	$(PYTEST) --cov=log_analyzer --cov-report=term-missing --cov-report=html $(TESTS)

run:
	@echo "Running the application..."
	$(PYTHON) $(SRC)


docker-build:
	docker build --target $(MODE) -t log-analyzer-$(MODE) .

docker-test:
	docker run --rm log-analyzer-test

docker-run:
	docker run --rm \
		-v $(CURDIR)/nginx_logs:/app/nginx_logs:ro \
		-v $(CURDIR)/analysis_reports:/app/analysis_reports \
		-v $(CURDIR)/config.json:/app/config.json:ro \
		log-analyzer-run
