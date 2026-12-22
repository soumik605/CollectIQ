# Project structure: what every folder and file is for

This guide walks through the project folder by folder. For each part it answers three questions:

- **What is it?**
- **What problem does it solve?** (Why does it exist at all?)
- **How does it connect** to the other parts?

If you know Angular, many backend ideas will feel familiar. Look for the **Angular comparison**
notes.

---

## 1. The big picture

```
            ┌─────────────────────────────────────────────┐
            │  Browser: http://localhost:4200              │
            │  frontend/  (Angular app)                    │
            └───────────────┬─────────────────────────────┘
                            │ HTTP + JSON  (e.g. GET /api/v1/collections)
                            ▼
            ┌─────────────────────────────────────────────┐
            │  backend/  (Python, FastAPI)  port 8000      │
            │  routes → services → repositories → models   │
            └───────┬───────────────────────────┬─────────┘
                    │ SQL                       │ HTTP (health check today,
                    ▼                           ▼  running requests from M7)
     ┌──────────────────────────┐   ┌──────────────────────────────┐
     │  PostgreSQL  port 5432   │   │  runner/  (Node.js, Fastify)  │
     │  databases: collectiq,   │   │  port 4000                    │
     │  collectiq_test          │   └──────────────────────────────┘
     └──────────────────────────┘
```

- The **frontend** only shows things and sends the user's actions to the backend. It never talks
  to the database.
- The **backend** is the only part that reads and writes the database. It is the "brain": it
  checks uploaded files, turns them into tables and answers the frontend's questions.
- The **runner** will execute API requests for the user (Milestone 7). It is a separate program so
  that a slow or crashing request run can never freeze or crash the backend. Today it only answers
  a health check.
- **PostgreSQL** stores everything permanently.

---

## 2. The project root

```
CollectIQ/
├── backend/               Python API server
├── frontend/              Angular web app
├── runner/                Node.js request runner
├── docs/                  The project plan (PDF)
├── GUIDES.md, 01-…06-*.md  These beginner guides
├── samples/               Six example Postman collections to import and play with
├── scripts/dev.sh         Starts backend, runner and frontend together (macOS/Linux)
├── Makefile               Short commands: make dev, make test, make lint…
├── .env.example           Template for your private .env settings file
├── .gitignore             Files Git must never save (.env, .venv, node_modules…)
├── .editorconfig          Tells editors: UTF-8, spaces, final newline
├── .pre-commit-config.yaml  Checks that run automatically before each git commit
├── CLAUDE.md              Rules and conventions for working on this codebase
└── README.md              Short overview, commands and API list
```

| File / folder | What problem it solves |
| --- | --- |
| `.env.example` → `.env` | Settings differ per computer (database password, API keys). Code reads them from `.env`, so nothing secret is written into the code or saved in Git. One `.env` at the root is shared by the backend and the runner |
| `.gitignore` | Stops secrets (`.env`) and generated folders (`.venv`, `node_modules`, `dist`) from being committed |
| `Makefile` | You would otherwise have to remember long commands for three projects. `make dev`, `make test` and `make lint` run the right command in each folder |
| `scripts/dev.sh` | Starting three programs in three terminals is tedious. This script starts all three and stops all three on Ctrl+C |
| `.pre-commit-config.yaml` | Catches formatting errors, lint errors, accidental private keys and huge files **before** they are committed |
| `samples/` | Realistic collections (simple to hard, including broken edge cases) to test the app by hand |
| `CLAUDE.md` | The project's rules in one place: layers, naming, how errors and logs work, security rules |

---

## 3. Backend (`backend/`)

### 3.1 The layers

Every backend feature is split into the same layers. Each layer only calls the layer **below** it:

```
 HTTP request
     │
     ▼
 api/v1/routes/   "Route handler": reads the URL and body, calls a service, returns a response
     │             (uses schemas/ for the shape of request and response JSON)
     ▼
 services/        Business logic: the rules ("a folder cannot be archived", "detect the version")
     │
     ▼
 repositories/    Database queries (SQL). Nothing else in the app writes SQL
     │
     ▼
 models/          Python classes that describe the database tables
     │
     ▼
 PostgreSQL
```

**Why layers?** Each layer has one job, so each is easy to read, test and change on its own. If
the database changes, only repositories change. If a rule changes, only a service changes.

