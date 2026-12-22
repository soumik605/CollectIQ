# Python models: every data class in the backend

A **model** here means a Python class that describes the shape of some data: a table row, a parsed
Postman request, an API response or the app's settings. This guide lists all of them, grouped by
where they live, with their fields and where they are used.

---

## 1. Python basics for Angular developers

If you know TypeScript, Python's type hints will look familiar:

| Python | TypeScript | Meaning |
| --- | --- | --- |
| `name: str` | `name: string` | a text field |
| `count: int` / `latency: float` | `count: number` | numbers |
| `flag: bool` | `flag: boolean` | true/false |
| `description: str \| None` | `description: string \| null` | may be empty |
| `headers: list[KeyValue]` | `headers: KeyValue[]` | a list |
| `raw: dict[str, Any]` | `raw: Record<string, unknown>` | a JSON object |
| `disabled: bool = False` | `disabled = false` | a default value |
| `class ItemKind(StrEnum)` | `type ItemKind = 'folder' \| 'request'` | a fixed set of text values |
| `uuid.UUID`, `datetime` | `string` (in JSON) | an ID / a date and time |

The backend uses **three kinds** of model classes. Each has its own job:

| Kind | Library | Used for | Checks data at run time? |
| --- | --- | --- | --- |
| **SQLAlchemy model** | SQLAlchemy | One class = one database table; one object = one row | No (the database checks it) |
| **Pydantic model** | Pydantic | Data coming in or going out (API JSON, parsed Postman data, settings) | **Yes**: wrong types raise a clear error |
| **dataclass** | Python's built-in `dataclasses` | Small bundles of values passed between functions inside the backend | No |

> **Angular comparison:** a Pydantic model is like a TypeScript interface that is also **enforced**
> when the app runs. If the frontend sends `{"version": 5}` where text is expected, Pydantic
> rejects it before your code sees it. TypeScript interfaces disappear after compiling, so they
> cannot do that.

**`frozen=True`** means an object cannot be changed after it is made (like a `readonly` object).
Most models here are frozen, so data cannot be changed by accident halfway through a request.

---

## 2. How one Postman request moves through the models

```
 Uploaded JSON (text)
      │  parse_json + validate_against_schema
      ▼
 dict (plain JSON object)
      │  parse_collection()                                   app/postman/parser.py
      ▼
 ParsedCollection ─► ParsedItem ─► RequestDetails, Url, Body, Auth…   (Pydantic, app/postman/models.py)
      │  _new_items() + detect_versions()                     app/services/collection_import_service.py
      ▼
 NewCollectionItem  (dataclass)                               app/repositories/collection_repository.py
      │  COPY into the database
      ▼
 collection_items row  ◄──►  CollectionItem (SQLAlchemy)      app/models/collection_item.py
      │  describe_request()                                   app/postman/request_view.py
      ▼
 RequestView  (Pydantic)
      │  wrapped by the service in RequestDetail (dataclass)  app/services/collection_service.py
      │  _detail() in the route
      ▼
 RequestDetail schema (Pydantic, API response)                app/schemas/collection.py
      │  FastAPI → JSON
      ▼
 RequestDetail interface (TypeScript)                         frontend/src/app/core/collections/collection.models.ts
```

---

## 3. Database models (SQLAlchemy) — `app/db/` and `app/models/`

Full column details, constraints and examples are in [The database](05-database.md). Here is the
Python side.

### `Base` — [db/base.py](backend/app/db/base.py)

The parent class of every table class. It carries `metadata` with the **naming convention** for
constraints (`pk_users`, `fk_collections_user_id_users`…). Alembic reads `Base.metadata` to know
which tables should exist.

### `TimestampMixin` — [db/base.py](backend/app/db/base.py)

A **mixin** is a small class whose fields are added to any class that inherits from it.

