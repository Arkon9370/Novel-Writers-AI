# Run Novel Writers AI with Docker

Use the portable Compose configuration to run the API, worker, and browser workspace on a machine with Docker. The default profile runs the deterministic demo on CPU with SQLite and requires no model weights or provider credentials.

The portable configuration is a Compose overlay with its own project and volume names, so it can run alongside the original configuration on different host ports. The API and worker share one backend image and use the existing shared-volume worker lock.

## Table of contents

1. [Prerequisites](#prerequisites)
2. [Build and start the CPU demo](#build-and-start-the-cpu-demo)
3. [Configuration](#configuration)
4. [Data, model weights, and datasets](#data-model-weights-and-datasets)
5. [Optional Ollama](#optional-ollama)
6. [Stop, restart, and view logs](#stop-restart-and-view-logs)
7. [Image sizes](#image-sizes)
8. [Troubleshooting](#troubleshooting)
9. [Related documents](#related-documents)

## Prerequisites

- Install Docker Engine with the Compose plugin or Docker Desktop with Compose. On Windows with WSL 2, run the commands in the Linux distribution with access to the Docker engine.
- Verify access with `docker version` and `docker compose version`.
- Obtain a copy of the repository and open a shell at its root. Run the commands below from that directory. The examples use a POSIX-compatible shell such as Bash or Zsh.
- Allow disk space for the built images, build cache, and the application volume. See [Image sizes](#image-sizes) for download estimates.

The CPU setup was tested on Ubuntu 26.04 under WSL 2 on Linux x86-64, with Docker Engine 29.10.1 and Compose 5.8.1. The optional GPU configuration was checked with `docker compose config`.

## Build and start the CPU demo

1. Define a shortcut in your shell. Compose resolves build paths from the first file, so keep the files in this order.

   ```bash
   compose_portable() {
     docker compose -f docker-compose.yml -f docker/portable/compose.yaml "$@"
   }
   ```

2. Build the API and frontend images. The worker uses the API image. Set demo mode and disable web research for this shell session's Compose commands.

   ```bash
   export NOVEL_LLM_MODE=demo NOVEL_WEB_RESEARCH=0 DATABASE_URL= REDIS_URL=
   compose_portable --profile demo build api frontend
   compose_portable --profile demo up -d --no-build --pull never --wait
   ```

3. Open `http://localhost:3000` and check the services. The API listens on `http://localhost:8000` by default. Both ports bind to the host loopback interface. The browser uses the frontend's `/api` proxy.

   ```bash
   compose_portable --profile demo ps
   curl --fail http://localhost:3000/api/ready
   ```

   Compose starts the worker and frontend after the API is healthy. The worker health check reads its heartbeat from the shared volume. The frontend health check calls the API through the same proxy that the browser uses.

## Configuration

Use shell environment variables or create a separate `.env.portable` from [the portable example](docker/portable/.env.example). When you use that file, pass `--env-file .env.portable` before the Compose subcommand each time. Shell variables take precedence, so clear any earlier `export` values you want the file to control. Keep credentials in your local deployment environment.

| Variable | Default | Purpose |
|---|---|---|
| `NOVEL_LLM_MODE` | `demo` | Execution mode. Set `local` for Ollama. The GPU overlay sets `local` for both backend services. |
| `NOVEL_WEB_RESEARCH` | `0` | Enables web research when set to `1`. |
| `API_PORT` | `8000` | Host loopback port for the API. |
| `FRONTEND_PORT` | `3000` | Host loopback port for the browser workspace. |
| `NOVEL_APP_VOLUME` | `<project>_application_data` | Docker volume mounted at `/data` by the API and worker. The default Compose project is `novel-writers-portable`. |
| `NOVEL_OLLAMA_VOLUME` | `<project>_ollama_models` | Docker volume mounted at `/models` by the optional Ollama service. |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Ollama endpoint when using the host service. The GPU overlay sets `http://ollama:11434`. |
| `OLLAMA_MODEL` | Empty | Model identifier override, matching a model installed on the chosen Ollama service. |
| `NOVEL_AUTH_SECRET` | Empty | Workspace authentication secret for shared deployments. |
| `DATABASE_URL` | Empty | Database connection URL. The demo uses SQLite in `/data`. |
| `REDIS_URL` | Empty | Redis connection URL. The production overlay uses `redis://redis:6379/0` by default. |
| `NOVEL_POSTGRES_PASSWORD` | Empty | Password for the Compose PostgreSQL service when using a profile that starts it. |

Compose sets `NOVEL_DATA_DIR=/data` and `NOVEL_WORKER_MODE=external` for the two backend services. See [the root environment example](.env.example) and [deployment guide](docs/DEPLOYMENT.md) for provider, MCP, and production configuration.

## Data, model weights, and datasets

The API and worker share `/data` for SQLite, checkpoints, references, the vector index, and Story Bible state. Both run as UID and GID `1000`. Reuse the same Compose project and volume name to reopen that workspace. Back up the application volume with the services stopped, and use a backup copy when moving an existing workspace to Docker.

To place the workspace on a specific disk, prepare an empty, writable directory on the Docker host, replace `/absolute/path` below, and set the volume name before starting Compose. The Docker engine must be able to access that path, and UID and GID `1000` must be able to write to it. The same approach applies to `NOVEL_OLLAMA_VOLUME` if you need to choose the disk for containerized Ollama models.

```bash
docker volume create --driver local \
  --opt type=none --opt o=bind --opt device=/absolute/path \
  novel-portable-workspace
export NOVEL_APP_VOLUME=novel-portable-workspace
```

Keep models in the Ollama installation that serves them. The GPU overlay stores its models in `/models`, separate from `/data`. Browser downloads go to the browser's configured download directory. For optional benchmark runs, mount the repository's datasets read-only and write reports to the persistent application volume.

```bash
compose_portable --profile demo run --rm \
  --volume "$PWD/evaluation/datasets:/app/evaluation/datasets:ro" \
  --env NOVEL_EVAL_DIR=/data/evaluation \
  worker python main.py benchmark
```

## Optional Ollama

### Use an existing Ollama service

Set the local mode and model identifier, then select the `local` profile. With the default host address, Ollama must be reachable from the Docker bridge. On Linux, a listener bound only to the host loopback usually needs a different bind address. Limit access to the Docker host or network used for this deployment.

```bash
export NOVEL_LLM_MODE=local
export OLLAMA_MODEL=qwen2.5:1.5b
export OLLAMA_BASE_URL=http://host.docker.internal:11434
compose_portable --profile local up -d --no-build --pull never --wait
```

### Run Ollama with an NVIDIA GPU

Install a compatible NVIDIA driver and NVIDIA Container Toolkit for the Docker engine. The GPU overlay gives one GPU to Ollama. The API, worker, and frontend continue to use the CPU images. Start this configuration only after allowing for the Ollama image and a separate model download.

```bash
export OLLAMA_MODEL=qwen2.5:1.5b
compose_portable -f docker/portable/compose.gpu.yaml --profile local up -d --no-build --wait
compose_portable -f docker/portable/compose.gpu.yaml --profile local exec ollama ollama list
```

If the model is absent, check its download size first. Use the same model ID in `OLLAMA_MODEL` and the following command. After a live generation, `ollama ps` reports where Ollama loaded the model.

```bash
compose_portable -f docker/portable/compose.gpu.yaml --profile local exec ollama ollama pull qwen2.5:1.5b
compose_portable -f docker/portable/compose.gpu.yaml --profile local exec ollama ollama ps
```

## Stop, restart, and view logs

Use the profile, Compose file list, and project name you used to start the services. `stop` retains the containers and volumes, and `start` resumes them.

```bash
compose_portable --profile demo logs --tail=100 api worker frontend
compose_portable --profile demo stop
compose_portable --profile demo start --wait
```

## Image sizes

The CPU build pins Debian Bookworm slim and Node 22.22.1 Bookworm slim by digest. The build stages use Python 3.12.16, uv 0.13.12, npm 9.2.0, and the repository lockfiles. The runtime images contain the code and production dependencies. Datasets, database files, outputs, model weights, and secrets stay outside the images.

On Linux x86-64, the base downloads are approximately 27 MiB for Debian, 76 MiB for Node, and 19 MiB for the uv build stage. Budget approximately 470–530 MB for a cold CPU build including dependencies. The test build reused existing package archives. The optional Ollama image is approximately 3.24 GiB compressed on Linux x86-64, with weights downloaded separately.

Docker reported the following sizes for the CPU build. Build cache and persistent workspace data require additional disk space.

| Image | Docker disk usage | Compressed content |
|---|---:|---:|
| `novel-writers-portable-backend:local` | 1.02 GB | 227 MB |
| `novel-writers-portable-frontend:local` | 1.02 GB | 235 MB |

To check local image sizes after building, run the following commands.

```bash
docker image ls novel-writers-portable-backend
docker image ls novel-writers-portable-frontend
```

## Troubleshooting

| Symptom | Check |
|---|---|
| Docker cannot bind a port | Set `API_PORT` or `FRONTEND_PORT` to a free host port and rerun `up` with the same project. |
| The frontend stays unhealthy | Check `compose_portable --profile demo ps` and the API logs. Compare `/ready` on the API port with `/api/ready` on the frontend port. |
| The job stays queued or the worker is unhealthy | Read worker logs and confirm it shares the API's `/data` volume and can write there. Run one worker per workspace volume. |
| The workspace appears empty after restart | Check the Compose project name and `NOVEL_APP_VOLUME` against the earlier deployment. |
| Ollama models are missing | Check `OLLAMA_BASE_URL`, verify the configured model is installed on that service, and inspect the Ollama model volume if using the GPU overlay. |
| Docker reports an NVIDIA device error | Check GPU access from Docker and verify that the GPU overlay is applied after the other Compose files. The demo profile needs no GPU. |
| A build fails downloading packages | Check registry access and disk space. Rerun with the same builder to reuse successful cached steps. |

## Related documents

- [Project README](README.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Browser workspace guide](docs/USER_GUIDE.md)
