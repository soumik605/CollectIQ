# Setup and run CollectIQ (Windows and macOS)

This guide takes you from an empty computer to CollectIQ running in your browser. Every step shows
the command for **macOS** and for **Windows**. Follow the steps in order.

CollectIQ is three programs that run side by side, plus a database:

| Program | Folder | Language | Address when running |
| --- | --- | --- | --- |
| Frontend (the web page) | `frontend/` | Angular (TypeScript) | http://localhost:4200 |
| Backend (the API) | `backend/` | Python (FastAPI) | http://localhost:8000 |
| Runner (runs requests from M7) | `runner/` | Node.js (Fastify) | http://localhost:4000 |
| Database | installed on your computer | PostgreSQL | port 5432 |

There is no Docker. Everything runs directly on your computer.

---

## 1. Install the tools (once per computer)

### What each tool is for

| Tool | Why you need it |
| --- | --- |
| **Git** | To download the project and track changes |
| **PostgreSQL 16 or newer** | The database where collections are stored |
| **pgvector** | A PostgreSQL extension that stores and searches embeddings (lists of numbers that describe what a text means). The chat uses it to find the parts of a request that fit a question |
| **uv** | A Python tool. It installs Python 3.13 for you, creates the project's **virtual environment** and installs the Python packages into it |
| **Node.js 22.22+ (or 24.15+, or 26+)** with npm | Runs the Angular frontend and the runner |
| A code editor | VS Code is a good choice |

> **What is a virtual environment?** Python packages are normally installed for the whole
> computer, so two projects that need different versions of a package would clash. A **virtual
> environment** (often called a "venv") is a private folder of packages for one project. Here it
> is `backend/.venv`. It is a bit like `node_modules` in an Angular project: each project has its
> own. The `.venv` folder is not saved in Git; you create it on your computer in step 3.

### macOS

Install [Homebrew](https://brew.sh) first if you do not have it, then in **Terminal**:

```bash
brew install git postgresql@17 uv node@24
brew services start postgresql@17      # starts the database now and at every login
```

If `node --version` does not work afterwards, follow the hint Homebrew printed about adding
`node@24` to your PATH, or install Node.js from https://nodejs.org (choose the LTS version).

### Windows

1. **Git**: download and install from https://git-scm.com/download/win (the default options are
   fine).
2. **PostgreSQL**: download the installer from https://www.postgresql.org/download/windows/
   (version 16 or 17). During installation:
   - choose a **password** for the `postgres` user and **write it down**. You need it in step 2.
   - keep the port as **5432**.
   - you do not need "Stack Builder" at the end.
3. **Node.js**: download the **LTS** installer from https://nodejs.org and install it.
4. **uv**: open **PowerShell** and run:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

5. **Close PowerShell and open a new one**, so it finds the new programs.
6. Allow PowerShell to run the virtual environment's activation script (once per computer):

   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
   ```

### pgvector: the vector search extension

pgvector must be built for **your** PostgreSQL version. Install it after PostgreSQL.

**macOS.** Homebrew's `pgvector` package only fits Homebrew's newest PostgreSQL. With
`postgresql@18` or newer, `brew install pgvector` is enough. With `postgresql@17`, build it
yourself (Xcode's command line tools are needed; macOS offers to install them if they are
missing):

```bash
cd /tmp
git clone --depth 1 --branch v1.0.0 https://github.com/pgvector/pgvector.git
cd pgvector
export PG_CONFIG=/opt/homebrew/opt/postgresql@17/bin/pg_config
make
make install
```

**Windows.** Install **Visual Studio Build Tools** with the "Desktop development with C++"
workload (https://visualstudio.microsoft.com/downloads/). Then open **x64 Native Tools Command
Prompt for VS** *as administrator* and run (change `17` to your PostgreSQL version):

```bat
set "PGROOT=C:\Program Files\PostgreSQL\17"
cd %TEMP%
git clone --depth 1 --branch v1.0.0 https://github.com/pgvector/pgvector.git
cd pgvector
nmake /F Makefile.win
nmake /F Makefile.win install
```

You do not need to enable the extension yourself: the migrations run
`CREATE EXTENSION IF NOT EXISTS vector` in each database.

### Check the tools (both systems)

```bash
git --version
uv --version        # 0.13 or newer
node --version      # v22.22 or newer
npm --version
psql --version      # PostgreSQL 16 or newer
```

On Windows, if `psql` is not found, that is fine: it lives in
`C:\Program Files\PostgreSQL\17\bin`. You do not need it to run CollectIQ.

---

## 2. Get the project and create the `.env` file

Get the project folder (for example with `git clone <address> CollectIQ`) and open a terminal in
it. All commands below start from this folder, the **project root**, unless they say otherwise.

The `.env` file holds settings such as the database address and, later, secret keys. It is never
saved in Git. Create it from the example:

```bash
# macOS
cp .env.example .env
```

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```

