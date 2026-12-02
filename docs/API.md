# API

The local API is available under `/api/v1`. Open `/docs` for the offline endpoint index and `/openapi.json` for machine-readable request schemas. Write requests require `X-Nexus-Client: workspace`. Browsers also send the HTTP-only session cookie. All user data routes enforce ownership.

| Endpoints | Operation |
| --- | --- |
| `POST /auth/register`, `/auth/login`, `/auth/guest`, `/auth/logout`; `GET /users/me` | Account lifecycle |
| `GET/POST /projects`, `GET/POST /conversations`, `GET/DELETE /conversations/{id}` | Project and chat history, with title search and offset/limit for chat lists |
| `POST /chat`, `POST /code`, `POST /chat/{message}/feedback` | Streaming chat, explicit code workflow, response feedback |
| `GET /models`, `GET /agents`, `GET /health` | Provider availability, owned traces, live database check and runtime capabilities |
| `GET/PUT /settings`, `PUT /settings/key`, `GET/POST /memory`, `DELETE /memory/{id}` | Preferences, write-only encrypted key and expiring notes |
| `GET/POST /documents`, `GET /documents/{id}/chunks`, `POST /documents/{id}/reindex`, `DELETE /documents/{id}`, `POST /rag/search` | Multipart ingestion and scoped retrieval |
| `POST /vision/images`, `DELETE /vision/images/{id}`, `GET /voice`, `POST /search` | Image staging, deletion, voice capabilities and configured search |
| `GET/POST /training`, `POST /training/{id}/cancel`, `POST /training/{id}/resume`, `GET /training/{id}/checkpoint` | Training job lifecycle |
| `GET /evaluation/{id}`, `POST /evaluation/generate` | Measured results and custom sampling |

## Send a turn

Create a conversation with `POST /conversations` and JSON `{}`. Send its returned identifier in `POST /chat`.

```json
{"conversation":"<returned-id>","prompt":"What is machine learning?","model":"auto","mode":"auto"}
```

The response uses `text/event-stream`. Each data frame contains JSON with a `type` and `data`. Activity frames describe bounded tool work, sources carry the verified source list, token frames append response text, done returns the stored message and run IDs, and error reports an incomplete response. Abort the HTTP request to stop. A server error may arrive in a frame after the HTTP status has already been sent.

Explicit remote inference requires `remote_consent: true`. Optional `docs`, `images`, `rag` and `web` fields select evidence. Use `GET /models` for valid model IDs. A document result includes the stored passage, document ID, filename, page or sheet and chunk number. Source snapshots from prior answers persist until their conversation is deleted.

## Train

```json
{"name":"Bench trial","steps":100,"width":48,"batch":16,"context":48,"seed":42,"device":"cpu","patience":0}
```

An optional `corpus` field replaces the included sample text. A successful create returns HTTP 202 with the run ID. Poll `GET /evaluation/{id}` until completed, cancelled, interrupted or failed. Resume requires an existing atomic checkpoint. The generation API accepts temperature, top-k, top-p, repetition penalty and maximum output length. All have bounded input validation.
