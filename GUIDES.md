# CollectIQ guides

These guides explain the CollectIQ project from the ground up. They are written for someone who:

- has built Angular apps before,
- knows the ideas behind LangChain (prompts, LLMs, embeddings, RAG) in theory,
- is new to Python web backends, databases or this codebase.

No question is too basic. Read them in this order:

| # | Guide | Read it when you want to… |
| --- | --- | --- |
| 1 | [Project requirements (plain language)](01-project-requirements.md) | understand **what** CollectIQ is and **why** it exists. No coding knowledge needed |
| 2 | [Setup and run (Windows and macOS)](02-setup-and-run.md) | install everything and start the app on your computer |
| 3 | [Project structure](03-project-structure.md) | know what every folder and file is for, and how they connect |
| 4 | [How a request travels](04-request-flow.md) | follow one click in the browser all the way to the database and back |
| 5 | [Database](05-database.md) | see every table, column and relationship |
| 6 | [Python models](06-python-models.md) | see every Python class that holds data, and which layer uses it |
| 7 | [How the API chat works](07-chat-feature.md) | understand the RAG chat in depth: documents, redaction, embeddings, retrieval, the prompt, the Gemini call, retries, streaming and saving |

The full product plan, milestone by milestone, is in [docs/project-plan.pdf](docs/project-plan.pdf).

## Words used in these guides

| Word | Meaning |
| --- | --- |
| **Frontend** | The Angular app you see in the browser (`frontend/`). Runs on port 4200 |
| **Backend** | The Python API server (`backend/`). Runs on port 8000. Stores and reads data |
| **Runner** | A small Node.js server (`runner/`). Will run API requests for the user from Milestone 7. Runs on port 4000 |
| **API** | A set of URLs the frontend calls to get or change data, such as `GET /api/v1/collections` |
| **Endpoint** | One of those URLs together with its HTTP method (GET, POST, …) |
| **Postman collection** | A JSON file exported from the Postman app. It lists API requests, grouped in folders |
| **Request** (in a collection) | One saved API call in the collection, such as "GET /orders" |
| **Folder** (in a collection) | A group of requests (and other folders) inside a collection |
| **Database** | PostgreSQL. It keeps everything the user imported, even after a restart |
| **Table / row / column** | A database table is like a spreadsheet: rows are records, columns are fields |
| **Migration** | A small Python file that changes the database structure (adds a table or column) |
| **Virtual environment** | A private folder of Python packages for one project, so projects do not clash |
| **Milestone (M1, M2…)** | A stage of the project plan. M1 and M2 are done; M3 (search and AI chat) is in progress: chat about one request works |
| **RAG** | "Retrieval-augmented generation": before asking the AI, find the few pieces of text that answer the question and send only those with it |
| **Embedding** | A list of numbers that describes what a text means. Texts with close meanings get close numbers, which is how the chat finds the right pieces |
