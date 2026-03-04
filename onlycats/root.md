# Application: Only Cats

A gallery of cat profiles. Visitors can browse cats and show their love. Admins can add new cats via an upload form.

## Database Tables

### cats
| Column      | Type    | Notes                              |
|-------------|---------|-------------------------------------|
| id          | INTEGER | Primary key, autoincrement         |
| name        | TEXT    | Cat's name, required               |
| description | TEXT    | Short bio, required                |
| image_path  | TEXT    | URL path to uploaded image         |
| loves       | INTEGER | Love count, default 0              |
| created_at  | TEXT    | ISO datetime, set on insert        |

---

## Routes

| Method | Path         | Action                                          |
|--------|--------------|-------------------------------------------------|
| GET    | /onlycats        | Show the cat gallery                            |
| POST   | /onlycats/love   | AJAX: increment love count, return JSON         |

---

## GET /onlycats

Query all cats ordered by created_at DESC. Render the gallery page.

## POST /onlycats/love

This is an AJAX endpoint called via `fetch()` from the gallery page.

- Body (JSON): `{ "id": <cat_id> }`
- Increment `loves` by 1 for the given cat id using an execute action.
- Return a `json` action with `{ "id": <cat_id>, "loves": <new_count> }`.
- Do not return html or redirect — return json only.

---

## Global UI Conventions

- The page template provides the HTML shell, dark background, header, and `loveCat()` JavaScript. Do not re-render these.
- Output only the inner content that goes inside the `{{content}}` slot.
- Tailwind CSS only. No custom styles.
- Cat cards use a consistent aspect ratio for images (object-cover, fixed height).
- Love button shows ❤️ followed by the count. On click it calls `loveCat(id)` which is already defined in the template.
- No login required for browsing or loving.

---

## UI Description

### Gallery Grid

Responsive grid: 1 column on mobile, 2 on sm, 3 on lg. Each card:
- Cat photo: full-width, fixed height (h-48), object-cover, rounded-t-lg.
- Card body (bg-gray-900, rounded-b-lg, p-4):
  - Cat name in bold white text.
  - Description in small gray text (text-gray-400), 2-line clamp (overflow-hidden).
  - Love button: `<button onclick="loveCat({id})" class="...">❤️ <span id="love-count-{id}">{loves}</span></button>`

If no cats exist yet, show a centered muted message: "No cats yet. Add one in the admin panel."
