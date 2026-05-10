FROM python:3.11-slim

WORKDIR /app

# Install build deps + uv
RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

# Use uv to install (faster, deterministic). Skip dev extras in prod.
RUN uv sync --no-dev

ENV FHIR_BASE_URL=https://hapi.fhir.org/baseR4 \
    LOG_LEVEL=INFO \
    PORT=8080

EXPOSE 8080

# Use python -m so PYTHONPATH/Python scoping is identical to local dev.
CMD ["sh", "-c", "uv run python -m lookcloser_mcp --http --port ${PORT} --host 0.0.0.0"]
