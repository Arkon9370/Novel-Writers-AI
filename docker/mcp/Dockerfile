# syntax=docker/dockerfile:1
# Single image for all four MCP servers -- the code is identical, only
# the module invoked at runtime differs (see docker-compose.yml's
# `command:` override per service). Avoids maintaining four near-
# identical Dockerfiles for four thin FastMCP-style entry points.
FROM python:3.12-slim AS base

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq-dev gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /app/output /app/vector_store /app/story_bible \
    && chown -R appuser:appuser /app
USER appuser

# Default to the knowledge server; docker-compose.yml overrides `command:`
# for the other three services using this same image.
CMD ["python", "-m", "mcp_servers.knowledge_server.server"]