> **Angular comparison.** A route handler is like a component's event handler: thin, it just calls
> a service. A backend service is like an Angular service that holds logic. A repository is like
> the one Angular service that calls `HttpClient`, except it calls the database. Schemas are like
> TypeScript interfaces for API data, but they are also **checked at run time**.

Two folders sit beside the layers:

- `postman/`: everything about understanding Postman files (checking, parsing, versions). It has
  no database or web code, so it is easy to test.
- `core/`: plumbing every request needs (settings, logs, errors, request IDs).

### 3.2 Backend files, one by one

```
backend/
├── pyproject.toml          Python project file: dependencies and tool settings
├── uv.lock                 Exact versions of every installed package (like package-lock.json)
├── alembic.ini             Settings for Alembic, the migration tool
├── .venv/                  The virtual environment (created by `uv sync`, not in Git)
├── app/                    The application code
│   ├── main.py
│   ├── core/  api/  schemas/  services/  repositories/  models/  db/
│   ├── postman/  clients/  commands/
├── alembic/                Database migrations
├── scripts/                Developer helper scripts
└── tests/                  Automated tests
```

#### Project files

| File | What it is | Problem it solves |
| --- | --- | --- |
| [pyproject.toml](backend/pyproject.toml) | Lists the packages the backend needs (FastAPI, SQLAlchemy…) and settings for Ruff (linter), mypy (type checker) and pytest (tests) | One place for "what this project needs and how it is checked". Like `package.json` |
| [uv.lock](backend/uv.lock) | The exact version of every package, generated by uv | Everyone gets identical packages, so "it works on my machine" problems disappear. Like `package-lock.json` |
| [alembic.ini](backend/alembic.ini) | Alembic's settings file | Tells Alembic where the migrations are |

#### `app/main.py`: where the backend starts

[main.py](backend/app/main.py) contains `create_app()`, which builds the FastAPI application:

1. loads the settings and configures logging,
2. on startup, creates the **database connection pool** and the **runner HTTP client**, and closes
   them on shutdown (the `lifespan` function),
3. adds the **middleware** (code that runs around every request: CORS, request IDs, size limit),
4. registers the **error handlers**,
5. mounts all routes under `/api/v1`.

The server program **uvicorn** calls `create_app()` and listens on port 8000.

> **Angular comparison:** `main.py` is like `main.ts` + `app.config.ts`: it bootstraps the app and
> registers app-wide providers.

#### `app/core/`: plumbing for every request

| File | What it does | Problem it solves |
| --- | --- | --- |
| [config.py](backend/app/core/config.py) | `Settings` class: reads `.env` into typed fields (`database_url`, `cors_origins`, `max_upload_size_mb`…). `get_settings()` returns one shared copy | Settings are checked at startup (a wrong value fails early with a clear message). Secrets are `SecretStr`, so they never print in logs |
| [logging.py](backend/app/core/logging.py) | Sets up **structured JSON logs** with `structlog`. Adds the request ID to every log line and replaces values of keys such as `password` or `token` with `[REDACTED]` | Logs that machines can search, which one request can be followed through, and which never leak secrets |
| [errors.py](backend/app/core/errors.py) | `AppError` and its subclasses (`NotFoundError`, `InvalidCollectionError`…), and the handlers that turn them into the standard error JSON | Every error has the same shape: `{"error": {"code", "message", "details", "request_id"}}`, so the frontend handles all errors with one function |
| [request_id.py](backend/app/core/request_id.py) | Creates or reuses an `X-Request-ID` for each request and keeps it in a context variable | When something fails, the user sees an ID; the same ID is in every log line of that request, in the backend and the runner |
| [middleware.py](backend/app/core/middleware.py) | `RequestContextMiddleware`: sets the request ID, logs each request's method, path, status and time, and turns crashes into a safe 500 error. `DeclaredBodySizeMiddleware`: rejects bodies that are too large before reading them | Logging and safety for **every** request, written once |

#### `app/api/`: the HTTP layer

