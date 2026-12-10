# Deployment

## Offline and local AI

Run `docker compose --profile demo up --build -d` for SQLite, an API, one worker and a frontend. Chroma and the Story Bible share the application volume. MCP tools run privately over stdio. API port 8000 and browser port 3000 bind to loopback.

For the local profile, set `NOVEL_LLM_MODE=local`, an installed `OLLAMA_MODEL`, and a reachable `OLLAMA_BASE_URL` in `.env`, then run `docker compose --profile local up --build -d`. The container default is `http://host.docker.internal:11434`. Check host reachability and resource limits with your WSL network configuration.

## Production-oriented setup

Use a dedicated Compose project name and storage volume when changing environment modes. Set `NOVEL_AUTH_SECRET`, `NOVEL_POSTGRES_PASSWORD` and `DATABASE_URL` in a protected `.env`. The database URL should target service `postgres` and contain the URL-encoded password. Set the selected provider mode, model and credentials. Set `NOVEL_MAX_MODEL_REQUESTS` and `NOVEL_MAX_MODEL_TOKENS` to suitable job budgets.

```bash
docker compose -p novel-production -f docker-compose.yml -f docker/compose.production.yml --profile production config --quiet
docker compose -p novel-production -f docker-compose.yml -f docker/compose.production.yml --profile production up --build -d
docker compose -p novel-production -f docker-compose.yml -f docker/compose.production.yml --profile production ps
```

The `cloud` profile can use the same overlay with a configured hosted model. PostgreSQL and Redis have no host port mappings. Expose the frontend through a trusted HTTPS reverse proxy to `127.0.0.1:3000`. Forward the authorization header, disable proxy buffering for SSE, set a request-body limit around the supported 10 MiB upload envelope, and rate limit generation and upload routes.

Provision owner tokens using `novelwriter token USER_EMAIL` from a trusted machine with the database and authentication environment configured, or run `python main.py token USER_EMAIL` inside the API container. The token command prints a 24-hour bearer credential. Deliver it through a private channel.

## Storage and recovery

Pause generation and stop API and worker writes before taking a filesystem snapshot of the application volume. For PostgreSQL use `pg_dump --format=custom` and keep the dump with the volume backup, the matching application version and the configuration. Restore into a fresh isolated environment, restore the application volume, then apply Alembic migrations and verify API readiness plus a manuscript export. Encrypt backups and test restoration before public deployment.

`docker compose logs` exposes container logs. Configure the host log driver for retention and rotation. Restarting the worker on the same volume resumes unfinished SQL jobs. `docker compose down` preserves named volumes. Adding `--volumes` permanently removes those volumes and their project data.

Docker configuration validation is recorded in [TEST_REPORT.md](TEST_REPORT.md). Hosted HTTPS and recovery drills require deployment infrastructure.
