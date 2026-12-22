# The database: tables, columns and relationships

CollectIQ stores everything in **PostgreSQL**. This guide explains every table and every column,
how the tables are linked, and the safety rules the database itself enforces.

The tables are defined twice, on purpose:

- as **Python classes** in [backend/app/models/](backend/app/models/) (SQLAlchemy models, used by
  the code), and
- as **migrations** in [backend/alembic/versions/](backend/alembic/versions/) (the steps that
  create and change the real tables).

`alembic check` (run by the tests) confirms the two always match.

---

## 1. A few database words first

| Word | Meaning |
| --- | --- |
| **Table** | Like a spreadsheet sheet: rows and columns. |
| **Row** | One record, for example one imported collection. |
| **Primary key (PK)** | The column that uniquely identifies a row. Here it is always `id`. |
| **Foreign key (FK)** | A column that points to a row in another table, for example a collection's `user_id` points to a user. The database refuses a pointer to a row that does not exist. |
| **ON DELETE CASCADE** | When the row being pointed to is deleted, the rows pointing to it are deleted automatically. |
| **Index** | A lookup structure that makes searching by a column fast, like the index at the back of a book. |
| **Constraint** | A rule the database checks on every write, for example "kind must be folder or request". |
| **NULL** | "No value". A column marked *required* (NOT NULL) can never be NULL. |
| **UUID** | A random 128-bit ID such as `3f1c2d9a-…`. Hard to guess, and can be made anywhere without asking the database. |
| **JSONB** | A column that stores a whole JSON document, in a form PostgreSQL can search. |
| **Migration** | A versioned script that changes the tables. Like a Git commit for the database structure. |

---

## 2. The tables at a glance

There are six application tables, plus one table that Alembic uses for itself. The last three
belong to the chat (Milestone 3).

```
┌────────────────────────────┐
│ users                      │
│────────────────────────────│
│ PK id            uuid      │
│    email         unique    │
│    display_name            │
│    created_at, updated_at  │
└──────────────┬─────────────┘
               │ 1
               │                 one user owns many collections
               │ N
┌──────────────▼─────────────┐
│ collections                │
│────────────────────────────│
│ PK id            uuid      │
│ FK user_id ──► users.id    │  ON DELETE CASCADE
│    name, description       │
│    postman_id              │
│    source, source_filename │
│    raw           jsonb     │  ← the current collection's own settings
│    original_json jsonb     │  ← the file as uploaded; can never change
│    created_at, updated_at  │
└──────────────┬─────────────┘
               │ 1
               │                 one collection has many folders and requests
               │ N
┌──────────────▼─────────────────────────────┐
│ collection_items                           │
│────────────────────────────────────────────│
│ PK id               uuid                   │
│ FK collection_id ──► collections.id        │  ON DELETE CASCADE
│ FK parent_id ──────► collection_items.id   │  ON DELETE CASCADE  (the folder it is in)
│    kind  (folder | request), position      │      ▲
│    name, postman_id, source_path,          │      │ a folder has many children:
│    description                             │      └─ the table points to itself
│    method, url, path        (requests)     │
│    raw              jsonb   ← source of truth for the item
│    detected_version, version_source,       │
│    version_evidence, version_assigned,     │
│    assigned_version, version (computed)    │
│    archived_at                             │
│    created_at, updated_at                  │
└────────────────────────────────────────────┘

┌────────────────────────────────────────────┐
│ knowledge_documents       (RAG documents)  │
│────────────────────────────────────────────│
│ PK id               uuid                   │
│ FK collection_id ──► collections.id        │  ON DELETE CASCADE
│ FK item_id ────────► collection_items.id   │  ON DELETE CASCADE  (NULL: the collection's own)
│    kind (collection | folder | api |       │
│          api_detail), position             │
│    title, content   (redacted text)        │
│    source_hash                             │
│    embedding        vector(384)            │  ← pgvector
│    created_at, updated_at                  │
└────────────────────────────────────────────┘

┌────────────────────────────────────────────┐
│ conversations                              │
│────────────────────────────────────────────│
│ PK id               uuid                   │
│ FK user_id ────────► users.id              │  ON DELETE CASCADE
│ FK collection_id ──► collections.id        │  ON DELETE CASCADE
│ FK item_id ────────► collection_items.id   │  ON DELETE CASCADE  (the request chatted about)
│    created_at, updated_at                  │
└──────────────┬─────────────────────────────┘
               │ 1
               │                 one conversation has many messages
               │ N
┌──────────────▼─────────────────────────────┐
│ chat_messages                              │
│────────────────────────────────────────────│
│ PK id               uuid                   │
│ FK conversation_id ► conversations.id      │  ON DELETE CASCADE
│    role (user | assistant), content        │
│    model            (answers only)         │
│    created_at                              │
└────────────────────────────────────────────┘

┌────────────────────────────┐
│ alembic_version            │   which migration the database is at
│    version_num             │
└────────────────────────────┘
```

