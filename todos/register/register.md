# Section: Register

Handles new account registration for the Todo app.

## Routes

| Method | Path             | Action                                      |
|--------|------------------|---------------------------------------------|
| GET    | /todos/register  | Show the registration form                  |
| POST   | /todos/register  | Validate, create account, set session       |

## GET /todos/register

1. Check if a valid session cookie already exists (query sessions JOIN users as per root.md auth check pattern). If so, redirect to `params.next` if present, otherwise `/todos/list`.
2. Otherwise render the registration form, preserving `params.next` in a hidden input named `next`.

## POST /todos/register

Body fields: `username`, `email`, `password`, `password_confirm`, `next` (optional redirect destination).

Validate in order, re-rendering the form with the first error found (preserve `next` on each re-render):

1. `username` is blank → "Username is required."
2. `email` is blank or missing `@` → "A valid email is required."
3. `password` shorter than 8 characters → "Password must be at least 8 characters."
4. `password` != `password_confirm` → "Passwords do not match."
5. Username already taken (case-insensitive) → "That username is already taken."
6. Email already registered → "That email is already registered."

If all valid:
1. Hash the password using the pattern from root.md.
2. Insert into `users`.
3. Create a session for the new user (see root.md Session Management).
4. Emit `set_cookie` for the session token.
5. Redirect to `body.next` if present and starts with `/`, otherwise `/todos/list`.

## UI

A centered card (max width md, white, on gray-100 background) with:
- Heading: "Create an account"
- Username input (type text, name `username`)
- Email input (type email, name `email`)
- Password input (type password, name `password`)
- Confirm password input (type password, name `password_confirm`)
- Hidden input `next` carrying the value of `params.next` (if present)
- Inline error message area (shown in red if there is an error)
- Full-width indigo "Create account" submit button
- Link below the form: "Already have an account? Sign in" → `/todos/login` (append `?next=<next>` if next is present)
