# CLAUDE.md

Guidance for working in this repository. The full product plan, milestone by milestone, is in
`docs/project-plan.pdf`; read the section for the milestone you are working on before starting.

## What CollectIQ is

An API documentation and error-debugging copilot. Users import a Postman Collection v2.1 JSON file,
then browse, search, chat with, edit, generate code for and run its requests. Only Postman v2.1
JSON is in scope; OpenAPI, documentation URLs and Postman environment files are not.

Done so far: all of Milestone 1 (service foundation, import with validation, parsing into stored
folders and requests), and from Milestone 2 the collection explorer (`collection_service.py`,
frontend `features/collections/`), the API detail view (`app/postman/request_view.py`, frontend
`features/request-detail/`), and version grouping and temporary archive
(`app/postman/versions.py`). From Milestone 3: RAG document preparation, on-demand indexing and
chat about one selected API (`app/rag/`, `knowledge_service.py`, `api_chat_service.py`, frontend
`features/request-chat/`). Next up: semantic search and collection-wide chat.

## Layout

- `backend/`: FastAPI, the main API. Owns persistence, parsing, RAG and coordination of runs.
- `frontend/`: Angular 22, standalone components, zoneless, strict TypeScript, SCSS.
- `runner/`: Node.js + Fastify. A separate process that will execute requests with Newman (M7).
  Keep it isolated from the backend process; the backend talks to it over HTTP only.
- `docs/`: project plan. `scripts/dev.sh`: starts all services.

There is no Docker setup: services run locally against a local PostgreSQL. This was a deliberate
choice in M1; containerization belongs to M8.

## Commands (run from the repo root)

- `make dev`: start backend (:8000), runner (:4000) and frontend (:4200)
- `make lint`: Ruff, mypy strict, ESLint, Prettier and tsc for all three projects
- `make test`: pytest and both Vitest suites. Backend tests need PostgreSQL and **wipe the
  `TEST_DATABASE_URL` database** on each run
- `make db-setup` / `make migrate`: create databases / apply migrations
- `make format`: auto-format everything
- Single tests: `cd backend && uv run pytest tests/api/test_health.py -k ready`,
  `cd runner && npx vitest run test/config.test.ts`, `cd frontend && npx ng test --watch=false`

Pre-commit runs the same lint targets; keep `make lint` and `make test` green before committing.
If a virtualenv is active globally (for example from pyenv), `uv` warns that it does not match
`backend/.venv`; the Makefile unsets `VIRTUAL_ENV`, so prefer `make` targets.

## Backend conventions

- Layers: `api/v1/routes` → `services` → `repositories` → `models`. Route handlers only parse
  input, call a service and shape the response; business logic lives in services; SQL lives in
  repositories. Pydantic request/response models live in `schemas/`.
- Settings: add every new setting to `app/core/config.py` (typed, with a default where sensible)
  **and** to `.env.example` and the README table. Secrets are `SecretStr`.
- Errors: raise an `AppError` subclass from `app/core/errors.py` (add one when needed). Never
  build error JSON by hand; all errors use `{"error": {code, message, details?, request_id}}`.
  Unexpected exceptions become a generic 500 without internal details.
- Current user: always depend on `CurrentUser` (`get_current_user` in `app/api/deps.py`). It returns
  the seeded default user today; real auth will replace only that function. New user-owned tables
  get a `user_id` foreign key so multi-user works later.
- Database: async SQLAlchemy 2 with `Mapped[...]` models. Services commit; repositories only
  `flush`. Every schema change is an Alembic migration (`uv run alembic revision --autogenerate`),
  reviewed by hand. Migrations must not import app code. `alembic check` must report no drift.
- HTTP calls to other services go through clients in `app/clients/`; the runner client forwards
  the request ID automatically. The HTTP library is `httpx2` (imported as `httpx`), which
  Starlette's test client also uses.
- Logging: `get_logger(__name__)` from `app/core/logging.py`, events in `snake_case` with fields as
  keyword arguments (`logger.info("collection_imported", collection_id=...)`). Never log secrets,
  full collection bodies or LLM prompts containing user data.
- Tests: `tests/unit` (no I/O), `tests/api` (TestClient, fake runner via `tests/helpers.py`),
  `tests/integration` (real PostgreSQL). Test names describe behaviour.

## Collection data

- `collections.original_json` is the import exactly as uploaded and never changes (a trigger
  enforces it). The current collection is `collections.raw` plus `collection_items` rows.
- Each item's `raw` JSON is the source of truth. Columns like `method`, `path` and `url` are copies
  for queries: whenever `raw` changes, recompute them with the parser, never edit them alone.
- Read item details with `app/postman/parser.py`; rebuild the full document with
  `assemble_collection`; find a request's effective auth with `resolve_auth` (never copy auth
  down to children).
- `raw` and `original_json` are deferred columns: load them with `undefer(...)` only when needed.
- Bulk-load many rows with `COPY` (see `CollectionRepository.add_items`), not ORM inserts.
- Every read is scoped to the current user: load the collection with `get_for_user` first, and
  find items by collection ID and item ID together, never by item ID alone.
