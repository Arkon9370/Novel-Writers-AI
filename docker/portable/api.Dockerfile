FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e AS base

RUN apt-get -o Acquire::Languages=none update \
    && apt-get install -y --no-install-recommends ca-certificates fonts-dejavu-core libgomp1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

FROM ghcr.io/astral-sh/uv:0.13.12 AS uv

FROM base AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy
WORKDIR /app
RUN --mount=type=cache,id=novel-portable-uv,target=/root/.cache/uv,sharing=locked \
    uv python install 3.12.16 --no-bin
COPY pyproject.toml uv.lock requirements.txt ./
RUN --mount=type=cache,id=novel-portable-uv,target=/root/.cache/uv,sharing=locked \
    uv sync --locked --no-dev --no-install-project --python 3.12.16 --managed-python --no-python-downloads

FROM base AS runtime
ENV PATH=/opt/venv/bin:$PATH \
    NOVEL_DATA_DIR=/data \
    NOVEL_MODEL_CACHE=/data/models \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 1000 appuser && useradd --uid 1000 --gid 1000 --create-home appuser \
    && install -d -o appuser -g appuser /data
COPY --from=dependencies /opt/python /opt/python
COPY --from=dependencies /opt/venv /opt/venv
COPY alembic.ini config.yaml main.py ./
COPY agents/ agents/
COPY apps/__init__.py apps/worker.py apps/
COPY apps/api/ apps/api/
COPY config/ config/
COPY evaluation/*.py evaluation/
COPY exporters/ exporters/
COPY graph/ graph/
COPY ingestion/ ingestion/
COPY llm/ llm/
COPY mcp_servers/ mcp_servers/
COPY memory/ memory/
COPY migrations/ migrations/
COPY models/ models/
COPY utils/ utils/
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=3)"]
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
