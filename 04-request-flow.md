# How a request travels: frontend → backend → database → back

This guide follows real actions in the app step by step, through the real files and functions.
Open the files beside this guide as you read; every step names the file it happens in.

We follow three journeys:

1. **Opening a request's detail view** (a read: `GET`). This is the main example.
2. **What happens when something goes wrong** (the error path).
3. **Importing a collection** (a write: `POST` with a file).

---

## The whole trip at a glance

```
 BROWSER (Angular, port 4200)                     BACKEND (FastAPI, port 8000)              DATABASE
 ─────────────────────────────                    ────────────────────────────              ────────
 1 User clicks a request in the tree
 2 Router matches the URL, creates
   RequestDetailPage, passes route params
   as inputs
 3 rxResource calls
   CollectionsService.getRequest()
 4 HttpClient sends
   GET /api/v1/collections/{cid}/requests/{rid} ──►
                                                  5 CORS middleware checks the origin
                                                  6 RequestContextMiddleware gives the
                                                    request an ID, starts a timer
                                                  7 DeclaredBodySizeMiddleware (size ok)
                                                  8 Router finds the handler get_request()
                                                  9 FastAPI checks the IDs are UUIDs and
                                                    builds the dependencies:
                                                    DbSession, CurrentUser ─────────────────► SELECT user
                                                 10 collection_service.get_request()
                                                    ├ get_collection() ─────────────────────► SELECT collection
                                                    ├ repository.get_item() ────────────────► SELECT request row
                                                    ├ repository.folders_above() ───────────► recursive SELECT
                                                    └ describe_request()  (pure Python)
                                                 11 _detail() builds the RequestDetail
                                                    schema → JSON
                                                 12 Middleware adds X-Request-ID header,
                                                    logs "request_finished"
                    ◄──────────────────────────── 13 HTTP 200 + JSON
14 rxResource stores the value
15 computed() signals update
16 Template re-renders the tabs
```

---

## Journey 1: opening a request's detail view

### Step 1: the user clicks a request

In the collection page ([collection-page.html](frontend/src/app/features/collections/collection-page.html))
each request row in the tree is a link to `/collections/<collectionId>/requests/<requestId>`.
Clicking it changes the browser URL. No page reload happens; the Angular router handles it.

### Step 2: the router picks the component

[app.routes.ts](frontend/src/app/app.routes.ts) has this nested route:

```
Shell                                         (layout: sidebar + page)
└── collections/:collectionId  → CollectionPage     (tree on the left)
    └── requests/:requestId    → RequestDetailPage  (detail on the right)
```

[app.config.ts](frontend/src/app/app.config.ts) turns on two router features:

- `withComponentInputBinding()`: route parameters are passed straight into component inputs. So
  `RequestDetailPage` simply declares:

  ```ts
  readonly collectionId = input.required<string>();
  readonly requestId = input.required<string>();
  ```

- `paramsInheritanceStrategy: 'always'`: the child route also receives the parent's
  `:collectionId`.

The component file is loaded lazily (only the first time it is needed), so the first page of the
app loads faster.

### Step 3: the component asks for data

In [request-detail-page.ts](frontend/src/app/features/request-detail/request-detail-page.ts):

```ts
protected readonly request = rxResource({
  params: () => ({ collectionId: this.collectionId(), requestId: this.requestId() }),
  stream: ({ params }) =>
    this.collectionsService.getRequest(params.collectionId, params.requestId),
});
```

`rxResource` reads the two input signals. Whenever either changes (the user clicks another
request), it calls `stream` again and **cancels** the previous HTTP call if it has not finished.
That way a slow, old answer can never replace a newer one.

Until an answer or an error arrives, the template's `@else` branch shows `app-loading-indicator`
("Loading request…").

### Step 4: the service sends the HTTP request

[collections.service.ts](frontend/src/app/core/collections/collections.service.ts):

```ts
getRequest(collectionId: string, requestId: string): Observable<RequestDetail> {
  return this.http.get<RequestDetail>(this.requestUrl(collectionId, requestId));
}
```