**Relationships in words:**

- A **user** has many **collections**. Each collection belongs to exactly one user.
- A **collection** has many **items**. Each item belongs to exactly one collection.
- An **item** can have a **parent** item (the folder it is in). Top-level items have no parent
  (`parent_id` is NULL). This is how the folder tree is stored: each row points to its parent.
- A **collection** and each of its **items** can have many **knowledge documents**: short,
  redacted texts with their embeddings, used to answer chat questions.
- A **user** has at most one **conversation** per request, and a conversation has many
  **messages**.
- Deleting a user deletes their collections; deleting a collection deletes all its items; deleting
  a folder deletes everything inside it. This is what `ON DELETE CASCADE` does.

### Why store the tree as rows, not as one big JSON?

A Postman file is one big nested JSON document. CollectIQ splits it into **one row per folder or
request** when it is imported. That makes these things simple and fast:

- "Give me all `POST` requests" or "all `v2` requests" is one SQL query with an index.
- The detail view reads one request without loading the whole collection (which can be 50 MB).
- Later milestones can edit, archive, index or run a single request on its own.

The original document can still be rebuilt at any time from the rows (`assemble_collection` in
[parser.py](backend/app/postman/parser.py)).

---

## 3. Table `users`

Defined in [models/user.py](backend/app/models/user.py), created by the first migration
(`…_create_users_table_and_seed_default_user.py`).

| Column | Type | Required | What it holds |
| --- | --- | --- | --- |
| `id` | uuid | yes | Primary key. Made by Python (`uuid4`) or, if not given, by PostgreSQL (`gen_random_uuid()`). |
| `email` | varchar(320) | yes | The user's email. **Unique**: no two users can share one. 320 is the longest valid email. |
| `display_name` | varchar(200) | yes | The name shown at the bottom of the sidebar. |
| `created_at` | timestamptz | yes | When the row was created. Set by the database (`now()`). |
| `updated_at` | timestamptz | yes | When the row was last changed through the app. |

Constraints and indexes: `pk_users` (primary key), `uq_users_email` (unique email).

**The default user.** The migration inserts one user: `default@collectiq.local`, named
"Default User". CollectIQ has no login yet, so every request runs as this user
(`get_current_user` in [deps.py](backend/app/api/deps.py)). Because every collection already
has a `user_id`, adding real logins later will not need any data changes.

---

## 4. Table `collections`

Defined in [models/collection.py](backend/app/models/collection.py). One row per imported
collection.

| Column | Type | Required | What it holds |
| --- | --- | --- | --- |
| `id` | uuid | yes | Primary key. Made by the import service before saving, so items can point to it straight away. |
| `user_id` | uuid | yes | **FK → `users.id`**, ON DELETE CASCADE. The owner. Indexed (`ix_collections_user_id`) because every query filters on it. |
| `name` | text | yes | `info.name` from the file, for example "Banking API". |
| `description` | text | no | `info.description` from the file. |
| `postman_id` | text | no | `info._postman_id` from the file. **Not unique**: you may import the same collection twice. |
| `source` | varchar(16) | yes | How it arrived: `file` (uploaded) or `paste` (pasted text). A check constraint allows only these two. In Python this is the `ImportSource` enum. |
| `source_filename` | varchar(255) | no | The uploaded file's name (folder parts removed). Empty for pasted JSON. |
| `raw` | jsonb | yes | The collection's **own** JSON (`info`, `auth`, `variable`, `event`…) **without** its `item` list. Together with the items it makes up the *current* collection. |
| `original_json` | jsonb | yes | The whole file **exactly as imported**. Never changes (see the trigger below). Kept so later edits can be compared with it or undone. |
| `created_at` | timestamptz | yes | Import time. Collections are listed newest first. |
| `updated_at` | timestamptz | yes | Last change through the app. |