| Field | Type | Notes |
| --- | --- | --- |
| `created_at` | `datetime` | Set by the database (`now()`) when the row is inserted |
| `updated_at` | `datetime` | Set to `now()` on insert, and again whenever SQLAlchemy updates the row |

Used by: `User`, `Collection`, `CollectionItem`.

### `User` — [models/user.py](backend/app/models/user.py) → table `users`

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `uuid.UUID` | Primary key |
| `email` | `str` | Unique, up to 320 characters |
| `display_name` | `str` | Up to 200 characters |
| + `created_at`, `updated_at` | | from `TimestampMixin` |

Used by: `get_current_user` (every request), `UserRepository`, the `/users/me` route.

### `ImportSource` (enum) — [models/collection.py](backend/app/models/collection.py)

`FILE = "file"`, `PASTE = "paste"`: how a collection arrived.

### `Collection` — [models/collection.py](backend/app/models/collection.py) → table `collections`

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `uuid.UUID` | Primary key |
| `user_id` | `uuid.UUID` | Owner; foreign key to `users.id` |
| `name` | `str` | |
| `description` | `str \| None` | |
| `postman_id` | `str \| None` | `info._postman_id`; not unique |
| `source` | `ImportSource` | `file` or `paste` |
| `source_filename` | `str \| None` | |
| `raw` | `dict[str, Any]` | The collection's own JSON, without items |
| `original_json` | `dict[str, Any]` | The file as imported. **Deferred** (load with `undefer`). Read-only in the database |
| + `created_at`, `updated_at` | | |

Used by: the import service (creates it), `CollectionRepository`, `collection_service`.

### `CollectionItem` — [models/collection_item.py](backend/app/models/collection_item.py) → table `collection_items`

| Field | Type | Notes |
| --- | --- | --- |
| `id` | `uuid.UUID` | Primary key |
| `collection_id` | `uuid.UUID` | Foreign key to `collections.id` |
| `parent_id` | `uuid.UUID \| None` | The folder it is in; `None` at the top level |
| `kind` | `ItemKind` | `folder` or `request` |
| `position` | `int` | Order among siblings |
| `name` | `str` | |
| `postman_id` | `str \| None` | |
| `source_path` | `str \| None` | e.g. `item[0].item[2]` |
| `description` | `str \| None` | |
| `method`, `url`, `path` | `str \| None` | Requests only. Copies of what is in `raw` |
| `raw` | `dict[str, Any]` | The item's JSON without children. **Source of truth.** Deferred |
| `detected_version` | `str \| None` | From automatic detection |
| `version_source` | `str \| None` | `url`, `name` or `folder` |
| `version_evidence` | `str \| None` | The text the version was found in |
| `version_assigned` | `bool` | The user corrected it |
| `assigned_version` | `str \| None` | The user's value (`None` with `version_assigned` = "unknown") |
| `version` | `str \| None` | **Computed by the database**; read only |
| `archived_at` | `datetime \| None` | Set when archived |
| + `created_at`, `updated_at` | | |

`__mapper_args__ = {"eager_defaults": True}` tells SQLAlchemy to read back `version` and
`updated_at` right after an update. With async code, loading them later would cause an error.

Used by: `CollectionRepository`, `collection_service` (detail, archive, versions).

### `KnowledgeDocument` — [models/knowledge_document.py](backend/app/models/knowledge_document.py) → table `knowledge_documents`

One redacted text about the collection, a folder or a request, with its embedding.

| Attribute | Type | Notes |
| --- | --- | --- |
| `id` | `uuid.UUID` | Primary key |
| `collection_id` | `uuid.UUID` | The collection |
| `item_id` | `uuid.UUID \| None` | The folder or request; `None` for the collection's own document |
| `kind` | `DocumentKind` | `collection`, `folder`, `api` or `api_detail` |
| `position` | `int` | Order among the item's documents; 0 is the main one |
| `title`, `content` | `str` | The text the AI reads, already redacted |
| `source_hash` | `str` | Fingerprint of what it was built from; a mismatch means "build again" |
| `embedding` | `list[float]` | 384 numbers, stored in a pgvector `Vector(384)` column |