`requestUrl` builds `${API_BASE_URL}/collections/{cid}/requests/{rid}`. In development
`API_BASE_URL` is `http://localhost:8000/api/v1` (from
[environment.development.ts](frontend/src/environments/environment.development.ts)). The IDs
are passed through `encodeURIComponent` so odd characters cannot break the URL.

The browser now sends:

```
GET http://localhost:8000/api/v1/collections/3f1c…/requests/9a2b…
Origin: http://localhost:4200
```

Because the page (port 4200) and the API (port 8000) are on different ports, the browser treats
this as a **cross-origin** request and applies CORS rules.

### Step 5: CORS middleware (backend)

The backend app is built in [main.py](backend/app/main.py). Middleware wraps the app like layers
of an onion; the one added **last** is the **outermost**:

```
 request ──► CORSMiddleware ──► RequestContextMiddleware ──► DeclaredBodySizeMiddleware ──► router
 response ◄── CORSMiddleware ◄── RequestContextMiddleware ◄── DeclaredBodySizeMiddleware ◄──┘
```

`CORSMiddleware` checks the `Origin` header against `CORS_ORIGINS` from `.env`
(`http://localhost:4200`). If it matches, it adds `Access-Control-Allow-Origin` to the answer so
the browser lets Angular read it. It also exposes the `X-Request-ID` header to JavaScript.

> **Angular comparison:** middleware is like an `HttpInterceptor`, but on the server: it sees every
> request on the way in and every response on the way out.

### Step 6: request ID and timing

[middleware.py](backend/app/core/middleware.py) → `RequestContextMiddleware.dispatch`:

1. Reads an `X-Request-ID` header if the caller sent a valid one (letters, digits, `.`, `_`, `-`,
   up to 64 characters), otherwise creates a new random ID
   ([request_id.py](backend/app/core/request_id.py)).
2. Stores it in a **context variable**, so every log line written while handling this request
   automatically includes `request_id` ([logging.py](backend/app/core/logging.py)).
3. Starts a timer.
4. Calls the next layer, inside a `try`. If any unexpected crash happens deeper down, it is logged
   with its full stack trace and the user gets a safe, generic 500 error with no internal details.

### Step 7: body size check

`DeclaredBodySizeMiddleware` rejects a request whose `Content-Length` is too large before reading
it. A `GET` has no body, so it passes straight through. (This matters for imports, see Journey 3.)

### Step 8: routing

[router.py](backend/app/api/v1/router.py) mounts the collections router under `/api/v1`, and
[routes/collections.py](backend/app/api/v1/routes/collections.py) declares:

```python
@router.get("/{collection_id}/requests/{request_id}")
async def get_request(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RequestDetail:
    found = await collection_service.get_request(session, user, collection_id, request_id)
    return _detail(found)
```

### Step 9: FastAPI checks the inputs and builds the dependencies

Before the function runs, FastAPI reads its **parameter types** and does work for us:

- `collection_id: uuid.UUID`: it checks the text in the URL is a valid UUID. If not, it answers
  **422** automatically and the function never runs.
- `session: DbSession`: it calls `get_db_session` in [deps.py](backend/app/api/deps.py), which
  opens a database session from the connection pool. The session is closed automatically when the
  request ends (it is a generator with `yield`).
- `user: CurrentUser`: it calls `get_current_user`, which calls `user_service.get_default_user`,
  which calls `UserRepository.get_by_email("default@collectiq.local")`. That runs the first SQL
  query:

  ```sql
  SELECT ... FROM users WHERE users.email = 'default@collectiq.local'
  ```

  If the user is missing (migrations not run), a `ConfigurationError` stops the request with a
  clear message.

> **Angular comparison:** `DbSession` and `CurrentUser` work like `inject(SomeService)`: the
> function says what it needs and the framework provides it. The return type `-> RequestDetail`
> is like typing an Observable as `Observable<RequestDetail>`, except FastAPI also **checks** the
> returned data and uses the type to write the API documentation.

### Step 10: the service does the real work

[collection_service.py](backend/app/services/collection_service.py):

