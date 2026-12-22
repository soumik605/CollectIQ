# CollectIQ

An API documentation and error-debugging copilot. Users import a Postman Collection v2.1 JSON file,
then browse, search, chat with, edit, generate code for and run its requests.

**Status:** Milestones 1 and 2 are done: import with validation, the collection explorer, the
request detail view, and version grouping with a temporary archive. From Milestone 3, chat about
one selected request works (RAG over that request, its folders and its collection). Search,
collection-wide chat, editing and execution are not built yet. See the full plan in
[docs/project-plan.pdf](docs/project-plan.pdf).

**New to the project?** Start with the beginner guides in [GUIDES.md](GUIDES.md): plain-language
requirements, setup on Windows and macOS, the folder structure, how a request travels, the database
and the Python models.

| Service | Stack | Port |
| --- | --- | --- |
| `frontend/` | Angular 22 (standalone, zoneless), TypeScript 6.0, SCSS | 4200 |
| `backend/` | Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic | 8000 |
| `runner/` | Node.js, TypeScript 6.0, Fastify. Will run Newman from Milestone 7 | 4000 |
| Database | PostgreSQL (local install) | 5432 |

## Prerequisites

- [uv](https://docs.astral.sh/uv/) 0.13 or newer. It installs Python 3.13 for the backend on its own.
- Node.js 22.22+, 24.15+ or 26+, with npm.
- PostgreSQL 16 or newer, running locally. Tested with 17.
- The [pgvector](https://github.com/pgvector/pgvector) extension, installed for your PostgreSQL
  version: the migrations need it. Homebrew's `pgvector` bottle only fits Homebrew's newest
  PostgreSQL; for `postgresql@17`, build it from source. See
  [02-setup-and-run.md](02-setup-and-run.md#pgvector-the-vector-search-extension).
- `make` and `bash` (included on macOS and Linux).

Everything runs directly on your machine. There is no Docker setup.

## Setup

```bash
git clone <repo-url> CollectIQ && cd CollectIQ
cp .env.example .env        # then set DATABASE_URL and TEST_DATABASE_URL for your PostgreSQL
make install                # backend, runner and frontend dependencies + the pre-commit hook
make db-setup               # creates both databases and runs the migrations
make dev                    # starts all three services; Ctrl+C stops them
```

Then open http://localhost:4200 to import a collection, by uploading the exported file or pasting
its JSON. The status page shows live health for the backend, database and runner. The API docs are at http://localhost:8000/api/v1/docs.

With Homebrew PostgreSQL your macOS user name usually works without a password:
`DATABASE_URL=postgresql+asyncpg://<your-user>@localhost:5432/collectiq`.

## Commands

| Command | What it does |
| --- | --- |
| `make install` | Install all dependencies and the git pre-commit hook |
| `make db-setup` | Create the app and test databases if missing, then run migrations |
| `make migrate` | Apply database migrations |
| `make dev` | Start backend, runner and frontend with live reload |
| `make lint` | All linters, format checks and type checks (Ruff, mypy, ESLint, Prettier, tsc) |
| `make test` | All test suites (pytest, Vitest). Backend tests need PostgreSQL |
| `make format` | Auto-format and auto-fix all code |

Each service also runs on its own, for example `cd runner && npm run dev` or
`cd backend && uv run uvicorn --factory app.main:create_app --reload`.

New migration: `cd backend && uv run alembic revision --autogenerate -m "describe the change"`,
then read the generated file before committing it.

## Project structure

```
backend/
  app/
    api/            deps.py (shared dependencies, incl. get_current_user) and v1/ routes
    core/           config, logging, errors, request IDs, middleware
    db/             declarative base and async session factory
    models/         SQLAlchemy models
    schemas/        Pydantic request and response models
    services/       business logic, called by routes
    repositories/   database queries, called by services
    clients/        HTTP clients for other services (the runner)
  alembic/          migrations
  scripts/          developer scripts (create_databases)
  tests/            unit/, api/ and integration/ (real PostgreSQL)
frontend/src/app/
  core/             app-wide services: API config, error mapping, health, users
  shared/           reusable UI: loading indicator, error message
  layout/           shell, sidebar
  features/         one folder per feature, lazy-loaded (status/)
runner/
  src/              config, logger, app, server, routes/, services/
  test/
docs/               project plan
scripts/dev.sh      starts all services for development
```

## Health checks

| Endpoint | Meaning |
| --- | --- |
| `GET :8000/api/v1/health/live` | The backend process is running |
| `GET :8000/api/v1/health/ready` | PostgreSQL answers (200, or 503 if not). Also reports whether the runner is reachable, without failing on it |
| `GET :4000/health/live` | The runner process is running |

## Collection import

| Endpoint | Body |
| --- | --- |
| `POST :8000/api/v1/collections/import/file` | `multipart/form-data` with a `.json` file in the `file` field |
| `POST :8000/api/v1/collections/import/text` | JSON `{"content": "<the collection JSON as a string>"}` |

Both return `201` with the stored collection's name, description, request and folder counts, and
any warnings (for example, an empty collection). Only Postman Collection v2.1 is accepted: the
document is checked against the official v2.1.0 schema, and other formats (v1, v2.0, environments,
OpenAPI) are rejected with a message that says what to do instead. Errors use the standard format
below, with `details` locating the problem, such as `line 3, column 16` or `item[0].request`.
A rejected import writes nothing.

## Browsing collections

| Endpoint | Returns |
| --- | --- |
| `GET :8000/api/v1/collections` | The user's collections, newest first, with request and folder counts |
| `GET :8000/api/v1/collections/{id}` | One collection's summary |
| `GET :8000/api/v1/collections/{id}/items` | Every folder and every request that is not archived, as a flat list (`parent_id`, `position`, `name`, `method`, `path`, `version`); the client builds the tree |
| `GET :8000/api/v1/collections/{id}/archived` | Archived requests, most recently archived first |
| `GET :8000/api/v1/collections/{id}/requests/{request_id}` | One request in full: URL parts, headers, body, saved examples, and what it inherits: the auth in effect and where it is set, scripts in run order, and the collection and folder variables in scope |

The explorer builds the tree, filters and sorts in the browser and renders only the visible rows
(Angular CDK virtual scroll), so a collection with tens of thousands of requests stays responsive.
For reference, 43,000 requests make an 8 MB items response; compress responses at the reverse
proxy when deploying.

Selecting a request opens its detail view, with tabs for Params, Headers, Body, Auth, Scripts,
Examples and Variables. Every value comes from the stored collection:

- `{{variable}}` placeholders are highlighted; hovering one shows its value and whether it is set
  by the collection or a folder, or is left to an environment or script.
- The Auth tab says whether auth is set on the request or inherited from a folder or the collection.
- Required and Optional are shown only when a description starts with "Required" or "Optional"
  (for example `(Required) Order status`); they are never guessed.
- Values with secret-looking keys (password, token, API key and so on) are masked until shown.
- Headers and bodies have a structured view (tables, formatted JSON) and the raw text.

## Versions and archive

Each request gets an API version from explicit evidence only, checked in this order:

1. a URL path segment such as `/v2/`;
2. the request's name, such as "Get exchange rates V3" or "Get a balance (v1)";
3. the name of the nearest folder that has one, such as "v1 (deprecated)".

Otherwise the version is unknown. The collection's own `info.version` is never used. The detail view
says which rule applied, and users can correct the version or mark it unknown; detection never
overrides a correction. The explorer filters by version while keeping the folder hierarchy.

| Endpoint | Does |
| --- | --- |
| `PUT .../requests/{request_id}/version` | Sets the version: `{"version": "v2"}`, or `{"version": null}` for unknown. "V2" and "2" are stored as "v2" |
| `DELETE .../requests/{request_id}/version` | Goes back to the detected version |
| `POST .../requests/{request_id}/archive` | Hides the request from browsing and search. Its JSON is not changed |
| `POST .../requests/{request_id}/restore` | Brings it back |

Collections imported before versions existed, or after the rules in `app/postman/versions.py`
change, need detection run again. Versions that users set are kept:

```sh
cd backend && uv run python -m app.commands.detect_versions
```

## Chat about one request

The full walkthrough is in [07-chat-feature.md](07-chat-feature.md).

The chat button on a request opens a side panel. Questions are answered by Gemini from that
request's documents only, plus its folders and collection; other requests are never sent.

1. **Documents.** `app/rag/documents.py` turns the request into a primary document (method, URL,
   description, parameters, headers, body, resolved auth, scripts and examples in short form)
   and detail documents for long parts. Folders and the collection get their own documents.
   Every value is passed through `app/rag/redaction.py` first: secret-looking names and values,
   tokens, keys and passwords become `[redacted]`; `{{variables}}` are kept.
2. **Indexing.** On the first question, and again only when the request, its folders, its
   collection or its version change (a hash per source), the documents are embedded locally
   with Sentence Transformers and stored in `knowledge_documents` (pgvector). No Gemini quota is
   used for indexing.
3. **Answering.** The primary, folder and collection documents, plus the detail documents
   closest to the question, fill a context of at most 12,000 characters. Recent history is
   added within its own budget. The question and history are redacted too. Gemini is told to
   use only the context, to start general advice with "General suggestion:", and to say when
   the collection does not document something.
4. **Streaming.** The answer streams as Server-Sent Events. If the main model is rate-limited
   or unavailable before any text was sent, the fallback model answers. Both messages are saved
   only once the answer is complete, so a failed answer can simply be asked again.

| Endpoint | Does |
| --- | --- |
| `GET .../requests/{request_id}/chat` | The saved conversation, oldest message first |
| `POST .../requests/{request_id}/chat` | Asks `{"message": "..."}`. Streams `token` events (`{"text"}`), then `done` (`{"question", "answer"}`) or `error` (the usual error JSON) |
| `DELETE .../requests/{request_id}/chat` | Deletes the conversation |

Errors before the answer starts are ordinary JSON errors: 404 for an unknown request, 503
`chat_not_configured` without `GEMINI_API_KEY`, 503 `embedding_unavailable` when the embedding
model cannot load. During the stream, `rate_limited` and `model_error` arrive as `error` events.

## How a collection is stored

| Where | What |
| --- | --- |
| `collections.original_json` | The document exactly as imported. A database trigger rejects any change to it |
| `collections.raw` | The collection's own JSON (info, auth, variables, scripts) without its items |
| `collection_items` | One row per folder or request: parent, position among siblings, Postman ID, source path such as `item[0].item[2]`, and `raw`, the item's own JSON without its children |

`raw` is the source of truth for the current, editable collection; together the rows rebuild the
full document (`assemble_collection` in `app/postman/parser.py`). Columns such as `method`,
`path` and `url` are copies kept for exact filters. Auth is stored where it is set, so a request
without its own auth still inherits from its folder or the collection (`resolve_auth`).
`app/postman/parser.py` reads every field (URL, query and path variables, headers, body modes,
auth, scripts, variables, saved examples) into the Pydantic models in `app/postman/models.py`.

Uploads and pasted text are limited to `MAX_UPLOAD_SIZE_MB` (413 `content_too_large`). Request
bodies are capped at twice that, which leaves room for pasted JSON escaped inside a JSON body.

## Logging and errors

Both the backend and the runner write one JSON object per line to stdout, with `timestamp`,
`level`, `event` and `request_id`. The backend accepts an `X-Request-ID` header, or creates one,
returns it in the response and forwards it to the runner, so you can grep one ID across both
services. Values under keys such as `password`, `token`, `api_key`, `authorization` and `secret`
are replaced with `[REDACTED]`.

Every error response has the same shape:

```json
{ "error": { "code": "validation_error", "message": "...", "details": [], "request_id": "..." } }
```

## Environment variables

All services read the root `.env` file. Real environment variables take precedence.

| Variable | Used by | Default | Description |
| --- | --- | --- | --- |
| `APP_ENV` | backend | `development` | `development`, `test` or `production` |
| `LOG_LEVEL` | backend | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `DATABASE_URL` | backend | required | `postgresql+asyncpg://USER:PASSWORD@HOST:PORT/DB` |
| `TEST_DATABASE_URL` | backend tests | none | Separate database, **wiped on every test run** |
| `DB_CONNECT_TIMEOUT_SECONDS` | backend | `5` | PostgreSQL connection timeout |
| `CORS_ORIGINS` | backend | none | Comma-separated browser origins allowed to call the API |
| `RUNNER_URL` | backend | `http://localhost:4000` | Where the backend reaches the runner |
| `RUNNER_TIMEOUT_SECONDS` | backend | `2` | Timeout for calls to the runner |
| `MAX_UPLOAD_SIZE_MB` | backend | `50` | Largest collection accepted by import, uploaded or pasted. The frontend's `maxUploadSizeMb` in `src/environments/` should match |
| `GEMINI_API_KEY` | backend | blank | Needed for chat. The app starts without it; chat then says it is not set up |
| `GEMINI_MODEL` | backend | `gemini-3.8-flash` | Main Gemini model |
| `GEMINI_FALLBACK_MODEL` | backend | `gemini-3.5-flash-lite` | Used when the main model is rate-limited or unavailable |
| `GEMINI_TIMEOUT_SECONDS` | backend | `60` | Timeout for one Gemini call |
| `GEMINI_MAX_RETRIES` | backend | `2` | Retries with backoff on rate limits and server errors, before the fallback model |
| `EMBEDDING_MODEL` | backend | `sentence-transformers/all-MiniLM-L6-v2` | Local embedding model, downloaded on first use. Must produce 384-dimension vectors |
| `CHAT_HISTORY_MESSAGES` | backend | `10` | Earlier messages sent with each new chat question |
| `RUNNER_HOST` | runner | `127.0.0.1` | Interface the runner listens on |
| `RUNNER_PORT` | runner | `4000` | Runner port |
| `RUNNER_LOG_LEVEL` | runner | `info` | `fatal`, `error`, `warn`, `info`, `debug`, `trace` |

The frontend's API URL is set at build time in `frontend/src/environments/`.

`.env` is git-ignored. Never commit real credentials.