Used by: `KnowledgeRepository`, `knowledge_service`, `rag/prompts.py`.

### `ChatRole` (enum), `Conversation` and `ChatMessage` — [models/conversation.py](backend/app/models/conversation.py)

`ChatRole` is `user` or `assistant`.

`Conversation` → table `conversations`: `id`, `user_id`, `collection_id`, `item_id` (the request;
one conversation per user and request), plus `created_at` and `updated_at`.

`ChatMessage` → table `chat_messages`: `id`, `conversation_id`, `role: ChatRole`, `content`,
`model` (the Gemini model that wrote an answer, `None` for questions) and `created_at`. It has no
`updated_at`, because messages are never edited.

Used by: `ConversationRepository`, `api_chat_service`, `rag/prompts.py`.

---

## 4. Postman models (Pydantic) — [app/postman/models.py](backend/app/postman/models.py)

These describe a **parsed** Postman collection in one clean shape. Postman allows many shapes for
the same thing (a URL can be a string or an object, a description can be a string or an object…);
the parser turns all of them into these models. All are **frozen**.

### Enums

| Enum | Values | Meaning |
| --- | --- | --- |
| `ItemKind` | `folder`, `request` | What an item is |
| `ScopeLevel` | `collection`, `folder`, `request` | Where a setting (auth, script, variable) is defined |

### Small building blocks

| Model | Fields | What it is |
| --- | --- | --- |
| `Scope` | `level: ScopeLevel`, `name: str` | "Defined on folder *Accounts*" |
| `KeyValue` | `key`, `value`, `disabled`, `description`, `required` | A header or query parameter |
| `Variable` | `key`, `value: Any`, `type`, `disabled`, `description`, `required` | A collection, folder or path variable |
| `AuthParameter` | `key`, `value: Any`, `type` | One setting of an auth, e.g. `token` |
| `Auth` | `type: str`, `parameters: list[AuthParameter]` | An auth such as `bearer` or `apikey`. `noauth` turns auth off |
| `ResolvedAuth` | `auth: Auth \| None`, `scope: Scope \| None` | The auth a request **really** uses and where it is set |
| `Script` | `listen` (`prerequest` or `test`), `source`, `disabled` | A pre-request or test script |
| `BodyField` | `key`, `value`, `type`, `src`, `content_type`, `disabled`, `description`, `required` | One form field (urlencoded or form-data) |
| `Body` | `mode`, `raw`, `language`, `fields`, `file_src`, `graphql`, `disabled` | A request body. `mode` is `raw`, `urlencoded`, `formdata`, `file` or `graphql` |
| `Url` | `raw`, `host`, `path`, `query: list[KeyValue]`, `variables: list[Variable]` | A URL. `raw` keeps `{{variables}}`; `path` is like `/customers/:id` |
| `Example` | `name`, `status`, `code`, `headers`, `body` | A saved example response |
| `RequestDetails` | `method`, `url`, `headers`, `body` | The request part of an item |

**About `required`:** it is set only when a description **starts with** "Required" or "Optional".
It is never guessed, so `None` means "the collection does not say".

### The parsed collection

| Model | Fields | What it is |
| --- | --- | --- |
| `ParsedItem` | `kind`, `parent: int \| None`, `position`, `name`, `postman_id`, `source_path`, `description`, `auth`, `variables`, `scripts`, `examples`, `request: RequestDetails \| None`, `raw` | One folder or request. Items are a **flat list**; `parent` is the index of the parent folder in that list (`None` at the top) |
| `ParsedCollection` | `name`, `postman_id`, `description`, `auth`, `variables`, `scripts`, `raw`, `items: list[ParsedItem]` | The whole collection. Also has `request_count` and `folder_count` properties |

Why a flat list instead of nested objects? Folders can be nested thousands deep. Walking a flat
list with a loop never hits Python's recursion limit.