```python
async def get_request(session, owner, collection_id, request_id) -> RequestDetail:
    found = await get_collection(session, owner, collection_id)
    repository = CollectionRepository(session)
    item = await repository.get_item(collection_id, request_id)
    if item is None or item.kind != ItemKind.REQUEST:
        raise NotFoundError("This request does not exist in the collection.")
    folders = await repository.folders_above(item)
    view = describe_request(found.collection.raw, [folder.raw for folder in folders], item.raw)
    return RequestDetail(item=item, folders=folders, view=view)
```

**10a. `get_collection` → `CollectionRepository.get_for_user`**
([collection_repository.py](backend/app/repositories/collection_repository.py)) loads the
collection **only if it belongs to this user**, together with its request, folder and archived
counts:

```sql
SELECT collections.*, (count of visible requests), (count of archived), (count of folders)
FROM collections
WHERE collections.id = :collection_id AND collections.user_id = :user_id
```

If nothing is found → `NotFoundError("This collection does not exist.")`. This user check is why
one user can never read another user's data, even by guessing an ID.

**10b. `get_item`** loads the one request row. It filters by **both** collection ID and item ID
(an item from another collection is not found). It asks for the `raw` JSON column with `undefer`,
because `raw` is "deferred" (not loaded unless asked for) to keep list queries small.

**10c. `folders_above`** finds every folder above the request, outermost first, with one
**recursive** SQL query (a `WITH RECURSIVE` CTE): start at the request's parent, then repeatedly
join to that row's parent until there is none. One query, however deep the folders are.

**10d. `describe_request`** ([request_view.py](backend/app/postman/request_view.py)) is plain
Python with no database. From the stored JSON of the collection, the folders and the request it
works out:

- the **auth** the request really uses: the request's own, or the nearest folder's, or the
  collection's (`resolve_auth`), plus *where* it came from,
- the **scripts** that run, in Postman's order (collection → folders → request),
- the **variables** in scope, with where each one is defined,
- the URL, headers, body and saved examples, in a clean shape (`parse_item`).

The service returns a small dataclass `RequestDetail(item, folders, view)`.

**Why read from `raw` JSON instead of the columns?** Each item's `raw` JSON is the source of truth.
Columns like `method` and `path` are copies kept only for fast filtering.

### Step 11: building the response

Back in the route, `_detail(found)` creates the Pydantic schema `RequestDetail`
([schemas/collection.py](backend/app/schemas/collection.py)): everything from the view, plus the
IDs, the folder names, the version information and `archived_at`. FastAPI turns it into JSON:

```json
{
  "id": "9a2b…",
  "collection_id": "3f1c…",
  "name": "Get an account",
  "method": "GET",
  "url": { "raw": "{{baseUrl}}/v1/accounts/:id", "path": "/v1/accounts/:id", "query": [], "variables": [ … ] },
  "headers": [ … ],
  "auth": { "auth": { "type": "bearer", "parameters": [ … ] }, "scope": { "level": "folder", "name": "Accounts" } },
  "scripts": [ … ],
  "variables": [ … ],
  "folders": ["Accounts"],
  "version": { "value": "v1", "assigned": false, "detected": "v1", "source": "url", "evidence": "/v1/accounts/:id" },
  "archived_at": null
}
```

The **session closes** when the request ends. A read does not commit; nothing was changed.

### Step 12: on the way out

`RequestContextMiddleware` adds the `X-Request-ID` header to the response and writes one log line:

```json
{"event": "request_finished", "method": "GET", "path": "/api/v1/collections/…/requests/…",
 "status_code": 200, "duration_ms": 12.4, "request_id": "b7d0…", "level": "info", "timestamp": "…"}
```

`CORSMiddleware` adds the CORS headers. The response goes back to the browser.

### Steps 13 to 16: back in Angular

1. `HttpClient` parses the JSON and emits it from the Observable.
2. `rxResource` stores it: `request.hasValue()` becomes true and `request.value()` returns it.
   (On failure `request.error()` is set instead, see Journey 2; its "Try again" button calls
   `request.reload()`.)
3. The `computed()` signals that depend on it update: `queryRows`, `headerRows`, `scriptGroups`,
   `examples`, `variablesByName`…
4. With zoneless change detection, Angular knows exactly which signals changed and re-renders only
   this component. The template shows the overview and the seven tabs (Params, Headers, Body, Auth,
   Scripts, Examples, Variables).