| File | What it does |
| --- | --- |
| [deps.py](backend/app/api/deps.py) | **Dependencies** that route handlers ask for: `DbSession` (a database session for this request), `RunnerClient`, `AppSettings`, `CurrentUser`, and for chat `SessionFactory`, `EmbedderDep` and `ChatModelsDep` (tests replace the last two with fakes) |
| [v1/router.py](backend/app/api/v1/router.py) | Collects the routers of every feature into one `api_router` |
| [v1/routes/health.py](backend/app/api/v1/routes/health.py) | `GET /health/live` and `GET /health/ready` |
| [v1/routes/users.py](backend/app/api/v1/routes/users.py) | `GET /users/me`: the current user (shown in the sidebar) |
| [v1/routes/collections.py](backend/app/api/v1/routes/collections.py) | Every collection endpoint: import, list, get, items, archived, request detail, archive, restore, set/reset version |
| [v1/routes/api_chat.py](backend/app/api/v1/routes/api_chat.py) | Chat about one request: get the conversation, ask a question (the answer streams as Server-Sent Events), delete the conversation |

**Problem solved by `deps.py`:** each handler just declares what it needs (`session: DbSession,
user: CurrentUser`) and FastAPI provides it. `get_current_user` is the **only** place that decides
who the user is. Today it returns the built-in "Default User"; real login will replace only this
function.

> **Angular comparison:** FastAPI's `Depends(...)` is dependency injection, like `inject(...)`.
> `api/v1/routes/*.py` are like route definitions (`app.routes.ts`) joined with their handlers.

#### `app/schemas/`: the shape of the JSON the API sends and receives

| File | Main classes |
| --- | --- |
| [collection.py](backend/app/schemas/collection.py) | `PastedCollectionRequest`, `CollectionSummary`, `CollectionImportResponse`, `CollectionItemSummary`, `ArchivedRequestSummary`, `RequestVersion`, `RequestDetail`, `VersionAssignment` |
| [health.py](backend/app/schemas/health.py) | `LivenessResponse`, `DependencyCheck`, `ReadinessChecks`, `ReadinessResponse` |
| [user.py](backend/app/schemas/user.py) | `UserRead` |
| [chat.py](backend/app/schemas/chat.py) | `ChatQuestion`, `ChatMessageRead`, `ChatHistory` |
| [error.py](backend/app/schemas/error.py) | `ErrorBody`, `ErrorResponse` (documents the error format) |

**Problem solved:** these are **Pydantic** models. FastAPI uses them to **check** incoming JSON
(wrong data gets an automatic 422 error), to **build** outgoing JSON, and to generate the API
documentation at `/api/v1/docs`. They also decide what the frontend sees, so internal database
fields never leak by accident. Every class is described in [Python models](06-python-models.md).

#### `app/services/`: business logic

| File | What it does |
| --- | --- |
| [collection_import_service.py](backend/app/services/collection_import_service.py) | The import pipeline: size check → decode text → parse JSON → check it is Postman v2.1 → validate against the official schema → parse into folders and requests → detect versions → save everything in **one transaction** |
| [collection_service.py](backend/app/services/collection_service.py) | Reading and organising: list collections, get one, list its tree items, get one request with everything it inherits, list archived requests, archive/restore, set/reset a version, detect versions again |
| [knowledge_service.py](backend/app/services/knowledge_service.py) | RAG indexing and retrieval for one request: builds its documents, embeds only those whose source changed, and picks the documents that answer a question |
| [api_chat_service.py](backend/app/services/api_chat_service.py) | One chat turn: index the request, retrieve its context, build the prompt, stream Gemini's answer (with the fallback model), then save both messages |
| [health_service.py](backend/app/services/health_service.py) | Checks the database (`SELECT 1`) and the runner, at the same time |
| [user_service.py](backend/app/services/user_service.py) | Finds the built-in default user |

**Problem solved:** rules live in one place, separate from HTTP and SQL. Services also decide when
to **commit** (save) a transaction. Heavy CPU work, such as parsing a 50 MB file, runs in a worker
thread (`asyncio.to_thread`) so the server keeps answering other requests meanwhile.

#### `app/repositories/`: all SQL

| File | What it does |
| --- | --- |
| [collection_repository.py](backend/app/repositories/collection_repository.py) | Add a collection; bulk-load its items with PostgreSQL `COPY` (tens of thousands of rows in under a second); list and get collections with their counts; list tree items (leaving out archived requests); get one item; find the folders above an item (a recursive SQL query); list archived requests and folders; store detected versions in one statement |
| [user_repository.py](backend/app/repositories/user_repository.py) | Find a user by email; add a user |
| [knowledge_repository.py](backend/app/repositories/knowledge_repository.py) | Store and replace a request's documents; read their hashes; fetch context documents; find the detail documents closest to a question (pgvector cosine distance) |
| [conversation_repository.py](backend/app/repositories/conversation_repository.py) | Find, add and delete a conversation; read its messages |