Used by: `parse_collection` (creates them), the import service, `describe_request`.

### The request view

| Model | Fields | What it is |
| --- | --- | --- |
| `ScopedScript` | all of `Script` + `scope: Scope` | A script with the place it is defined |
| `ScopedVariable` | all of `Variable` + `scope: Scope`, `overridden: bool` | A variable with its place; `overridden` is true when a nearer folder or the request defines the same key |
| `RequestView` | `name`, `description`, `method`, `url`, `headers`, `body`, `auth: ResolvedAuth`, `scripts: list[ScopedScript]`, `examples`, `variables: list[ScopedVariable]` | Everything about one request, **including what it inherits**. Scripts are in the order Postman runs them; variables are outermost first |

Made by `describe_request()` in [request_view.py](backend/app/postman/request_view.py).

---

## 5. Version detection (dataclasses) — [app/postman/versions.py](backend/app/postman/versions.py)

| Class | Fields | What it is |
| --- | --- | --- |
| `VersionSource` (enum) | `url`, `name`, `folder` | Where a version was found |
| `VersionCandidate` | `parent: int \| None`, `kind`, `name`, `path` | What detection looks at for one item |
| `DetectedVersion` | `version` (e.g. `"v2"`), `source: VersionSource`, `evidence` | What detection found and the exact text that proves it |

`detect_versions(candidates)` returns one `DetectedVersion | None` per candidate. It looks, in
order, at the URL path (`/v2/…`), the request name ("… V3"), then the nearest folder's name
("Accounts v1"). It never uses `info.version`, because that is the collection's release number,
not the API version.

---

## 6. Repository and service dataclasses

Small value bundles passed between layers inside the backend. Never sent to the frontend directly.

### In [collection_repository.py](backend/app/repositories/collection_repository.py)

| Class | Fields | Used for |
| --- | --- | --- |
| `NewCollectionItem` | every `collection_items` column needed at import (`id`, `collection_id`, `parent_id`, `kind`, `position`, `name`, `postman_id`, `source_path`, `description`, `method`, `url`, `path`, `raw` as JSON text, `detected_version`, `version_source`, `version_evidence`) | One row ready for the bulk `COPY` load |
| `CollectionWithCounts` | `collection: Collection`, `request_count` (not archived), `archived_count`, `folder_count` | A collection and its counts from one query |
| `DetectedVersionRow` | `item_id`, `version`, `source`, `evidence` | One result of re-running version detection, saved in a single `UPDATE` |

### In the services

| Class | File | Fields | Used for |
| --- | --- | --- | --- |
| `ImportedCollection` | [collection_import_service.py](backend/app/services/collection_import_service.py) | `collection`, `request_count`, `folder_count`, `warnings` | The result of an import, turned into `CollectionImportResponse` |
| `_PreparedImport` | same | `document`, `parsed`, `collection_id`, `items` | Everything prepared in the worker thread before saving. The `_` means "private to this file" |
| `RequestDetail` | [collection_service.py](backend/app/services/collection_service.py) | `item: CollectionItem`, `folders: list[CollectionItem]`, `view: RequestView` | One request with its folders and view. Not the same class as the API schema of the same name |
| `ArchivedRequest` | same | `row` (id, name, method, path, version, archived_at), `folders: list[str]` | One archived request with its folder path |

### For the chat (RAG)