---

## Journey 2: when something goes wrong

Say the user opens a link to a request that was deleted.

```
 Backend                                               Frontend
 ───────                                               ────────
 collection_service.get_request()
   raise NotFoundError("This request does not
                        exist in the collection.")
        │
        ▼
 handle_app_error()  (core/errors.py)
   → HTTP 404
     {"error": {"code": "not_found",
                "message": "This request does not exist in the collection.",
                "request_id": "b7d0…"}}
        │
        ▼
 RequestContextMiddleware logs request_finished
 with status_code 404                     ──────────►  HttpClient fails with HttpErrorResponse
                                                       rxResource: request.error() is set
                                                       computed error = toApiError(...)
                                                         → { message, requestId }
                                                       template: <app-error-message> shows the
                                                       message and "Request ID: b7d0…"
```

Key points:

- **Services raise, they never build error JSON.** Every expected error is an `AppError` subclass in
  [errors.py](backend/app/core/errors.py), each with its HTTP status and code:

  | Error class | Status | `code` |
  | --- | --- | --- |
  | `NotFoundError` | 404 | `not_found` |
  | `ContentTooLargeError` | 413 | `content_too_large` |
  | `InvalidFileError` | 422 | `invalid_file` |
  | `InvalidJsonError` | 422 | `invalid_json` |
  | `UnsupportedFormatError` | 422 | `unsupported_format` |
  | `InvalidCollectionError` | 422 | `invalid_collection` |
  | `ConfigurationError` | 500 | `configuration_error` |
  | (FastAPI input check fails) | 422 | `validation_error` |
  | (unexpected crash) | 500 | `internal_error` |

- **One error shape everywhere**, so the frontend needs only one function:
  [api-error.ts](frontend/src/app/core/api/api-error.ts) → `toApiError()`. It also handles the
  backend being down (`status 0` → "Cannot reach the backend. Check that it is running.").
- **The request ID connects the user to the logs.** If a user reports "Request ID b7d0…", a
  developer can search the logs for `"request_id": "b7d0…"` and see exactly what happened.
- **Crashes never leak internals.** An unexpected exception becomes a generic "An unexpected error
  occurred." The full stack trace goes only to the server log.

---

## Journey 3: importing a collection (a write)

The user picks a `.json` file on the Import page and clicks **Import**.

### Frontend

[import-page.ts](frontend/src/app/features/import/import-page.ts) → `submit()` calls
`CollectionsService.importFile(file)`, which wraps the file in `FormData` and sends:

```
POST /api/v1/collections/import/file
Content-Type: multipart/form-data   (field "file")
```

Here the page subscribes directly instead of using `rxResource`, because this is a one-time
action triggered by a click, not data that follows a signal. `submitting` is set to true to disable
the button and show progress.

### Backend

```
DeclaredBodySizeMiddleware      Content-Length over 2 × MAX_UPLOAD_SIZE_MB? → 413 at once
        │
routes/collections.py           import_collection_file(file, session, user, settings)
        │  read_upload()        reads the file 1 MB at a time; stops with 413 as soon as
        │                       it is over MAX_UPLOAD_SIZE_MB
        ▼
collection_import_service.import_from_file()
        │  sanitize_filename()  only *.json allowed; strips folder names
        │  decode_text()        must be UTF-8 text
        ▼
_import()
        │  asyncio.to_thread(_prepare_import)     ← runs in a worker thread so a big file does
        │                                           not block other users' requests
        │     read_collection()
        │        parse_json()                 → invalid_json   ("line 3, column 7: …")
        │        ensure_supported_format()    → unsupported_format (v1, v2.0, OpenAPI,
        │                                        environment file)
        │        validate_against_schema()    → invalid_collection (+ list of problems)
        │        name and null-character checks
        │     parse_collection()              → ParsedCollection (every folder and request)
        │     _new_items()                    → one NewCollectionItem per folder/request,
        │                                        with IDs, parent links and detect_versions()
        ▼
CollectionRepository.add(Collection(...))     INSERT INTO collections (one row)
CollectionRepository.add_items(items)         COPY INTO collection_items (all rows at once)
session.commit()                              ← everything is saved together, or nothing is
logger.info("collection_imported", collection_id=…, request_count=…, duration_ms=…)
        ▼
CollectionImportResponse  → HTTP 201 Created
{"collection": {id, name, request_count, folder_count, …}, "warnings": [...]}
```