**Problem solved:** database code is in one place, so queries can be tuned (or the database
changed) without touching business logic. Repositories never commit; the service does.

#### `app/models/` and `app/db/`: the database tables in Python

| File | What it does |
| --- | --- |
| [db/base.py](backend/app/db/base.py) | `Base` (the parent class of every table class) with a naming rule for constraints, and `TimestampMixin` (adds `created_at` and `updated_at`) |
| [db/session.py](backend/app/db/session.py) | `create_engine()` (the connection pool) and `create_session_factory()` (makes one session per request) |
| [models/user.py](backend/app/models/user.py) | `User` → table `users` |
| [models/collection.py](backend/app/models/collection.py) | `Collection` → table `collections`, and `ImportSource` (file or paste) |
| [models/collection_item.py](backend/app/models/collection_item.py) | `CollectionItem` → table `collection_items` (folders and requests) |
| [models/knowledge_document.py](backend/app/models/knowledge_document.py) | `KnowledgeDocument` → table `knowledge_documents` (RAG documents with their embeddings) |
| [models/conversation.py](backend/app/models/conversation.py) | `Conversation` and `ChatMessage` → tables `conversations` and `chat_messages` |
| [models/\_\_init\_\_.py](backend/app/models/__init__.py) | Imports all models so Alembic can see every table |

These are **SQLAlchemy** classes. SQLAlchemy is an ORM: it lets Python code work with rows as
objects instead of writing raw SQL for everything. See [Database](05-database.md).

#### `app/postman/`: understanding Postman files

This folder knows everything about the Postman Collection v2.1 format and nothing about HTTP or
databases. That makes it simple to test with plain inputs and outputs.

| File | What it does | Problem it solves |
| --- | --- | --- |
| [schemas/collection-v2.1.0.json](backend/app/postman/schemas/collection-v2.1.0.json) | Postman's official JSON Schema for v2.1 | The exact rules for a valid file, from Postman itself |
| [validation.py](backend/app/postman/validation.py) | `ensure_supported_format()` recognises v1, v2.0, OpenAPI and environment files and explains what to do; `validate_against_schema()` checks the file (fast check first, detailed messages only on failure) | Users get clear, located errors ("item[0].request: must be an object") instead of a crash |
| [models.py](backend/app/postman/models.py) | Pydantic models for the **parsed** collection: `ParsedCollection`, `ParsedItem`, `Url`, `Body`, `Auth`, `RequestView`… | Postman allows the same thing in several shapes (a URL can be a string or an object; headers a list or a string). These models give the rest of the app **one** clean shape |
| [parser.py](backend/app/postman/parser.py) | Turns JSON into those models: `parse_collection`, `parse_item`, `parse_url`, `parse_body`, `parse_auth`…; `resolve_auth` finds the auth a request really uses; `assemble_collection` rebuilds the full JSON from stored rows | Reading Postman files correctly in one place. Walks folders with a loop, not recursion, so folders nested thousands deep do not crash Python |
| [request_view.py](backend/app/postman/request_view.py) | `describe_request()`: combines a request with its folders and collection to say which auth, scripts and variables apply, and where each one comes from | The detail view can say "auth inherited from folder Admin" |
| [versions.py](backend/app/postman/versions.py) | `detect_versions()`: finds a request's API version from its URL, name or folder name; `normalize_version()` writes "V2" and "2" as "v2" | Grouping by version, using clear evidence only |

#### `app/rag/`: preparing what the AI may read

Like `postman/`, this folder has no HTTP or database code, so it is easy to test.

| File | What it does | Problem it solves |
| --- | --- | --- |
| [redaction.py](backend/app/rag/redaction.py) | `redact_text`, `redact_value`, `redact_json_text`: replace tokens, keys, passwords and secret-looking values with `[redacted]`, keeping `{{variables}}` | Nothing secret reaches Gemini or the embeddings |
| [documents.py](backend/app/rag/documents.py) | Turns a request (with what it inherits), a folder or a collection into short text documents; long parts become extra "detail" documents; `source_hash` fingerprints the source | The AI reads clean, compact text instead of raw JSON |
| [embeddings.py](backend/app/rag/embeddings.py) | `SentenceTransformerEmbedder`: turns texts into 384 numbers each, on your computer | Indexing costs no Gemini quota |
| [prompts.py](backend/app/rag/prompts.py) | The chat rules and `api_chat_messages`: rules + context + recent history + question, within fixed size budgets | Answers stick to the collection and say when something is not documented |

