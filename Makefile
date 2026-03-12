# Переменные
PYTHON := uv run python
PYTEST := uv run python -m pytest
SRC := log_analyzer.py
TESTS := tests.py

.PHONY: all install check test test-cov run clean

all: check test

install:
	uv sync

check:
	@echo "Running static analysis..."
	pre-commit run --all-files

test:
	@echo "Running tests..."
	$(PYTEST) $(TESTS)

test-cov:
	@echo "Running tests with coverage..."
	$(PYTEST) --cov=log_analyzer --cov-report=term-missing --cov-report=html $(TESTS)

run:
	@echo "Running the application..."
	$(PYTHON) $(SRC)

clean:
	@echo "Cleaning up..."
	rm -rf `find . -name __pycache__`
	rm -f `find . -type f -name '*.py[co]' `
	rm -rf .pytest_cache .mypy_cache .coverage htmlcov