Why some steps are done this way:

- **One transaction.** If anything fails halfway, the database is left exactly as before. You never
  get half a collection.
- **`COPY` instead of many `INSERT`s.** `COPY` loads tens of thousands of rows in under a second,
  where row-by-row `INSERT`s would take minutes.
- **No AI is involved.** Import is pure code: fast, free, and the same input always gives the same
  result.
- **Rejected imports are logged too** (`collection_import_rejected` with the reason code), but never
  with the file's contents, which may hold secrets.

### Back in the frontend

On success, `result` is set and the page shows the summary with an **Open collection** button. On
failure, `toApiError` turns the error into a message plus the list of problems, for example:

```
This is not a valid Postman Collection v2.1.
• item[0].request: must be an object
• info.schema: must be a string
```

---

## Journey 4: asking the chat about a request (a streamed answer)

The user opens a request, clicks the **chat** button and asks "Which fields are required?".

### Frontend

1. [request-chat.ts](frontend/src/app/features/request-chat/request-chat.ts) shows the question
   at once and calls `ChatService.ask(collectionId, requestId, question)`.
2. [chat.service.ts](frontend/src/app/core/chat/chat.service.ts) sends
   `POST /api/v1/collections/{id}/requests/{rid}/chat` with `{"message": "..."}`. It asks
   `HttpClient` for `observe: 'events'` and `reportDownloadProgress: true`, so it receives the
   response text **while it is still arriving**, not only at the end.

### Backend: before the answer starts

3. The route in [api_chat.py](backend/app/api/v1/routes/api_chat.py) checks the body
   (`ChatQuestion`) and calls `api_chat_service.prepare_turn`. That function:
   - finds the request in the user's collection (404 if not), with its folders;
   - calls `knowledge_service.ensure_request_indexed`: builds the request's, folders' and
     collection's documents **with secrets removed**, compares their fingerprints with the
     stored ones, and embeds (locally) and saves **only** the ones that changed;
   - calls `retrieve_request_context`: the request's main document, its folders' and the
     collection's, then the detail documents closest to the question (pgvector);
   - reads the recent messages and builds the prompt with
     [rag/prompts.py](backend/app/rag/prompts.py): rules + context + history + question.

   If anything fails here (no request, no `GEMINI_API_KEY`), the user gets a normal JSON error.

### Backend: the streamed answer

4. The route returns a `StreamingResponse` of type `text/event-stream` (Server-Sent Events).
   `api_chat_service.answer` calls Gemini with LangChain's `astream`, and each piece of text is
   sent on at once:

   ```
   event: token
   data: {"text": "The request needs "}

   event: token
   data: {"text": "**amount** and **currency**."}

   event: done
   data: {"question": {...}, "answer": {...}}
   ```

5. If Gemini is rate-limited before it sent any text, the fallback model answers instead.
   When the answer is complete, the question and the answer are saved in `chat_messages` (with
   a fresh database session, because the request's own session has finished), and the `done`
   event carries both. On failure an `error` event is sent instead and nothing is saved.

### Back in the frontend

6. `ChatService` cuts the text into events at each blank line and passes them to the panel:
   `token` events grow the answer on screen (shown as Markdown), `done` replaces it with the
   saved messages, and `error` shows the message with **Try again**.
7. Moving to another request or closing the panel unsubscribes, which cancels the HTTP request.

---

## Where the runner fits today

The status page calls `GET /api/v1/health/ready`. The backend checks the database and the runner
**at the same time**. To reach the runner it uses the client in
[clients/runner.py](backend/app/clients/runner.py), which **forwards the same `X-Request-ID`**:

```
Angular ──► backend /health/ready ──► SELECT 1 (database)
                                  └─► runner GET /health/live   (X-Request-ID: b7d0…)
```

So one ID appears in the logs of both programs. From Milestone 7 the same path will carry "run
this request" calls to the runner.