Open `.env` in your editor and set the two database addresses. The format is:

```
postgresql+asyncpg://USER:PASSWORD@localhost:5432/DATABASE_NAME
```

- **macOS with Homebrew**: the user is your macOS user name and there is no password:

  ```
  DATABASE_URL=postgresql+asyncpg://your-mac-user-name@localhost:5432/collectiq
  TEST_DATABASE_URL=postgresql+asyncpg://your-mac-user-name@localhost:5432/collectiq_test
  ```

- **Windows**: the user is `postgres` and the password is the one you chose while installing:

  ```
  DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/collectiq
  TEST_DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/collectiq_test
  ```

  If your password contains special characters such as `@`, `:` or `/`, replace them with their
  URL codes (`@` → `%40`, `:` → `%3A`, `/` → `%2F`).

Leave the other values as they are.

**For the chat**, set `GEMINI_API_KEY` to a key from Google AI Studio
(https://aistudio.google.com/apikey). Without it, everything else works and the chat panel says
that chat is not set up. Never commit this key: `.env` is ignored by Git.

> The first chat question downloads the small embedding model `all-MiniLM-L6-v2` (about 90 MB)
> into your user's Hugging Face cache. That first answer takes a little longer; later ones do
> not, and no internet is needed for embeddings after that.

> **Careful:** the **test** database (`collectiq_test`) is **wiped** every time the backend tests
> run. Never point `TEST_DATABASE_URL` at a database whose data you want to keep.

---

## 3. Set up the backend and its virtual environment

```bash
cd backend
uv sync
```

`uv sync` does three things:

1. downloads Python 3.13 if your computer does not have it,
2. creates the virtual environment in `backend/.venv`,
3. installs the exact package versions listed in `backend/uv.lock` (FastAPI, SQLAlchemy, pytest…).

Now **activate** the virtual environment. Activating means "in this terminal, use the Python and
the tools inside `.venv`":

```bash
# macOS
source .venv/bin/activate
```

```powershell
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

```bat
:: Windows (Command Prompt, if you use it instead of PowerShell)
.venv\Scripts\activate.bat
```

Your prompt now starts with the environment's name in brackets. Check it:

```bash
python --version     # Python 3.13.x
```

Every new terminal starts **without** the environment. Activate it again whenever you open a new
terminal for the backend. To leave it, type `deactivate`.

> **Two ways to run backend commands.** With the environment activated you type commands directly,
> for example `alembic upgrade head`. Without activating, you can put `uv run` in front instead:
> `uv run alembic upgrade head`. Both use the same `.venv`. This guide uses the activated way.

> If uv prints a warning that `VIRTUAL_ENV` "does not match the project environment", another
> environment (for example from Anaconda or pyenv) is active. Run `deactivate` (or
> `conda deactivate`) and try again.

### Create the databases and tables

Still in `backend/` with the environment activated:

```bash
python -m scripts.create_databases     # creates "collectiq" and "collectiq_test" if missing
alembic upgrade head                   # creates the tables (runs the migrations)
```

You should see `Created database 'collectiq'.` (or `already exists`) and a few
`Running upgrade …` lines.

> **What is a migration?** The database's tables are described by small Python files in
> `backend/alembic/versions/`. `alembic upgrade head` runs the ones your database has not had
> yet, in order. Run it again whenever you pull new code that adds a migration.

---

## 4. Install the runner and frontend packages

These are Node.js projects, so they use `npm`. Open a terminal in the project root:

```bash
cd runner
npm ci
cd ../frontend
npm ci
```

`npm ci` installs the exact versions from `package-lock.json` into each folder's `node_modules`.
It works the same on macOS and Windows.

---

## 5. Run everything

### macOS: one command

From the project root:

```bash
make dev
```

This runs `scripts/dev.sh`, which starts all three programs together and prints their addresses.
**Ctrl+C** stops all three. (`make dev` uses `uv run`, so you do not need to activate the
environment for it.)

### Windows (or macOS, if you prefer): three terminals

`make` and bash scripts are not available on Windows by default, so start each program in its own
terminal window. Keep all three windows open while you use the app.

**Terminal 1: backend**

```powershell
cd backend
.venv\Scripts\Activate.ps1          # macOS: source .venv/bin/activate
uvicorn --factory app.main:create_app --reload --reload-dir app --port 8000
```

**Terminal 2: runner**

```powershell
cd runner
npm run dev
```

**Terminal 3: frontend**

```powershell
cd frontend
npm start
```

The frontend takes a little while to build the first time. When it says it is ready, continue.

`--reload` (backend), `--watch` (runner) and `ng serve` (frontend) all restart automatically when
you save a file, so you rarely need to restart anything by hand.

### Open the app

| Address | What you see |
| --- | --- |
| http://localhost:4200 | **The app.** Start here |
| http://localhost:4200/status | Live health of the backend, database and runner |
| http://localhost:8000/api/v1/docs | The backend's interactive API documentation (Swagger). You can try every endpoint from here |
| http://localhost:4000/health/live | The runner's health check |

### Try it

1. Go to **Import collection** in the left menu.
2. Upload one of the example files in the project's `samples/` folder, for example
   `samples/4-hard-banking-payments.postman_collection.json`.
3. Click **Open collection**, then click any request in the tree.
4. Click the **chat** button at the top right of the request and ask, for example, "Which fields
   are required?" (needs `GEMINI_API_KEY`).

### Stop everything

Press **Ctrl+C** in each terminal (or once, for `make dev`). Type `deactivate` to leave the
virtual environment. PostgreSQL keeps running in the background; that is normal.

---

## 6. Tests and code checks

Backend (in `backend/`, environment activated):

```bash
pytest                 # all backend tests (needs PostgreSQL; wipes the TEST database)
ruff check .           # code style and likely bugs
ruff format --check .  # formatting
mypy                   # type checking
```

Runner and frontend:

```bash
cd runner && npm test && npm run lint
cd frontend && npm test && npm run lint
```

On macOS, `make test` and `make lint` run all of these at once, and `make format` fixes formatting
automatically.

> **Git pre-commit hook (optional).** `make install` also installs a hook that checks your code
> before every commit. The hook calls `make`, so on Windows only install it if you have `make`
> (for example from [Chocolatey](https://chocolatey.org): `choco install make`). Without the hook,
> run the checks above yourself before committing.

---

## 7. Everyday commands

| Task | macOS | Windows |
| --- | --- | --- |
| Start everything | `make dev` | three terminals (step 5) |
| Apply new migrations after pulling code | `make migrate` | `cd backend`, activate, `alembic upgrade head` |
| Install new packages after pulling code | `make install` | `cd backend; uv sync`, then `npm ci` in `runner` and `frontend` |
| Add a Python package | `cd backend && uv add <package>` | same |
| Create a migration after changing a model | `cd backend && uv run alembic revision --autogenerate -m "what changed"` | same |
| Detect API versions again (after changing the rules) | `cd backend && uv run python -m app.commands.detect_versions` | same |
| See all `make` commands | `make` | — |

---

## 8. Common problems

| Problem | Fix |
| --- | --- |
| `uv`, `node` or `npm` "is not recognized" / "command not found" | Close the terminal and open a new one. On Windows, check that the installer finished |
| PowerShell: "running scripts is disabled on this system" | Run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once |
| `password authentication failed for user "postgres"` | The password in `.env` is wrong, or has special characters that need URL codes (step 2) |
| `connection refused` on port 5432 | PostgreSQL is not running. macOS: `brew services start postgresql@17`. Windows: open **Services** and start `postgresql-x64-17` |
| Backend says "The default user is missing. Run the database migrations." | Run `alembic upgrade head` in `backend/` |
| `Missing .env file` | Create it (step 2) in the **project root**, not inside `backend/` |
| "Address already in use" / port 4200, 8000 or 4000 busy | An old copy is still running. Close it, or restart the computer |
| The page shows "Cannot reach the backend" | The backend terminal is not running or shows an error. Read the last lines in that terminal |
| Requests from the page fail with a CORS error in the browser console | Open the app at exactly `http://localhost:4200`. That address must be in `CORS_ORIGINS` in `.env` |
| `npm ci` fails with an engine error | Your Node.js is too old. Install the current LTS from https://nodejs.org |
| `ModuleNotFoundError: No module named 'app'` | Run backend commands from inside the `backend/` folder |
| Imported collections show no API versions | Run `uv run python -m app.commands.detect_versions` in `backend/` |
| `alembic upgrade head` fails with `extension "vector" is not available` | pgvector is not installed for this PostgreSQL version. Follow "pgvector" in step 1 |
| Chat says "AI chat is not set up" | Set `GEMINI_API_KEY` in `.env`, then restart the backend |
| Chat says Gemini is busy | The free tier allows only a few requests a minute. Wait a minute and click **Try again** |
| The first chat answer is slow, or fails offline | The embedding model is being downloaded (once). Check the internet connection |