- The explorer tree logic is pure functions in `features/collections/collection-tree.ts`; keep it
  iterative (no recursion), since folders can nest thousands deep. Large lists use CDK virtual
  scroll.
- Describe one request with `describe_request` (`app/postman/request_view.py`): it adds what the
  request inherits (auth with its source, scripts in run order, variables in scope) from the
  stored JSON of its collection and folders (`CollectionRepository.folders_above`).
- `required` is set only from an explicit "Required"/"Optional" at the start of a description.
  Never infer it.
- Versions: `detected_version` comes from `detect_versions` (explicit evidence only; never
  `info.version`). A user's correction sets `version_assigned`/`assigned_version`, which
  detection never touches. Filter on the computed `version` column.
- Archived requests (`archived_at` set) are left out of browsing, counts and, later, search and
  RAG. Use the repository's `_IS_VISIBLE` condition in every such query. Archiving never changes
  `raw`. Export behaviour is decided in M4.
- Views inside the collection page report changes (archive, version) through `CollectionChanges`,
  which makes the page reload its tree and counts.
- In the frontend, show text that may hold placeholders with `app-variable-text`, and values that
  may be secrets with `app-secret-value` (masked until shown).
- Show Markdown (chat answers) with `app-markdown`, which binds through Angular's sanitizer; never
  bypass the sanitizer.

## RAG and chat

- Every text that may reach Gemini or an embedding is built in `app/rag/documents.py` from parsed
  data and passes through `app/rag/redaction.py`. Questions and history are redacted again in
  `app/rag/prompts.py`. Add a redaction test for every new kind of secret.
- Documents are derived data in `knowledge_documents`. They are rebuilt when `source_hash`
  changes; raise `DOCUMENT_FORMAT` in `documents.py` whenever their text changes, so stored
  documents are rebuilt.
- Embeddings are local (`SentenceTransformerEmbedder`, 384 dimensions). Retrieval for one API
  uses exact IDs (the request, its folders, its collection) plus pgvector distance among that
  request's detail documents only. Context and history have character budgets in `prompts.py`.
- Gemini is reached only through `ChatModels` (`app/clients/gemini.py`, LangChain). Fall back to
  the second model only before any text was streamed. Map provider errors with
  `_as_app_error`; never show provider messages to users.
- Chat answers stream as SSE (`token`, `done`, `error`); errors before the stream starts are
  normal JSON errors. A turn's two messages are saved together, only after a complete answer.
- Tests override `get_embedder` and `get_chat_models` with fakes, and the test settings clear
  `GEMINI_API_KEY`, so tests never download a model or call Gemini. The test database needs
  pgvector.

## Frontend conventions

- `core/`: app-wide singletons (API config, HTTP services, models). `shared/`: reusable,
  presentation-only UI. `layout/`: the shell. `features/<name>/`: one folder per feature,
  lazy-loaded from `app.routes.ts` under the `Shell` route.
- HTTP calls live in services in `core/` (or a feature's own service), never in components.
  Build URLs from the `API_BASE_URL` token. Turn failures into user messages with `toApiError`.
- Components: standalone, `OnPush`, signals (`input()`, `output()`, `computed`), `rxResource` for
  loading data, built-in control flow (`@if`, `@for`). Use `app-loading-indicator` and
  `app-error-message` for loading and error states.
- File naming follows the current Angular style guide: `status-page.ts` with class `StatusPage`.

## Runner conventions

- `src/config.ts` (validated env), `src/logger.ts` (pino options), `src/app.ts` (Fastify setup),
  `src/routes/` (HTTP only), `src/services/` (logic). Same error JSON shape and `request_id`
  log field as the backend.
- Node runs the `.ts` sources directly (type stripping), so use only erasable TypeScript (no enums,
  no parameter properties) and import local files with the `.ts` extension.

## Design rules from the plan (keep throughout)

1. The parsed Postman collection, stored in PostgreSQL, is the source of truth.
2. Never ask Gemini to invent or rewrite the full collection; edits are structured operations,
   validated by the backend and applied only after user approval.
3. Use exact database filters for method, path, version and API ID; use RAG for meaning.
4. Never send tokens or secret variable values to Gemini or put them in embeddings.
5. Require user approval before applying AI changes or running a collection against production.

## Large collection rules (for later milestones)

- The backend parses uploaded JSON without an LLM and stores it in PostgreSQL. Never send a full
  collection to Gemini.
- Create embeddings locally with Sentence Transformers, so indexing uses no Gemini quota.
- Send Gemini only the retrieved requests a question needs, within a token budget.
- Answer exact questions, such as counts, methods and paths, from the database.
- Redact secrets before any Gemini call, because Google may use free-tier data to improve its
  products.
- On rate limits, retry with backoff, then use the fallback model (`GEMINI_FALLBACK_MODEL`), then
  show the user a clear message.
- Index large collections in a background job with visible progress.

## Code style

Prefer simple, readable code: clear names, small functions, no layers or abstractions until
something uses them. Comment only where the reason is not obvious. Keep strict typing on
everywhere (mypy strict, TypeScript strict, strict Angular templates) and do not silence linters
without a comment explaining why.