| Class | File | Fields | Used for |
| --- | --- | --- | --- |
| `DocumentKind` (enum) | [rag/documents.py](backend/app/rag/documents.py) | `collection`, `folder`, `api`, `api_detail` | What a knowledge document describes |
| `PreparedDocument` | same | `kind`, `title`, `content` | A document built from the collection, before it is embedded and stored |
| `RequestVersionInfo` | same | `value`, `assigned`, `source` | The request's version, written into its main document |
| `_Source` | [knowledge_service.py](backend/app/services/knowledge_service.py) | `item_id`, `fingerprint`, `build` (a function that makes the documents) | One thing that has documents (the request, a folder, the collection); `build` only runs when its fingerprint changed |
| `ChatModels` | [clients/gemini.py](backend/app/clients/gemini.py) | `primary`, `primary_name`, `fallback`, `fallback_name` | The Gemini chat models (LangChain `BaseChatModel`s) and their names |
| `ChatTurn` | [api_chat_service.py](backend/app/services/api_chat_service.py) | `collection_id`, `item_id`, `question`, `asked_at`, `prompt` (LangChain messages) | Everything prepared for one question before the answer streams |
| `AnswerChunk` | same | `text` | One piece of the streamed answer |
| `AnswerDone` | same | `question`, `answer` (both `ChatMessage`) | The end of an answer, once both messages are saved |

---

## 7. API schemas (Pydantic) — `app/schemas/`

These are the exact shapes of the JSON the API accepts and returns. Each one has a matching
TypeScript interface in the frontend (in `core/*/…models.ts`). You can see all of them, with
examples, at <http://localhost:8000/api/v1/docs> while the backend runs.

### [schemas/collection.py](backend/app/schemas/collection.py)

| Schema | Direction | Fields | Endpoint |
| --- | --- | --- | --- |
| `PastedCollectionRequest` | in | `content: str` | `POST /collections/import/text` |
| `CollectionSummary` | out | `id`, `name`, `description`, `postman_id`, `source`, `source_filename`, `request_count` (not archived), `archived_count`, `folder_count`, `created_at` | `GET /collections`, `GET /collections/{id}` |
| `CollectionImportResponse` | out | all of `CollectionSummary` + `warnings: list[str]` | both import endpoints |
| `CollectionItemSummary` | out | `id`, `parent_id`, `kind`, `position`, `name`, `method`, `path`, `version` | `GET /collections/{id}/items` (the tree) |
| `ArchivedRequestSummary` | out | `id`, `name`, `method`, `path`, `version`, `folders: list[str]`, `archived_at` | `GET /collections/{id}/archived` |
| `RequestVersion` | out (part of `RequestDetail`) | `value`, `assigned`, `detected`, `source`, `evidence` | — |
| `RequestDetail` | out | all of `RequestView` + `id`, `collection_id`, `postman_id`, `folders`, `version: RequestVersion`, `archived_at` | `GET …/requests/{id}`, and the archive, restore and version endpoints |
| `VersionAssignment` | in | `version: VersionLabel \| None` (`null` = "unknown") | `PUT …/requests/{id}/version` |

`VersionLabel` is text with rules: spaces trimmed, 1 to 32 characters, starting with a letter or
digit, then only letters, digits, `.`, `_` or `-`. Anything else is rejected with a 422 error.

Several schemas have a `from_model(...)`, `from_import(...)`, `from_archived(...)` or
`from_item(...)` class method. These build the schema from a database object, so the route
handlers stay short.

### [schemas/health.py](backend/app/schemas/health.py)

| Schema | Fields | Endpoint |
| --- | --- | --- |
| `LivenessResponse` | `status: "ok"`, `service` | `GET /health/live` |
| `DependencyCheck` | `status: "up" \| "down"`, `latency_ms`, `message` | part of readiness |
| `ReadinessChecks` | `database: DependencyCheck`, `runner: DependencyCheck` | part of readiness |
| `ReadinessResponse` | `status: "ready" \| "not_ready"`, `checks` | `GET /health/ready` (HTTP 503 when the database is down) |

### [schemas/user.py](backend/app/schemas/user.py)

| Schema | Fields | Endpoint |
| --- | --- | --- |
| `UserRead` | `id`, `email`, `display_name` | `GET /users/me` |

### [schemas/chat.py](backend/app/schemas/chat.py)

