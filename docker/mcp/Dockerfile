# syntax=docker/dockerfile:1
# Compose runs MCP servers as private stdio children of the worker.
# This image is available for an isolated streamable HTTP deployment.
FROM python:3.12-slim

WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" UV_NO_DEV=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock requirements.txt /app/
RUN uv sync --locked --no-install-project
COPY . /app

RUN useradd --create-home --uid 1000 appuser     && mkdir -p /data     && chown appuser:appuser /data
USER appuser

CMD ["python", "-m", "mcp_servers.knowledge_server.server"]
