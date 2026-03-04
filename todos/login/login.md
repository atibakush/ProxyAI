# Section: Login

Handles login for the Todo app.

## Routes

| Method | Path          | Action                                      |
|--------|---------------|---------------------------------------------|
| GET    | /todos/login  | Show the login form                         |
| POST   | /todos/login  | Authenticate and set session cookie         |

## GET /todos/login

1. Check if a valid session cookie already exists (query sessions JOIN users as per root.md auth check pattern). If so, redirect to `params.next` if present, otherwise `/todos/list`.
2. Otherwise render the login form, preserving `params.next` in a hidden input named `next`.

## POST /todos/login

Body fields: `username`, `password`, `next` (optional redirect destination).

1. Look up the user by username (case-insensitive: `LOWER(username) = LOWER(?)`).
2. If no user found → re-render the form with error: "Invalid username or password." (preserve `next`).
3. Verify the password against `users.password_hash` using the verification pattern from root.md.
4. If password wrong → re-render the form with error: "Invalid username or password." (preserve `next`).
5. If correct:
   - Create a new session (see root.md Session Management).
   - Emit `set_cookie` for the session token.
   - Redirect to `body.next` if present and starts with `/`, otherwise `/todos/list`.

## UI

A centered card (max width md, white, on gray-100 background) with:
- Heading: "Sign in to your account"
- Username input (type text, name `username`)
- Password input (type password, name `password`)
- Hidden input `next` carrying the value of `params.next` (if present)
- Inline error message area (shown in red if there is an error)
- Full-width indigo "Sign in" submit button
- Link below the form: "Don't have an account? Register" → `/todos/register` (append `?next=<next>` if next is present)
