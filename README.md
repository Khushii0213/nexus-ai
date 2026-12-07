# NEXUS AI

[**Live demo on Vercel (Model Lab)**](https://nexus-ai-theta-mauve.vercel.app/) · Try the trained Nexus Mini model and view its training results.

A local-first assistant workspace with streaming chat, a document library, project-scoped conversations and a lab for training small causal Transformers. The download includes the built React application, an original robotics corpus, a trained PyTorch checkpoint and the measurements from that training run.

## Start on your Mac

**Use GPT or Claude on your Mac.** Double-click `Start Nexus.command` in this folder. The updated app opens at http://127.0.0.1:8012. In **Models → Connect GPT or Claude**, select the provider, enter an API key you are authorized to use and choose **Connect and use**. The suggested model ID can be changed to one available to your account. The connection check verifies model access. A generation request is made when you confirm sending a message. Each completed model reply displays the provider and model. Keys are held in server memory for this login for up to eight hours and are removed on disconnect, sign-out or server restart. API usage is billed by the provider.

Local chat is also available through the optional Ollama setup script.

For manual setup, use Python 3.12. The local profile uses SQLite. A fresh installation needs internet access to install Python packages. Running the starter model afterward works offline. No API key, PostgreSQL server or Node installation is needed for this profile.

```sh
cd nexus-ai
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
./scripts/run.sh
```

Open [the workspace](http://127.0.0.1:8000). A new browser gets a private guest workspace. Select **Ask a question** and send “What is machine learning?” Auto chat checks Ollama, Apple Intelligence and a configured local Hugging Face model. When none is available, the offline reference supports a short list of educational topics, examples, arithmetic and document extracts. Open **Model Lab → Playground** for the experimental checkpoint. Use the profile button to create a named account for repeat sign-in. A named account starts its own workspace. Guest data stays with the original guest session.

**Document demo.** Create a text file containing “The calibration target is 37 millimeters.” Open **Knowledge base**, upload the file and use its arrow button. Ask “What is the calibration target?” Open the numbered source to inspect the passage. The same flow supports text-bearing PDFs with page numbers.

**Training demo.** Open **Model Lab → Train model**, select the included corpus and start a run. The chart polls measured cross-entropy. When training completes, select its checkpoint in the playground. The included starter learned a small robotics sentence distribution. Use an instruction-tuned model for general questions and coding.

## Models and services

| Mode | Configuration | Behavior |
| --- | --- | --- |
| Nexus Mini and personal checkpoints | Included starter, or a completed Model Lab run | Local autoregressive text completion in the Model Lab playground. |
| Ollama | Set `OLLAMA_URL` and `OLLAMA_MODEL` | Discovers installed names via the tags API, streams chat via the chat API. Pull a model explicitly. |
| Hugging Face | Install `backend/requirements-ai.txt`, set `HF_MODEL_DIR` to a local compatible causal model and tokenizer | Local safetensors inference. Chat templates are used when available. |
| Compatible HTTPS service | Set `COMPAT_URL` to the API base including its version path, `COMPAT_MODEL` and optionally `COMPAT_KEY` | Verifies the configured model through its models endpoint, streams completions, asks before sharing a turn. |
| Search | Set `BRAVE_SEARCH_KEY` | Retrieves real sources. Optionally fetches public HTTPS pages when `FETCH_PAGES=1`. |
| Images and voice | `VISION_MODEL` selects an installed Ollama vision model. Local OCR uses optional Tesseract. | Image questions, OCR, browser speech recognition after consent and browser speech synthesis. |

For general-purpose local chat, install Ollama on the host, start its service and explicitly pull the configured model. For example, run `ollama pull qwen2.5:1.5b`. Then open **Models** and choose the available Ollama model. No model download runs automatically. The coding workflow produces suggestions and tests as text. Its generated code is never executed by the API.

## Architecture

React/TypeScript, Vite, Tailwind utilities, a local Radix-based button, Framer Motion, Lucide and Recharts power the UI. FastAPI handles cookie sessions and server-sent events. SQLAlchemy provides PostgreSQL and SQLite storage. User-owned services implement document ingestion, vector and lexical retrieval, bounded graph execution and checkpoint-backed inference. The full AI profile uses LangGraph, optional Sentence Transformers embeddings and FAISS. The dependency-light profile uses the same conditional graph nodes with an in-process runner and a deterministic lexical index.

A local checkpoint updates through actual PyTorch backpropagation in a separate training process. The playground opens completed personal checkpoints and the packaged starter. Database revision 1 is applied at startup. See the [architecture](docs/ARCHITECTURE.md), [project tree](docs/TREE.md), [API](docs/API.md) and [model report](docs/MODEL_TRAINING.md).

## Development and verification

Node 24.15 or later in the Node 24 line is recommended for the frontend toolchain. The Python API serves the prebuilt frontend. To edit the interface, run its development server in a second terminal with the API on port 8000.

```sh
cd frontend
npm ci --legacy-peer-deps
npm run dev
```

From the repository root with the Python environment activated, run the regression suites and reproduce starter training. The integrated DOM test starts the real Python API over an in-process test transport.

```sh
python -m pytest -q backend/tests
(cd frontend && NEXUS_TEST_PYTHON="$(command -v python)" npm test)
(cd frontend && npm run build)
./scripts/train.sh
```

The reproduction writes to `data/reproduced-starter/`. For the full browser suite, start the app against a disposable data directory, then run the following in another terminal.

```sh
cd frontend/e2e
npm install
npx playwright install chromium
npm test
```

## Deployment and operating limits

Compose provides PostgreSQL, the API and AI dependencies, the frontend and an Nginx reverse proxy. Optional profiles start Ollama and Redis. The current worker design uses one API process per data directory. Redis is an optional service for future shared jobs. See [deployment, backup and restore](docs/DEPLOYMENT.md), [security](docs/SECURITY.md), the [user guide](docs/USER_GUIDE.md) and the [verification matrix](docs/STATUS.md).

For a production rollout, the next checks are a live PostgreSQL migration and restore rehearsal, an end-to-end run with the chosen instruction and vision models, and browser/device testing of voice. Broader model evaluation requires a substantially more diverse corpus and an independently collected test set.

**Screenshot placeholder** — after starting a local instance, capture the chat welcome screen and the Model Lab loss chart. The distribution includes no fabricated screenshots or provider results.