#### `app/clients/`, `app/commands/`, `scripts/`

| File | What it does |
| --- | --- |
| [clients/gemini.py](backend/app/clients/gemini.py) | Creates the main and fallback Gemini chat models (LangChain's `ChatGoogleGenerativeAI`) from the settings, or nothing when `GEMINI_API_KEY` is empty |
| [clients/runner.py](backend/app/clients/runner.py) | An HTTP client for the runner. It automatically forwards the request ID, so one action can be traced across both programs |
| [commands/detect_versions.py](backend/app/commands/detect_versions.py) | A command you run by hand: detects the API version of every stored request again (for example after the detection rules change). Keeps versions users set |
| [scripts/create_databases.py](backend/scripts/create_databases.py) | Creates the `collectiq` and `collectiq_test` databases if they do not exist |

#### `alembic/`: database migrations

| File | What it does |
| --- | --- |
| [env.py](backend/alembic/env.py) | Connects Alembic to the database URL from settings and to the models' table definitions |
| `script.py.mako` | Template for new migration files |
| [versions/](backend/alembic/versions/) | One file per database change, applied in order: (1) create `users` and add the default user, (2) create `collections`, (3) create `collection_items` and protect the original JSON with a trigger, (4) add versions and archive columns, (5) enable pgvector and create `knowledge_documents`, `conversations` and `chat_messages` |

**Problem solved:** every computer's database gets the same tables, step by step, and upgrades
never lose data. You never create tables by hand.

#### `tests/`

| Folder / file | What it tests |
| --- | --- |
| [conftest.py](backend/tests/conftest.py) | Shared setup: test settings, a fresh migrated **test database** per run, a `client` for API tests |
| [helpers.py](backend/tests/helpers.py) | A fake runner, so API tests do not need the real runner |
| `unit/` | Pure functions with no database: parser, validation, versions, request view, settings, logging, redaction, RAG documents and prompts |
| `api/` | Calls the real endpoints through FastAPI's `TestClient`, with the real test database. Chat tests use a fake embedder and fake chat models, so they never call Gemini |
| `integration/` | Talks to PostgreSQL directly: storage, the read-only original JSON, re-detecting versions |
| `fixtures/collections/` | Small JSON files for tests: valid, nested, empty, and wrong formats (v1, v2.0, OpenAPI, environment) |

---

## 4. Frontend (`frontend/`)

This is a standard Angular 22 app: standalone components, signals, **zoneless** change detection,
strict TypeScript and SCSS. The ideas will be familiar; this section shows how this app is
organised.

```
frontend/
├── angular.json  tsconfig*.json  eslint.config.js  .prettierrc   Angular, TypeScript, lint and format settings
├── package.json  package-lock.json                                  npm dependencies and scripts
├── public/favicon.ico
└── src/
    ├── index.html  main.ts  styles.scss                              Bootstrap, global styles and design tokens
    ├── environments/                                                 API address for dev and production
    └── app/
        ├── app.ts  app.config.ts  app.routes.ts                      Root component, providers, routes
        ├── core/        App-wide services and models (HTTP calls live here)
        ├── layout/      The frame: shell and sidebar
        ├── shared/ui/   Reusable display-only components
        └── features/    One folder per screen, each lazy-loaded
```

### 4.1 Start-up files

| File | What it does |
| --- | --- |
| [main.ts](frontend/src/main.ts) | `bootstrapApplication(App, appConfig)` |
| [app.config.ts](frontend/src/app/app.config.ts) | Providers: the router with `withComponentInputBinding()` (route parameters arrive as component `input()`s) and `paramsInheritanceStrategy: 'always'` (child routes also see the parent's `:collectionId`), plus `provideHttpClient()` |
| [app.routes.ts](frontend/src/app/app.routes.ts) | Every route. All screens are children of `Shell` and lazy-loaded with `loadComponent` |
| [app.ts](frontend/src/app/app.ts) | Root component: just a `<router-outlet />` |
| [environments/](frontend/src/environments/) | `apiBaseUrl`: `http://localhost:8000/api/v1` in development, `/api/v1` in production. `maxUploadSizeMb` |
| [styles.scss](frontend/src/styles.scss) | Global styles and CSS variables (`--color-primary`, `--space-4`…) used by every component |

### 4.2 Routes

| URL | Component | Shows |
| --- | --- | --- |
| `/` | — | Redirects to `/collections` |
| `/collections` | `CollectionsPage` | The list of imported collections |
| `/collections/:collectionId` | `CollectionPage` | One collection: summary, filters, tree, and a panel on the right |
| `/collections/:collectionId/requests/:requestId` | `RequestDetailPage` (in the right panel) | One request's tabs |
| `/collections/:collectionId/archived` | `ArchivedRequests` (in the right panel) | Archived requests, with Restore |
| `/import` | `ImportPage` | Upload or paste a collection |
| `/status` | `StatusPage` | Health of backend, database and runner |

### 4.3 `core/`: services and models used across the app

| File | What it does |
| --- | --- |
| [api/api-config.ts](frontend/src/app/core/api/api-config.ts) | `API_BASE_URL` injection token (from the environment file). Tests can replace it |
| [api/api-error.ts](frontend/src/app/core/api/api-error.ts) | `toApiError()`: turns any HTTP failure into `{message, code, requestId, details}` for the user. Knows the backend's error JSON |
| [collections/collection.models.ts](frontend/src/app/core/collections/collection.models.ts) | TypeScript interfaces that mirror the backend's JSON: `CollectionSummary`, `CollectionItem`, `RequestDetail`, `RequestVersion`, `ArchivedRequest`… |
| [collections/collections.service.ts](frontend/src/app/core/collections/collections.service.ts) | **Every collection HTTP call**: `list`, `get`, `getItems`, `getRequest`, `getArchived`, `importFile`, `importText`, `archiveRequest`, `restoreRequest`, `assignVersion`, `resetVersion` |
| [collections/collection-changes.ts](frontend/src/app/core/collections/collection-changes.ts) | A tiny signal-based notifier: when a request is archived or re-versioned, the open collection page hears about it and reloads its tree |
| [collections/collection-list-changes.ts](frontend/src/app/core/collections/collection-list-changes.ts) | The same idea for the whole app: after an import, the sidebar hears about it and reloads its list of collections |
| [chat/chat.service.ts](frontend/src/app/core/chat/chat.service.ts) | `ChatService`: `history`, `clear`, and `ask`, which reads the streamed answer (Server-Sent Events) as it arrives and turns it into `token`, `done` and `error` events |
| [chat/chat.models.ts](frontend/src/app/core/chat/chat.models.ts) | `ChatMessage`, `ChatHistory`, `ChatEvent` |
| [health/](frontend/src/app/core/health/) | `HealthService` and models for the status page |
| [users/](frontend/src/app/core/users/) | `UserService` (`GET /users/me`) and the `User` model |

**Rule:** components never call `HttpClient` directly; they call these services. URLs are always
built from `API_BASE_URL`.

### 4.4 `layout/`: the frame around every page

| File | What it does |
| --- | --- |
| [shell/shell.ts](frontend/src/app/layout/shell/shell.ts) | CSS grid: the sidebar on the left, `<router-outlet>` for the page beside it |
| [sidebar/sidebar.ts](frontend/src/app/layout/sidebar/sidebar.ts) | The app name, links (Collections, Import collection, System status), a quick-switch list of your collections, and the current user. It can collapse to icons, and remembers that in the browser's `localStorage` |

### 4.5 `shared/ui/`: reusable display components

They only display what they are given (inputs) and report clicks (outputs). They never load data.

| Component | What it shows |
| --- | --- |
| `app-loading-indicator` | A loading message |
| `app-error-message` | An error box with message, details, request ID and an optional "Try again" button |
| `app-method-badge` | A coloured HTTP method label (GET green, POST orange…) |
| `app-icon` | A small line icon drawn as inline SVG (no icon library needed). Decorative, so screen readers skip it; icon-only buttons carry an `aria-label` |
| `app-variable-text` | Text with `{{variable}}` placeholders highlighted; hovering shows the value and where it is set |
| `app-secret-value` | A value hidden as `••••` with a Show/Hide button when it looks secret |
| `app-key-value-table` | A table of keys and values with Required/Optional/Disabled tags |
| `app-view-switch` | A "Structured / Raw" toggle |
| `app-markdown` | Markdown (a chat answer) as HTML, using the `marked` library. Angular sanitizes the HTML, so scripts cannot run |

### 4.6 `features/`: one folder per screen

| Folder | Main files | What it does |
| --- | --- | --- |
| [collections/](frontend/src/app/features/collections/) | `collections-page.*` | List of collections |
| | `collection-page.*` | One collection: a text filter, a Filters panel (method, folder, version, sort), the tree (CDK virtual scroll, so 40,000 rows stay fast) and the right-hand panel |
| | `collection-tree.ts` | **Pure functions** (no Angular) that build the tree from a flat list, filter it, sort it and count requests. Written with loops instead of recursion for very deep folders |
| | `archived-requests.ts` | The archived list with Restore buttons |
| [request-detail/](frontend/src/app/features/request-detail/) | `request-detail-page.*` | The request's overview (URL, version, description, actions) and its seven tabs |
| | `request-body-view.ts`, `request-auth-view.ts` | The Body and Auth tabs |
| | `request-version-editor.ts` | Shows the version, explains it, lets the user change it |
| | `request-detail.ts` | Pure helper functions: table rows, raw text of headers and bodies, labels, explanations |
| [request-chat/](frontend/src/app/features/request-chat/) | `request-chat.*` | The chat side panel: saved conversation, suggested questions, the streaming answer, Try again, clear |
| [import/](frontend/src/app/features/import/) | `import-page.*` | File upload (with drag and drop) or paste, then shows the result or the errors |
| [status/](frontend/src/app/features/status/) | `status-page.*` | Live health of every service |

Files ending in `.spec.ts` are the tests for the file with the same name (Vitest).
`request-detail.testing.ts` holds sample data used by several specs.

---

## 5. Runner (`runner/`)

A small Node.js server written in TypeScript with **Fastify**. Node runs the `.ts` files directly
(no build step in development).

| File | What it does |
| --- | --- |
| [src/server.ts](runner/src/server.ts) | Entry point: loads the config, builds the app, listens, and shuts down cleanly on Ctrl+C |
| [src/app.ts](runner/src/app.ts) | `buildApp()`: sets up logging, request IDs, the 404 and error handlers (same error JSON as the backend) and the routes |
| [src/config.ts](runner/src/config.ts) | Reads and checks `RUNNER_HOST`, `RUNNER_PORT` and `RUNNER_LOG_LEVEL` |
| [src/logger.ts](runner/src/logger.ts) | JSON log options, hiding headers such as `authorization` |
| [src/request-id.ts](runner/src/request-id.ts) | Reuses the backend's `X-Request-ID` (same rules as the backend) |
| [src/errors.ts](runner/src/errors.ts) | Builds error JSON in the backend's format |
| [src/routes/health.routes.ts](runner/src/routes/health.routes.ts) | `GET /health/live` |
| [src/services/health.service.ts](runner/src/services/health.service.ts) | Returns status and uptime |
| `test/` | Vitest tests for the app and the config |

**Problem solved:** from Milestone 7 the runner will execute users' requests with **Newman**
(Postman's command-line runner). Running untrusted requests in a separate process keeps the main
backend safe and responsive.

---

## 6. How the parts connect

### 6.1 Backend import graph (who uses whom)

```
main.py
 ├── core/config.py, core/logging.py, core/middleware.py, core/errors.py
 ├── db/session.py                        (engine + session factory, stored on app.state)
 ├── clients/runner.py                    (runner client, stored on app.state)
 └── api/v1/router.py
      ├── api/v1/routes/collections.py
      │    ├── api/deps.py ──► services/user_service.py ──► repositories/user_repository.py ──► models/user.py
      │    ├── schemas/collection.py
      │    ├── services/collection_import_service.py
      │    │    ├── postman/validation.py   (uses postman/schemas/collection-v2.1.0.json)
      │    │    ├── postman/parser.py       (uses postman/models.py)
      │    │    ├── postman/versions.py
      │    │    └── repositories/collection_repository.py ──► models/collection.py, models/collection_item.py
      │    └── services/collection_service.py
      │         ├── postman/request_view.py ──► postman/parser.py
      │         ├── postman/versions.py
      │         └── repositories/collection_repository.py
      └── api/v1/routes/api_chat.py
           ├── schemas/chat.py
           └── services/api_chat_service.py
                ├── services/collection_service.py   (the request and what it inherits)
                ├── services/knowledge_service.py ──► rag/documents.py ──► rag/redaction.py
                │                                    rag/embeddings.py, repositories/knowledge_repository.py
                ├── rag/prompts.py ──► rag/redaction.py
                ├── clients/gemini.py                (LangChain chat models, stored on app.state)
                └── repositories/conversation_repository.py ──► models/conversation.py
```

The arrows only point **down** the layers. A repository never imports a service; `postman/` never
imports anything from the web or database layers.

### 6.2 Frontend graph

```
main.ts ─► app.config.ts ─► app.routes.ts
                              └─ Shell (layout) ─► Sidebar ─► core/users/user.service.ts
                                   │                        └ core/collections/collections.service.ts
                                   └─ features/* pages
                                        ├─ core/collections/collections.service.ts ─► HttpClient ─► backend
                                        ├─ core/api/api-error.ts   (errors → messages)
                                        └─ shared/ui/*             (display components)
```

### 6.3 Frontend ↔ backend

| Frontend method (`CollectionsService`) | Backend endpoint | Backend handler → service |
| --- | --- | --- |
| `list()` | `GET /api/v1/collections` | `list_collections` → `collection_service.list_collections` |
| `get(id)` | `GET /api/v1/collections/{id}` | `get_collection` → `collection_service.get_collection` |
| `getItems(id)` | `GET /api/v1/collections/{id}/items` | `list_collection_items` → `collection_service.list_items` |
| `getRequest(id, rid)` | `GET /api/v1/collections/{id}/requests/{rid}` | `get_request` → `collection_service.get_request` |
| `getArchived(id)` | `GET /api/v1/collections/{id}/archived` | `list_archived_requests` → `collection_service.list_archived` |
| `importFile(file)` | `POST /api/v1/collections/import/file` | `import_collection_file` → `collection_import_service.import_from_file` |
| `importText(text)` | `POST /api/v1/collections/import/text` | `import_collection_text` → `collection_import_service.import_from_text` |
| `archiveRequest` / `restoreRequest` | `POST …/requests/{rid}/archive` / `…/restore` | `archive_request` / `restore_request` |
| `assignVersion` / `resetVersion` | `PUT` / `DELETE …/requests/{rid}/version` | `assign_request_version` / `reset_request_version` |
| `ChatService.history` / `ask` / `clear` | `GET` / `POST` / `DELETE …/requests/{rid}/chat` | `get_api_chat` / `ask_api_chat` / `clear_api_chat` → `api_chat_service` |
| `HealthService.getReadiness()` | `GET /api/v1/health/ready` | `readiness` → `health_service.check_readiness` |
| `UserService.getCurrentUser()` | `GET /api/v1/users/me` | `get_me` |

The full journey of one request is in [How a request travels](04-request-flow.md).

---

## 7. Where LangChain-style AI fits

Chat about one request is built (Milestone 3). LangChain is used for what it does well, the
chat messages and the Gemini model; the rest is plain code you can read. If you know LangChain's
ideas, this is how they map:

| LangChain idea | In CollectIQ |
| --- | --- |
| Document loader | `postman/parser.py` and `postman/request_view.py` turn the collection into clean, per-request data |
| Text splitter / documents | `rag/documents.py`: one primary document per request, extra detail documents for long parts, and folder and collection documents |
| Embeddings | `rag/embeddings.py`: made **locally** with Sentence Transformers, so indexing uses no Gemini quota |
| Vector store | PostgreSQL with the **pgvector** extension (table `knowledge_documents`) |
| Retriever | `knowledge_service.retrieve_request_context`: the request's own documents by exact IDs, plus its closest detail documents by vector search |
| Chat model | LangChain's `ChatGoogleGenerativeAI` (Gemini), from `clients/gemini.py`, with `GEMINI_FALLBACK_MODEL` on rate limits |
| Prompt template | `rag/prompts.py`: `SystemMessage` with rules and context, then history as `HumanMessage`/`AIMessage` |
| Memory | Saved in `conversations` and `chat_messages`; recent messages are sent within a budget |

Two rules always apply: never send the whole collection to the LLM, and never send passwords,
tokens or secret variable values to it.
