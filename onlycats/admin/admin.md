# Section: Admin

Allows managing cat profiles. No authentication required (demo only).

## Routes

| Method | Path                    | Action                                          |
|--------|-------------------------|-------------------------------------------------|
| GET    | /onlycats/admin         | Show cat list + add form                        |
| POST   | /onlycats/admin         | Save new cat, redirect to /onlycats/admin       |
| POST   | /onlycats/admin/delete  | Delete a cat by id, redirect to /onlycats/admin |
| GET    | /onlycats/admin/edit    | Show edit form for a cat (query param: id)      |
| POST   | /onlycats/admin/edit    | Save edited cat, redirect to /onlycats/admin    |

---

## GET /onlycats/admin

Query all cats ordered by created_at DESC. Render a page with two sections:

1. **Existing cats table** — columns: Photo (img tag h-10 w-10 object-cover rounded), Name, Description (truncated to 60 chars), Loves, Actions (indigo "Edit" link → `/onlycats/admin/edit?id={id}`, red "Delete" button → POST `/onlycats/admin/delete` with hidden input `id`).
2. **Add a Cat form** below the table.

If no cats exist, skip the table and show only the add form.

## POST /onlycats/admin

Body fields: `name`, `description`, `image` (uploaded file object).

Validate:
1. `name` blank → re-render page with error "Name is required."
2. `description` blank → re-render page with error "Description is required."
3. `image` missing or not a dict → re-render page with error "Please upload an image."

If valid: INSERT into `cats` (`name`, `description`, `image_path = body['image']['url']`, `loves = 0`, `created_at = datetime('now')`). Redirect to `/onlycats/admin`.

## POST /onlycats/admin/delete

Body: `id` — cat id to delete.

DELETE the row with that id. Redirect to `/onlycats/admin`.

## GET /onlycats/admin/edit

Query param: `id`.

Query the cat by id. If not found, redirect to `/onlycats/admin`. Render edit form pre-filled with name and description. No image re-upload — existing image_path is kept on save.

## POST /onlycats/admin/edit

Body: `id`, `name`, `description`.

Validate: name and description not blank (show error on edit form if invalid).

If valid: UPDATE `cats` SET name=?, description=? WHERE id=?. Redirect to `/onlycats/admin`.

---

## UI

All pages use the template shell (inner content only, no `<html>`/`<head>`/`<body>`).

### Admin page (GET /onlycats/admin)

- Heading "Admin" with a "← Back to gallery" link on the right (text-sm text-gray-400, href `/onlycats`).
- **Cats table** (if cats exist): dark card (bg-gray-900 rounded-lg overflow-hidden mb-8). Table with columns: Photo | Name | Description | Loves | Actions. Each row: thumbnail img, name, description truncated, loves count, Edit link (text-indigo-400 hover:text-indigo-300) and Delete button (text-red-400 hover:text-red-300, small form POST to `/onlycats/admin/delete` with hidden `id`).
- **Add a Cat** card (bg-gray-900 rounded-lg p-6 max-w-lg):
  - Heading "Add a Cat"
  - Name input, description textarea (rows 3), file input (accept "image/*")
  - Inline red error if present
  - Full-width indigo "Add Cat" button
  - Form: method="post" enctype="multipart/form-data"

### Edit page (GET /onlycats/admin/edit)

Centered card (max-w-lg bg-gray-900 rounded-lg p-6):
- Heading "Edit Cat"
- Name input pre-filled (name="name")
- Description textarea pre-filled (name="description", rows 3)
- Hidden input name="id" with cat id
- Indigo "Save Changes" button (full width)
- Inline red error if present
- "← Back to admin" link → `/onlycats/admin`
- Form: method="post" action="/onlycats/admin/edit"
