# Architecture

The browser talks to a single origin. In the local profile FastAPI also serves the bundled static application. With Compose, Nginx serves the same origin and routes API traffic to FastAPI while frontend traffic goes to a separate static server.

| Component | Responsibility | Durable state |
| --- | --- | --- |
| React workspace | Navigation, projects, streaming text, sources, accessible labeled forms, model selection, voice and training controls | Server preferences, session cookie |
| API boundary | Pydantic validation, same-origin mutation header, cookie authentication, rate limits, ownership checks, audit events | Versioned relational schema |
| Graph | Conditional routing, tool results, critique, verification, synthesis | Per-conversation run and event rows with wall-clock timings |
| Provider adapters | Availability, model metadata, streaming and direct generation, embeddings via the configured embedding service | Installation settings in environment, encrypted per-user compatible key if enabled |
| Document service | Isolated parser subprocess, normalized passages, per-project retrieval, re-indexing | Metadata, extracted chunks, embeddings, numeric summaries |
| Trainer | Split validation, vocabulary, optimization, evaluation and resumption | Per-run corpus, optimizer/model checkpoints, tokenizer and metrics JSON |

## Turn lifecycle

A turn first validates the active session, conversation, project, document IDs, image ownership and provider. The router selects conversation, document, data, code, research or vision work. Research calls the search node. A critic checks evidence availability. For source-based or code tasks using an instruction model, it also reviews a model-generated draft. Verification checks source ownership, web reference shape and draft citation numbering. Synthesis streams the response. Local sources are numbered from retrieval metadata. The code agent proposes changes without executing code. The loop-free graph has a LangGraph recursion bound of ten.

A run records short operational events. Drafts, internal review text, keys, requests and raw memory contents stay out of the activity log. Final response metadata carries source snapshots and the recalled notes used for the turn. Edited prompts and regenerated answers append a new turn to preserve history. On client cancellation the API saves received partial text when available and marks the run cancelled. A process restart marks unfinished runs interrupted.

## Data and isolation

Users, sessions, projects, conversations, messages, feedback, preferences, memories, documents, document chunks, agent runs, agent events, training runs and revision records live in the database. Sources, vectors and run settings use typed JSON columns. The checkpoint, tokenizer and evaluation history live together in a run directory. Each personal run resolves through an owner-filtered database record. The public starter is read-only.

Each document belongs to a user and a project or personal workspace. The retrieval query restricts both before scoring. Text can be searched by word overlap with inverse-frequency weights and normalized vector similarity. With a configured local embedding directory it uses a Sentence Transformer. The offline profile uses feature hashing. If installed, FAISS scores the candidate vectors in memory. The database remains the persistent vector store. Re-index documents after changing embedding models. XLSX page numbers correspond to sheet order, and DOCX text uses a logical page 1.

Recent turns and a bounded digest of earlier requests are assembled for instruction models. Persistent preference memories require explicit creation, expire and can be disabled or deleted. Model Lab text completion uses the supplied prefix. It cannot follow chat history or personal preferences reliably.

## Operational boundaries

Inference and validation run on CPU by default. Training can use an available CUDA or MPS device via its configuration. A global training slot prevents competing local optimizers. Up to four inference requests run concurrently. Run the server with a single worker. Horizontal scaling would require distributed leases, external job supervision, persistent cancellation signals and an indexed vector service.
