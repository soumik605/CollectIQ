# CollectIQ: project requirements in plain language

This page explains what CollectIQ is, who it is for and what it must do. You do not need any
programming knowledge to read it.

## The problem

Software teams build **APIs**. An API is a way for one program to ask another program for
something, for example "give me this customer's orders" or "create a new payment".

To test their APIs, many teams use an app called **Postman**. In Postman they save each API call
as a **request**, and group requests into **folders** inside a **collection**. A collection can be
exported as one file (a JSON file).

Over time, collections become hard to work with:

- They grow to hundreds or thousands of requests, in deeply nested folders.
- It is hard to find "the request that cancels an order", or to see which version of an API a
  request belongs to.
- New team members do not know what each request needs: which headers, which login details,
  which values in the body.
- When a request fails, people do not know why or how to fix it.

## The solution

CollectIQ is a web app that acts like an assistant for a Postman collection. You give it your
collection file once, and then you can:

1. **Browse** every folder and request in a clear, fast tree.
2. **Understand** each request: its address, settings, login method, body and examples.
3. **Search** in everyday language: "where do I refund a payment?" *(planned)*
4. **Chat** with an AI about one request *(works now)* or the whole collection *(planned)*
5. **Change** requests with the AI's help, always after you approve each change *(planned)*
6. **Generate code** in Python, JavaScript and Ruby for a request *(planned)*
7. **Run** a request, or the whole collection, and see the results *(planned)*

## Who uses it

| Person | What they want |
| --- | --- |
| A developer joining a team | To understand the team's APIs quickly without asking colleagues |
| A developer fixing a bug | To see exactly what a failing request sends, and get help understanding errors |
| A tester | To run requests and collections and inspect the answers |
| A team lead | To keep the collection tidy: group versions, archive old requests, export a clean file |

## What it must do (by stage)

The work is split into eight **milestones**. Each one adds features that build on the previous ones.

### Milestone 1: bring a collection in (done)

- The user can **upload** a collection file or **paste** its contents.
- Only Postman Collection **v2.1** files are accepted. Anything else is rejected with a clear message
  that says what to do (for example "export the collection again and choose Collection v2.1").
- A broken or wrong file must never damage collections already saved.
- The app keeps an **untouched copy** of the original file, so later changes can be compared with
  it or undone.
- Very large collections (tens of thousands of requests, 50 MB files) must import in seconds.

### Milestone 2: explore and organise (done)

- Show the collection's name, description, import date and number of requests.
- Show folders and requests as a tree in the same order as in Postman, with folders that open
  and close.
- Filter by HTTP method (GET, POST, …), by folder and by API version; sort by name or method.
- Open any request to see everything about it in tabs: Params, Headers, Body, Auth, Scripts,
  Examples and Variables.
- Show where settings come from. For example: "this request uses the login settings of its
  folder 'Admin'".
- Show "Required" or "Optional" next to a field **only** when the collection says so. Never guess.
- Hide passwords and tokens until the user clicks "Show".
- Detect each request's **API version** (v1, v2…) from clear evidence only: the web address, the
  request's name or its folder's name. Always say where the version came from, and let the user
  correct it.
- **Archive** a request to hide it without deleting it, and **restore** it later.

### Milestone 3: search and AI chat (in progress)

- **Done:** chat with the AI about one request, in a side panel on the request. Answers use only
  that request, its folders and its collection. When the collection does not say something, the
  AI says so, and general advice is clearly marked "General suggestion". Passwords and tokens
  are removed before anything is sent to the AI. The conversation is saved.
- Search requests in everyday language.
- Chat with the AI about the whole collection. Answers must be based on the collection, not
  invented.
- Exact questions ("how many POST requests are there?") are answered from the database, not by
  the AI.

### Milestone 4: change the collection safely

- The AI may **suggest** changes, but nothing changes until the user approves it.
- The user can edit by hand, see the history of changes, undo them, and download the updated
  collection as a file Postman can open again.

### Milestone 5: code examples

- Generate working example code in Python, JavaScript and Ruby from the real request.

### Milestone 6: environments and login settings

- Manage Development, Staging and Production settings (for example a different server address for
  each).
- Configure common login types: Bearer token, Basic (user name and password) and API key.

### Milestone 7: run requests

- Run one request and inspect the answer.
- Run a whole collection, one request after another, with controls to stop it.
- Ask for confirmation before running anything against **Production**.

### Milestone 8: make it reliable and release it

- Full testing, security checks and the setup needed to put the app on a real server.

## Rules that must always hold

These rules protect the user's data and trust:

1. **The saved collection is the truth.** Everything shown on screen comes from the user's own
   collection, never from a guess.
2. **The AI never rewrites the whole collection.** It may only suggest specific, small changes,
   which the app checks before the user approves them.
3. **Secrets stay private.** Passwords, tokens and keys are never sent to the AI and never written
   to logs.
4. **The full collection is never sent to the AI**, only the few requests a question needs.
5. **The user is always in control.** AI changes, and runs against Production, need the user's
   approval first.

## What is not included

- File formats other than Postman Collection v2.1 (such as OpenAPI files or Postman environment
  files).
- Reading API documentation from websites.
- Multiple user accounts and logins. Today there is one built-in user, "Default User". Real
  sign-in can be added later without large changes.

## What you need to run it

To run CollectIQ on a computer you need:

| Item | Why |
| --- | --- |
| Windows 10/11 or macOS | Either works |
| **PostgreSQL** (a database program) with the **pgvector** add-on | Stores the imported collections, and the texts the AI chat searches |
| **Python 3.13** (installed for you by the `uv` tool) | Runs the backend, the part that stores and reads data |
| **Node.js** 22.22 or newer | Runs the web page (frontend) and the runner |
| A web browser | To use the app at http://localhost:4200 |
| A Gemini API key | For the AI chat. Everything else works without it |

Step-by-step instructions are in [Setup and run](02-setup-and-run.md).