| Schema | Direction | Fields | Endpoint |
| --- | --- | --- | --- |
| `ChatQuestion` | in | `message`: text, spaces trimmed, 1 to 4,000 characters | `POST …/requests/{id}/chat` |
| `ChatMessageRead` | out | `id`, `role`, `content`, `model`, `created_at` | inside `ChatHistory` and the streamed `done` event |
| `ChatHistory` | out | `messages: list[ChatMessageRead]`, oldest first | `GET …/requests/{id}/chat` |

The answer itself is not a schema: it streams as Server-Sent Events (`token`, `done`, `error`).

### [schemas/error.py](backend/app/schemas/error.py)

| Schema | Fields | Used for |
| --- | --- | --- |
| `ErrorBody` | `code`, `message`, `details: list[dict] \| None`, `request_id` | The inside of every error |
| `ErrorResponse` | `error: ErrorBody` | Documents the error format in the API docs |

---

## 8. Settings (Pydantic Settings) — [app/core/config.py](backend/app/core/config.py)

`Settings` reads values from environment variables and the `.env` file. Each field name matches a
variable in upper case (`database_url` ← `DATABASE_URL`). If a value is missing or has the wrong
type, the backend refuses to start and says which one.

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `app_name` | `str` | `CollectIQ` | Shown in logs and the API docs |
| `app_env` | `development` / `test` / `production` | `development` | Which environment this is |
| `log_level` | `DEBUG`…`CRITICAL` | `INFO` | How much to log |
| `database_url` | `SecretStr` | **required** | Main database connection |
| `test_database_url` | `SecretStr \| None` | none | Database for tests (**wiped** on each test run) |
| `db_connect_timeout_seconds` | `float` | `5.0` | How long to wait for the database |
| `cors_origins` | `list[str]` | empty | Web addresses allowed to call the API (comma-separated in `.env`) |
| `runner_url` | URL | `http://localhost:4000` | Where the runner is |
| `runner_timeout_seconds` | `float` | `2.0` | How long to wait for the runner |
| `gemini_api_key` | `SecretStr \| None` | none | Google Gemini key; chat is off without it |
| `gemini_model` | `str` | `gemini-3.8-flash` | Main AI model |
| `gemini_fallback_model` | `str` | `gemini-3.5-flash-lite` | Used when the main model is rate-limited or unavailable |
| `gemini_timeout_seconds` | `float` | `60` | How long one Gemini call may take |
| `gemini_max_retries` | `int` | `2` | Retries (with backoff) before trying the fallback model |
| `embedding_model` | `str` | `sentence-transformers/all-MiniLM-L6-v2` | Local embedding model; must make 384-number vectors |
| `chat_history_messages` | `int` | `10` | Earlier messages sent with each question |
| `max_upload_size_mb` | `int` | `50` | Largest collection that can be imported |

Plus a property, `max_upload_size_bytes` (the same limit in bytes).

**`SecretStr`** hides its value when printed or logged (it shows `**********`). The real value is
read only where needed, with `.get_secret_value()`. This is one of the ways CollectIQ makes sure
secrets never appear in logs.

`get_settings()` creates `Settings` once and reuses it (it is cached).

---

## 9. Quick lookup

| I want to… | Look at |
| --- | --- |
| add a column to a table | the SQLAlchemy model in `app/models/`, then a new Alembic migration |
| change what an endpoint returns | the schema in `app/schemas/` **and** the TypeScript interface in the frontend |
| understand a Postman field | `app/postman/models.py` and `app/postman/parser.py` |
| add a setting | `Settings` in `app/core/config.py`, `.env.example` and the README table |
| add a new kind of error | an `AppError` subclass in `app/core/errors.py` |
| change what the AI reads about a request | `app/rag/documents.py` (raise `DOCUMENT_FORMAT` so stored documents are rebuilt) |
| change what counts as a secret | `app/rag/redaction.py` and its tests in `tests/unit/test_rag_redaction.py` |
| change the chat's rules or budgets | `app/rag/prompts.py` |
