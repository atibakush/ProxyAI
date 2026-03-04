# ProxyAI

A universal LLM proxy server. Every HTTP request is handled entirely by Claude — the proxy passes the request to the LLM, executes its JSON instructions, and returns the result. You define apps in plain Markdown. No application code required.

---

## License

MIT — free to use, modify, and distribute. If you intend to use this commercially, please reach out first at atibakush@gmail.com.

---

## Requirements

- Python 3.9+
- An Anthropic API key

---

## Setup

1. **Add your Anthropic API key.**

   Copy the example file and add your key:
   ```
   cp api.key.example api.key
   ```
   Then open `api.key` and replace the placeholder with your real key.

   Alternatively, set it as an environment variable:
   ```
   export ANTHROPIC_API_KEY=sk-ant-...
   ```

2. **Start the server:**
   ```
   python proxy.py
   ```
   Dependencies (`anthropic`, `fastapi`, `uvicorn`) are installed automatically on first run.
   The server listens on `http://localhost:8000` by default.

   To use a different port, edit the last line of `proxy.py`.

---

## Directory Structure

```
ProxyAI/
├── proxy.py          — The proxy server (never changes between apps)
├── protocol.md       — LLM instruction spec (rules the LLM follows for every request)
├── api.key.example   — Rename to api.key and add your Anthropic key
│
├── todos/            — Example app: personal todo list with auth
│   ├── root.md           App-level spec (schema, business rules, UI conventions)
│   ├── template.html     Base HTML template (Tailwind included)
│   ├── login/
│   │   └── login.md      Section spec for /todos/login routes
│   └── register/
│       └── register.md   Section spec for /todos/register routes
│
└── onlycats/         — Example app: cat social profiles with image uploads
    ├── root.md
    ├── template.html
    └── admin/
        └── admin.md
```

---

## URL Routing

The first path segment maps to an app directory. The second maps to a section within that app.

```
/todos              →  todos/root.md
/todos/login        →  todos/root.md  +  todos/login/login.md
/todos/register     →  todos/root.md  +  todos/register/register.md
/onlycats           →  onlycats/root.md
/onlycats/admin     →  onlycats/root.md  +  onlycats/admin/admin.md
```

---

## Creating a New App

1. Create a directory for your app:
   ```
   mkdir myapp
   ```

2. Write `myapp/root.md` describing your app. Include:
   - What the app does
   - Database tables (columns, types, constraints)
   - Business rules
   - UI conventions
   - A route table listing every URL and what it does

3. Optionally create section subdirectories for complex routes:
   ```
   mkdir myapp/settings
   ```
   Then write `myapp/settings/settings.md` scoped to those routes.

4. Restart the server. ProxyAI scans for app directories on startup and asks the LLM to initialise the database schema automatically.

5. Visit `http://localhost:8000/myapp/` in a browser.

That's it. The LLM handles all routing, validation, database queries, and HTML rendering based entirely on your Markdown spec.

---

## How It Works

For every HTTP request, the proxy:

1. Loads `root.md` and (if present) the section `.md` for the matched path
2. Sends the request context (method, path, query params, body, cookies) to Claude as a JSON object, with the Markdown specs as the system prompt
3. Claude responds with a JSON object containing an `actions` array
4. The proxy executes each action in order:
   - `query` — run SQL SELECT statements, return rows to the LLM
   - `schema` — inspect table structure via PRAGMA table_info
   - `execute` — run Python code (db access, hashing, session logic)
   - `set_cookie` — queue a cookie to attach to the final response
   - `html` — return an HTML response to the browser (terminal)
   - `redirect` — issue an HTTP redirect (terminal)
   - `done` — signal completion (used during schema init)
5. Non-terminal results are fed back to Claude for the next turn
6. This repeats up to 20 turns until a terminal action is reached

The LLM never sees a previous request's conversation — each HTTP request starts fresh with only the Markdown specs and the current request data.

---

## Tips

- Be explicit in your Markdown. The more precise your spec, the better the LLM behaves.
- List validation rules clearly — the LLM follows them sequentially.
- Describe the UI layout in detail; mention Tailwind classes if you have preferences.
- Add a `template.html` to your app directory to ensure Tailwind is always loaded and give the LLM a consistent base to build from.
- If you see `LLM returned invalid JSON`, the raw LLM response is shown — use it to diagnose ambiguous or contradictory instructions in your spec.
- App Markdown files are read fresh on every request, so spec edits take effect immediately without a restart.