Constraints and indexes:

- `pk_collections`: primary key.
- `fk_collections_user_id_users`: the foreign key to `users`.
- `ck_collections_source`: `source IN ('file', 'paste')`.
- `ix_collections_user_id`: index on the owner.

### The read-only trigger on `original_json`

A **trigger** is code that the database runs automatically when something happens to a table. The
third migration (`…_add_collection_items_and_current_.py`) creates:

```sql
CREATE FUNCTION reject_original_json_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'collections.original_json is the imported original and cannot change';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER original_json_is_read_only
BEFORE UPDATE OF original_json ON collections
FOR EACH ROW EXECUTE FUNCTION reject_original_json_change();
```

So any `UPDATE` that sets `original_json` fails, even if it comes from a bug or from someone
typing SQL by hand. The rule is enforced by the database itself, not just by code we hope is
correct.

### Deferred columns

`original_json` (and `raw` in `collection_items`) can be very large. In the Python model they are
marked **deferred**: they are not loaded unless code asks for them with `undefer(...)`. This keeps
lists such as "all my collections" fast.

---

## 5. Table `collection_items`

Defined in [models/collection_item.py](backend/app/models/collection_item.py). One row for
**every folder and every request** in every collection.

### Identity and tree

| Column | Type | Required | What it holds |
| --- | --- | --- | --- |
| `id` | uuid | yes | Primary key. Made by Python during import so that children can point to their parent before anything is saved. |
| `collection_id` | uuid | yes | **FK → `collections.id`**, ON DELETE CASCADE. Indexed. |
| `parent_id` | uuid | no | **FK → `collection_items.id`** (the same table), ON DELETE CASCADE. The folder this item is in. NULL at the top level. Indexed. |
| `kind` | varchar(16) | yes | `folder` or `request` (check constraint). In Python: the `ItemKind` enum. |
| `position` | integer | yes | Order among its siblings (0, 1, 2…), so the tree shows items in the same order as Postman. |

### Copied from the item's JSON

| Column | Type | Required | What it holds |
| --- | --- | --- | --- |
| `name` | text | yes | The folder or request name. |
| `postman_id` | text | no | The item's `id` in the Postman file, if it had one. |
| `source_path` | text | no | Where the item was in the uploaded JSON, for example `item[0].item[2]`. Helps explain errors. NULL for items added later. |
| `description` | text | no | The item's description. |
| `method` | text | requests only | `GET`, `POST`… A check constraint says: **requests must have a method, folders must not.** |
| `url` | text | no | The URL as written, with `{{variables}}` left in, for example `{{baseUrl}}/v1/accounts/:id`. |
| `path` | text | no | Just the path part, for example `/v1/accounts/:id`. Used for filtering and sorting. |
| `raw` | jsonb | yes | The item's own JSON, **without its child items**. This is the **source of truth** for the item. Deferred. |

**Important rule:** `name`, `method`, `url` and `path` are **copies** of what is in `raw`, kept only
so that queries can filter and sort quickly. Whenever `raw` changes, these columns are recomputed
with the parser. They are never edited on their own.

### Versions (requests only)

How a request's API version (`v1`, `v2`…) is stored. Detection lives in
[versions.py](backend/app/postman/versions.py).

| Column | Type | Required | What it holds |
| --- | --- | --- | --- |
| `detected_version` | varchar(32) | no | What automatic detection found, for example `v2`. NULL if there was no clear evidence. |
| `version_source` | varchar(16) | no | Where it was found: `url`, `name` or `folder` (check constraint). |
| `version_evidence` | text | no | The exact text that proved it, for example the path `/api/v2/orders`, so the UI can explain *why*. |
| `version_assigned` | boolean | yes (default `false`) | `true` when a user has corrected the version by hand. |
| `assigned_version` | varchar(32) | no | The user's correction. If `version_assigned` is true and this is NULL, the user said "unknown". |
| `version` | varchar(32) | — | **Computed by the database**, never written by the app: `CASE WHEN version_assigned THEN assigned_version ELSE detected_version END`. The version in effect. All filters use this column. |

