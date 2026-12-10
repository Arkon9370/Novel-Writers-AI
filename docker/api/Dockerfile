# syntax=docker/dockerfile:1
FROM python:3.12-slim

WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" UV_NO_DEV=1 UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv
RUN apt-get update     && apt-get install -y --no-install-recommends fonts-dejavu-core     && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock requirements.txt /app/
RUN uv sync --locked --no-install-project
COPY . /app

RUN useradd --create-home --uid 1000 appuser     && mkdir -p /data     && chown -R appuser:appuser /data
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=3     CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/ready', timeout=3)"]

CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
