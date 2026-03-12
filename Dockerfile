# --- Stage 1: Base (Dependencies installation) ---
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-cache --no-install-project

# --- Stage 2: Development/Test  ---
FROM base AS test
COPY report.html .
COPY log_analyzer.py .
COPY tests.py .
CMD ["bash", "-c", "uv run ruff check . && uv run mypy . && uv run pytest tests.py"]

FROM python:3.12-slim AS run

WORKDIR /app
RUN mkdir -p /app/nginx_logs /app/analysis_reports

COPY --from=base /app/.venv/ /app/.venv/
COPY report.html .
COPY log_analyzer.py .

ENV PATH="/app/.venv/bin:$PATH"

CMD ["python", "log_analyzer.py", "--config", "config.json"]