Why two sets of columns? Detection can be run again (for example after the rules improve) with
`python -m app.commands.detect_versions`. It only updates the `detected_*` columns, so a user's
correction is never lost.

### Archive

| Column | Type | Required | What it holds |
| --- | --- | --- | --- |
| `archived_at` | timestamptz | no | When the request was archived. NULL means it is visible. Archived requests are hidden from the tree, counts and (later) search and AI, but their `raw` JSON is untouched, so restoring them is instant. |

### Timestamps

| Column | Type | Required | What it holds |
| --- | --- | --- | --- |
| `created_at` | timestamptz | yes | When the row was created (import time). |
| `updated_at` | timestamptz | yes | Last change through the app, for example archiving. |

### Constraints and indexes

| Name | Kind | Purpose |
| --- | --- | --- |
| `pk_collection_items` | primary key | `id` |
| `fk_collection_items_collection_id_collections` | foreign key | item → its collection, cascade delete |
| `fk_collection_items_parent_id_collection_items` | foreign key | item → its folder, cascade delete |
| `ck_collection_items_kind` | check | `kind IN ('folder', 'request')` |
| `ck_collection_items_method_on_requests` | check | `(kind = 'request') = (method IS NOT NULL)` |
| `ck_collection_items_version_source` | check | `version_source IN ('url', 'name', 'folder')` |
| `ix_collection_items_collection_id` | index | load one collection's items fast |
| `ix_collection_items_parent_id` | index | find a folder's children, and walk up the tree |
| `ix_collection_items_collection_id_version` | index | "all `v2` requests in this collection" |

---

## 6. Table `knowledge_documents`

The texts the chat searches. They are **derived data**: everything in them comes from
`collections.raw` and `collection_items.raw`, so they can always be rebuilt. Secrets are removed
before a document is stored (see `app/rag/redaction.py`).

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `collection_id` | uuid, FK | The collection it belongs to |
| `item_id` | uuid, FK, nullable | The folder or request it describes; NULL for the collection's own document |
| `kind` | varchar(16) | `collection`, `folder`, `api` (the main document of a request) or `api_detail` (a long description, body, script or example of a request) |
| `position` | integer | Order among the documents of the same item; the main document is 0 |
| `title` | text | For example "API: Create a payment" |
| `content` | text | The redacted text the AI reads |
| `source_hash` | varchar(64) | A SHA-256 fingerprint of what the documents were built from. When it no longer matches, the item's documents are built again |
| `embedding` | vector(384) | 384 numbers describing the text's meaning, from the local `all-MiniLM-L6-v2` model. Texts with close meanings have close vectors |
| `created_at`, `updated_at` | timestamptz | When the row was created and last changed |

Constraints and indexes: a check that `kind` is one of the four values, and an index on
`(collection_id, item_id)`, the way documents are always looked up.

> **pgvector** adds the `vector` column type and distance operators. The chat finds the detail
> documents closest to a question with `embedding <=> question_vector` (cosine distance),
> only among the documents of the request being discussed, so no special vector index is needed.

## 7. Tables `conversations` and `chat_messages`

The chat history, so a conversation is still there after a page refresh.

**`conversations`**

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `user_id` | uuid, FK | Whose conversation it is |
| `collection_id` | uuid, FK, indexed | The collection |
| `item_id` | uuid, FK, nullable | The request it is about. NULL is kept for the later collection-wide chat |
| `created_at`, `updated_at` | timestamptz | `updated_at` moves with every new answer |

A partial unique index, `uq_conversations_user_id_item_id` on `(user_id, item_id) WHERE item_id IS
NOT NULL`, allows one conversation per user and request.

**`chat_messages`**

| Column | Type | Meaning |
| --- | --- | --- |
| `id` | uuid | Primary key |
| `conversation_id` | uuid, FK | The conversation |
| `role` | varchar(16) | `user` (a question) or `assistant` (an answer); a check constraint allows only these |
| `content` | text | The message as the user typed it, or the answer as Gemini wrote it |
| `model` | varchar(64), nullable | The Gemini model that wrote an answer, for example the fallback model |
| `created_at` | timestamptz | When it was asked or answered. Messages are never edited, so there is no `updated_at` |

