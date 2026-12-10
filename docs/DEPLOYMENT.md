# Deployment

Use this guide to choose a local or production-oriented deployment profile, configure its services, and preserve its data.

## Table of contents

1. [Offline demo](#offline-demo)
2. [Local Ollama](#local-ollama)
3. [Configuration and precedence](#configuration-and-precedence)
4. [Production-oriented setup](#production-oriented-setup)
5. [Storage and recovery](#storage-and-recovery)
6. [Verification scope](#verification-scope)
7. [Related documents](#related-documents)

## Offline demo

The `demo` profile starts the API, one external worker, and the frontend. It uses SQLite and stdio MCP tools. The frontend and API publish loopback ports. Chroma, the Story Bible, and checkpoints use the shared application volume.

```bash
docker compose --profile demo up --build -d
docker compose --profile demo ps
docker compose --profile demo logs
docker compose --profile demo down
```

For a non-container demo, the [README](../README.md#running-the-application) starts the API with its embedded worker.

## Local Ollama

Install the model on a reachable Ollama service. Set `NOVEL_LLM_MODE=local`, the model ID in `OLLAMA_MODEL`, and the reachable address in `OLLAMA_BASE_URL`. Use the Compose `local` profile to start the services.

```bash
docker compose --profile local up --build -d
```

The base Compose worker defaults to the host gateway for Ollama. Check which host address is reachable from the worker, especially with WSL or Docker Desktop. For non-container development, Ollama defaults to loopback. [Ollama](https://ollama.com)

## Configuration and precedence

| Layer | Effect |
| --- | --- |
| `config.yaml` or `NOVEL_CONFIG` | Supplies server routes and application defaults. |
| Process environment and `.env` | Select deployment mode, storage, credentials, and infrastructure. Process values take precedence over values loaded from `.env`. |
| Workspace settings | Apply to the current owner or local profile. For API jobs, explicit workspace provider selections override server mode, while **Server default** follows the deployment. Each job takes a snapshot when queued. |
| Hybrid routing | A workspace hybrid selection supplies role-specific provider and optional model choices. Server-configured hybrid mode reads `llm.providers` and `llm.routing`. Each active route needs a real provider. |

See the [environment reference](../README.md#configuration) for names and defaults.

## Production-oriented setup

1. Choose a separate Compose project name and volume. In a protected environment file, set `NOVEL_AUTH_SECRET`, `NOVEL_POSTGRES_PASSWORD`, and `DATABASE_URL`. Use the Compose PostgreSQL service hostname and URL-encode the password in the DSN. Choose the model provider and configure its required values. Set appropriate request and token limits.
2. Validate the configuration before starting containers.

   ```bash
   docker compose -p novel-production -f docker-compose.yml -f docker/compose.production.yml \
     --profile production config --quiet
   docker compose -p novel-production -f docker-compose.yml -f docker/compose.production.yml \
     --profile production up --build -d
   docker compose -p novel-production -f docker-compose.yml -f docker/compose.production.yml \
     --profile production ps
   ```

3. For shared access, place the frontend behind a trusted HTTPS reverse proxy. Forward authorization, allow streaming without buffering, and set request size and rate controls for upload and generation routes. PostgreSQL and Redis stay on the private container network.
4. Provision owner credentials from a trusted machine with access to the configured database and signing secret. The token command returns a 24-hour credential. Share it privately.

   ```bash
   uv run --locked novelwriter token USER_EMAIL
   ```

The `cloud` profile can use the production overlay with an authorized hosted provider. Hosted deployment and live cloud validation are **To be confirmed**.

## Storage and recovery

1. Pause generation and stop API and worker writes before taking a filesystem snapshot of application data.
2. Save the application volume, the matching application version, and protected configuration. If using PostgreSQL, also make a `pg_dump --format=custom` archive. Encrypt backups according to the deployment's retention policy.
3. Restore into an isolated environment, apply migrations, confirm readiness, and verify a manuscript export before making it available.

Restarting the worker on the same volume can resume unfinished jobs. `docker compose down` preserves named volumes. Adding `--volumes` removes those volumes and their data.

## Verification scope

Demo and production Compose configurations passed parsing in the audit. A fresh image build, hosted HTTPS validation, and a restore drill remain **To be confirmed**. Native macOS and Windows Docker Desktop installation were also outside the tested environment. [Test and deployment report](TEST_REPORT.md)

## Related documents

- [README and setup](../README.md)
- [Database and recovery](DATABASE.md)
- [Security and privacy](SECURITY.md)
- [Troubleshooting](TROUBLESHOOTING.md)
