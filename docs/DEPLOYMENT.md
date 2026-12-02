# Deployment and recovery

## Local

Use the README setup and launcher. SQLAlchemy creates the SQLite database in `data/nexus.db`. Set `NEXUS_DATA` to an absolute private directory to change its location. The shell launcher inherits exported variables. Compose reads `.env` automatically. When running locally, export only the settings used by that host. Use the loopback Ollama URL for a native Ollama installation.

For the extended graph, Hugging Face, FAISS and semantic embedding dependencies, install `python -m pip install -r backend/requirements-ai.txt`. No weights are downloaded by the application. Point `HF_MODEL_DIR` and `EMBEDDING_MODEL_DIR` at model directories you have installed. The compatible adapter expects an endpoint with model enumeration and streaming chat completions. Use HTTPS and a server-controlled URL.

## Compose

Choose a new, URL-safe PostgreSQL password. Keep it private. From the repository root:

```sh
cp .env.example .env
# Edit .env and set POSTGRES_PASSWORD to a random URL-safe value.
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

Open `http://127.0.0.1:8080`. The proxy is the only published service. The database and inference ports remain on the internal network. The first image build downloads the declared software dependencies, including a CPU PyTorch wheel. On architectures without a matching PyTorch CPU-index wheel, use the native installation profile. Tesseract is optional in the native profile. The backend image installs its English language model for OCR.

To add Ollama explicitly:

```sh
docker compose --profile ollama up -d ollama
docker compose exec ollama ollama pull qwen2.5:1.5b
```

For image questions, install a compatible vision model in the same service and set `VISION_MODEL` to its exact installed name. Mount existing Hugging Face or Sentence Transformers directories read-only under the paths configured inside the API container. Use `docker compose up -d backend` after an environment change. The optional Redis service can be started with `--profile redis`; the single-host training queue currently uses OS processes.

## Environment

| Variable | Purpose |
| --- | --- |
| DATABASE_URL | SQLAlchemy connection string. Compose populates a psycopg PostgreSQL URL. |
| NEXUS_DATA, NEXUS_PORT, PORT | Persistent storage directory, Compose proxy port, native launcher port. |
| POSTGRES_PASSWORD | Required Compose credential. Use URL-safe characters in this template. |
| ALLOW_GUEST, COOKIE_SECURE, TRUSTED_ORIGINS | Guest creation, HTTPS-only cookies, exact comma-separated additional origins for your deployment. |
| OLLAMA_URL, OLLAMA_MODEL, VISION_MODEL | Operator-selected inference service and installed model names. |
| COMPAT_URL, COMPAT_MODEL, COMPAT_KEY | Compatible HTTPS service, model and optional server key. |
| NEXUS_KEY_ENCRYPTION | Fernet key used for optional per-user provider keys. Back it up separately. |
| HF_MODEL_DIR, EMBEDDING_MODEL_DIR | Local model artifacts, mounted read-only when using containers. |
| BRAVE_SEARCH_KEY, FETCH_PAGES | Web search credentials and opt-in bounded public page reads. |

Generate a Fernet key in a private terminal using `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`. Put it into the deployment secret store. Keep a stable value across restarts.

## Database migrations

The single-worker API applies revision 1 during startup. To run it explicitly, use `python -m backend.app.store` or `docker compose run --rm backend python -m backend.app.store`. The migration transaction creates tables and records the revision. PostgreSQL serializes migration startup with an advisory lock. A newer unknown revision causes startup to stop. Back up before upgrading the schema.

## Backup and restore

Stop the backend before taking a coordinated database and file snapshot. Leave PostgreSQL running. These commands create a SQL dump and a tar archive of the checkpoint and upload volume in a private directory.

```sh
mkdir -p backups
chmod 700 backups
docker compose stop backend
docker compose exec -T db pg_dump -U nexus -Fc nexus > backups/nexus.dump
docker compose run --rm -T --no-deps backend tar -C /app/data -czf - . > backups/nexus-data.tgz
docker compose start backend
```

Restore into a **fresh Compose project and fresh volumes**. Set a different proxy port, use the backed-up encryption key, and keep the original deployment intact until recovery has been verified.

```sh
docker compose -p nexus-restore up -d db
docker compose -p nexus-restore exec -T db pg_restore -U nexus -d nexus --no-owner --exit-on-error < backups/nexus.dump
docker compose -p nexus-restore run --rm -T --no-deps backend tar -C /app/data -xzf - < backups/nexus-data.tgz
docker compose -p nexus-restore up -d
```

For SQLite, stop the native server and copy the entire data directory, including any associated SQLite journal files. Restore that directory into a new location, set `NEXUS_DATA` and start the app. Verify sign-in, retrieval and generation against the restored state.

## Hosting

Terminate HTTPS before the loopback proxy. Set `COOKIE_SECURE=1`, `ALLOW_GUEST=0` and the exact public HTTPS origin. Registration is open to anyone who can reach the endpoint. Put a private deployment behind an existing access gateway when registration must be restricted. Keep one API worker. Resource quotas, shared job leases, independently monitored backups and live integration checks are prerequisites for a wider multi-tenant rollout.