The index `(conversation_id, created_at)` reads a conversation in order. A question and its answer
are saved together, only once the answer is complete.

## 8. Table `alembic_version`

Created and managed by **Alembic**, not by our code. It has one column, `version_num`, holding the
ID of the last migration applied (today `47cb9dd3f129`). `alembic upgrade head` compares it with
the files in `alembic/versions/` and runs the missing ones in order. You can see it with:

```bash
alembic current
```

### The migrations so far, in order

| # | File (in `backend/alembic/versions/`) | What it does |
| --- | --- | --- |
| 1 | `…_288990ef20c0_create_users_table_and_seed_default_user.py` | Creates `users`; inserts the default user |
| 2 | `…_fff3fc2e102e_create_collections_table.py` | Creates `collections` |
| 3 | `…_cb68c134d005_add_collection_items_and_current_.py` | Creates `collection_items`; adds `collections.raw` and `description`; adds the read-only trigger |
| 4 | `…_66b998e7db1a_add_request_versions_and_archive.py` | Adds the version columns, the computed `version`, `archived_at` and the version index |
| 5 | `…_47cb9dd3f129_add_knowledge_documents_and_.py` | Enables the `vector` extension (pgvector); creates `knowledge_documents`, `conversations` and `chat_messages` |

To change a table: edit the model, run `alembic revision --autogenerate -m "describe the change"`,
**read and fix** the generated file (autogenerate misses some things, such as check constraints),
then run `alembic upgrade head`.

---

## 9. Naming rules for constraints

[db/base.py](backend/app/db/base.py) gives every constraint a predictable name, so migrations are
readable and stable:

| Kind | Pattern | Example |
| --- | --- | --- |
| Primary key | `pk_<table>` | `pk_users` |
| Foreign key | `fk_<table>_<column>_<other table>` | `fk_collections_user_id_users` |
| Unique | `uq_<table>_<column>` | `uq_users_email` |
| Check | `ck_<table>_<name>` | `ck_collections_source` |
| Index | `ix_<table>_<column>` | `ix_collections_user_id` |

---

## 10. Example: how one small collection is stored

Imagine this Postman file:

```
Banking API                     (collection)
├── Accounts v1                 (folder)
│   └── GET  Get an account     /v1/accounts/:id
└── POST Create payment         /api/v2/payments
```

After import, the database holds:

**collections**

| id | user_id | name | source | raw | original_json |
| --- | --- | --- | --- | --- | --- |
| C1 | U1 (Default User) | Banking API | file | `{"info": …, "auth": …}` (no items) | the whole file |

**collection_items**

| id | collection_id | parent_id | kind | position | name | method | path | detected_version | version_source | version |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| I1 | C1 | NULL | folder | 0 | Accounts v1 | NULL | NULL | NULL | NULL | NULL |
| I2 | C1 | I1 | request | 0 | Get an account | GET | /v1/accounts/:id | v1 | url | v1 |
| I3 | C1 | NULL | request | 1 | Create payment | POST | /api/v2/payments | v2 | url | v2 |

If a user then corrects I3's version to `v3`: `version_assigned = true`, `assigned_version = 'v3'`,
and the database recomputes `version = 'v3'`. `detected_version` stays `v2`, so "Use detected
version" can bring it back.

---

## 11. Looking at the data yourself

With `psql` (installed with PostgreSQL) or any PostgreSQL client such as pgAdmin or DBeaver,
connected to the `collectiq` database:

```sql
-- every collection with its number of requests
SELECT c.name, count(i.id) FILTER (WHERE i.kind = 'request') AS requests
FROM collections c LEFT JOIN collection_items i ON i.collection_id = c.id
GROUP BY c.id ORDER BY c.created_at DESC;

-- requests per version in one collection
SELECT version, count(*) FROM collection_items
WHERE collection_id = '<collection id>' AND kind = 'request' AND archived_at IS NULL
GROUP BY version;
```

Read only. Change data through the app, so the rules in the code are always applied.
