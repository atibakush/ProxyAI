# Application: Todo List

A simple personal todo list. Users can register, log in, and manage their own tasks.

## Database Tables

### users
| Column        | Type    | Notes                              |
|---------------|---------|-------------------------------------|
| id            | INTEGER | Primary key, autoincrement         |
| username      | TEXT    | Unique, required                   |
| email         | TEXT    | Unique, required                   |
| password_hash | TEXT    | Format: `hexsalt:hexhash`          |
| created_at    | TEXT    | ISO datetime, set on insert        |

### sessions
| Column     | Type    | Notes                                     |
|------------|---------|-------------------------------------------|
| id         | INTEGER | Primary key, autoincrement                |
| user_id    | INTEGER | Foreign key → users.id                   |
| token      | TEXT    | Unique random hex string (32 bytes)       |
| expires_at | TEXT    | ISO datetime; sessions last 30 days       |
| created_at | TEXT    | ISO datetime, set on insert               |

### todos
| Column     | Type    | Notes                                     |
|------------|---------|-------------------------------------------|
| id         | INTEGER | Primary key, autoincrement                |
| title      | TEXT    | Required                                  |
| done       | INTEGER | 0 = active, 1 = complete                  |
| created_at | TEXT    | ISO datetime, set on insert               |
| user_id    | INTEGER | Foreign key → users.id                   |

All queries against `todos` **must** include `WHERE user_id = <authenticated user's id>`. Never show or modify todos belonging to other users.

---

## Password Hashing

Always hash passwords with PBKDF2-HMAC-SHA256. Use this exact pattern:

**To hash a new password:**
```python
import hashlib, os
salt = os.urandom(16).hex()
hashed = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 260000).hex()
password_hash = f"{salt}:{hashed}"
```

**To verify a password against a stored hash:**
```python
import hashlib
salt, stored = password_hash.split(':', 1)
check = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 260000).hex()
result = (check == stored)
```

---

## Session Management

**To create a session after login or registration:**
```python
import secrets
from datetime import datetime, timedelta
token = secrets.token_hex(32)
expires = (datetime.utcnow() + timedelta(days=30)).strftime('%Y-%m-%d %H:%M:%S')
db.execute('INSERT INTO sessions (user_id, token, expires_at, created_at) VALUES (?, ?, ?, datetime("now"))', [user_id, token, expires])
db.commit()
result = token
```
Then emit a `set_cookie` action: `{ "name": "session", "value": "<token>", "httponly": true, "max_age": 2592000 }`.

**To log out:**
```python
token = request['cookies'].get('session', '')
if token:
    db.execute('DELETE FROM sessions WHERE token = ?', [token])
    db.commit()
result = None
```
Then emit `set_cookie` with `max_age: 0` to clear the cookie, then redirect to `/todos/login`.

---

## Auth Check

Every protected route must verify the session before doing anything else. Use an `execute` action with this exact pattern:

```python
_token = request['cookies'].get('session', '')
_row = db.execute(
    "SELECT u.id, u.username FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ? AND s.expires_at > datetime('now')",
    [_token]
).fetchone()
result = dict(_row) if _row else None
```

- If `execute_result` is `null` → redirect to `/todos/login` (append `?next=<current path>` if useful)
- If `execute_result` is a dict → user is authenticated. Use `execute_result['id']` as `user_id` and `execute_result['username']` in the UI.

---

## Global Business Rules

- A todo title must not be blank. Reject empty or whitespace-only submissions silently by re-rendering the list.
- Completed todos are soft-flagged with done = 1; they are never hard-deleted unless the user explicitly deletes them.
- Usernames are case-insensitive for lookup but stored as entered.
- Passwords must be at least 8 characters.
- Never render a password or hash in HTML.

## Global UI Conventions

- Clean, minimal aesthetic. White background, generous spacing, subtle shadows.
- Tailwind CSS only. No custom styles.
- Full-width centered layout, max width 2xl, padded on mobile.
- Buttons use rounded corners and clear hover states.
- Destructive actions (delete) use red tones.
- Primary actions use indigo.
- No page reloads for filter changes — use plain anchor links with query params.
- Always show the total number of active (not done) items remaining at the bottom of the list.

---

## Routes

| Method | Path                  | Action                                      |
|--------|-----------------------|---------------------------------------------|
| GET    | /todos                | Redirect to /todos/list                     |
| GET    | /todos/list           | Render the todo list (auth required)        |
| POST   | /todos/list           | Create a new todo from body.title           |
| POST   | /todos/toggle         | Toggle done status for body.id              |
| POST   | /todos/delete         | Delete a todo by body.id                    |
| POST   | /todos/logout         | Destroy session, redirect to /todos/login   |

A GET /todos request should redirect to /todos/list.

## Business Rules

- On POST /todos/list: trim body.title. If blank, skip insert and re-render the list. Insert with the authenticated `user_id`.
- On POST /todos/toggle: flip done between 0 and 1 for the given id, scoped to the authenticated `user_id`.
- On POST /todos/delete: hard-delete the row with the given id, scoped to the authenticated `user_id`.
- On POST /todos/logout: delete the session, clear the cookie, redirect to /todos/login.
- After any POST (except logout), redirect to /todos/list (or /todos/list?filter=... if a filter was active via body.filter).

## Filter Behaviour

GET /todos/list accepts an optional `filter` query param:
- `active` — show only done = 0
- `done`   — show only done = 1
- anything else (or absent) — show all

## UI Description

### Layout

Full page centered column. A top bar with "Todos" on the left and "{username}'s list" with a red "Sign out" button on the right (POST `/todos/logout`). Below it, an add-todo form. Below that, filter tabs. Below that, the todo list. At the bottom, an item count.

### Add-Todo Form

A single-row form (POST /todos/list). A text input that takes up most of the width with placeholder "What needs doing?", followed by an indigo "Add" button on the right. Include a hidden input named `filter` carrying the current filter value so the redirect lands back on the same filter.

### Filter Tabs

Three pill-shaped tab links side by side: All, Active, Done. The active tab is filled indigo, inactive tabs are gray outlines. Clicking a tab sets ?filter= on /todos/list.

### Todo List

Each todo is a row with:
- A checkbox on the left. Checking or unchecking submits a small form POST /todos/toggle with the todo id and current filter.
- The todo title. If done = 1, render the title with a line-through and muted gray color.
- A red "×" delete button on the far right. Submits POST /todos/delete with the todo id and current filter.

Rows have a light border-bottom. Hover state shows a very subtle background tint.

If the list is empty for the current filter, show a centered muted message: "Nothing here."

### Item Count

Below the list, small muted text showing "X item left" (or "X items left") where X is the count of done = 0 todos belonging to the authenticated user, regardless of the current filter.
