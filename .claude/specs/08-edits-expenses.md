# Spec: Edit Expense

## Overview
This feature lets a logged-in user edit one of their existing expenses in place — change the amount, category, date, or description — and save the changes back to the database. A small "Edit" link/button is exposed on each row of the recent transactions table on `/profile`; clicking it opens a pre-filled form at `/expenses/<id>/edit`. Submitting the form persists the new values and redirects back to `/profile` so the user sees the updated row. Users can only edit expenses they own; any attempt to edit someone else's expense returns 404 (do not leak that the expense exists). This is step 8 of the Spendly roadmap and assumes step 7 (add expense) is already shipping its form / route pattern.

## Depends on
- Step 1: Database setup (`expenses` table with user_id, amount, category, date, description)
- Step 2: Registration (user accounts)
- Step 3: Login + Logout (session)
- Step 4: Profile page UI (table of recent transactions — this is where the Edit link lives)
- Step 5: Profile backend connection (recent-expenses query must include `id`)
- Step 6: Filter profile page (filter form UI is reused as the form-field pattern reference)
- Step 7: Add expense (form layout, validation, error rendering — copy the same look and feel)

## Routes
- `GET /expenses/<int:id>/edit` — render the edit form pre-filled with the current values for the given expense; 404 if the expense does not exist or is owned by another user; logged-in only
- `POST /expenses/<int:id>/edit` — validate the submitted fields, update the row, redirect to `/profile`; on validation failure, re-render the form with the submitted values and an error message; 404 if the expense does not exist or is owned by another user; logged-in only

No new routes beyond these two.

## Database changes
No database changes. Reuse the existing `expenses` table.

## Templates
- **Create:** `templates/edit_expense.html` — extends `base.html`, links `static/css/edit_expense.css`, contains the edit form
  - Form fields pre-filled with the current row's values: amount, category (select of the 7 allowed categories), date, description
  - Same validation messages as the add-expense form (mirror step 7 wording)
  - Submit button labelled "Save changes" — submits to `/expenses/<id>/edit` via POST
  - Cancel link back to `/profile` (discards the edit)
- **Modify:** `templates/profile.html` — add an `Edit` link/button at the end of each row in the recent-transactions table linking to `url_for('edit_expense', id=tx.id)`

## Files to change
- `app.py` — replace the `/expenses/<int:id>/edit` stub route with:
  - GET handler: 404 if not logged in → 404 if expense missing or owned by another user → render `edit_expense.html` with the current row as the initial values
  - POST handler: same ownership check; read and validate `amount`, `category`, `date`, `description` from `form`; on error, re-render with `error` and the submitted values; on success, run an `UPDATE` and redirect to `/profile`
- `database/db.py` — add a new helper:
  - `get_expense_by_id(expense_id, user_id=None)` — return the row by id; if `user_id` is provided, restrict to that owner so the route can do the ownership check in a single query
  - `update_expense(expense_id, user_id, amount, category, date, description)` — run `UPDATE expenses SET ... WHERE id = ? AND user_id = ?` and commit; the `AND user_id` clause is a defence-in-depth so a bug in the route layer cannot update someone else's row

## Files to create
- `templates/edit_expense.html` — the edit form (described above)
- `static/css/edit_expense.css` — page-specific styles (form layout, error banner, button row); all colours via CSS variables from `style.css`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — use raw sqlite3 via `get_db()`
- Parameterised queries only — never string-format SQL
- The ownership check MUST be enforced in two places: (1) when reading the row to render the form, (2) inside the `UPDATE` `WHERE` clause itself
- Do not leak whether an expense exists when it belongs to another user — return 404, not 403
- All templates extend `base.html` and use `url_for()` for every internal link
- Use CSS variables from `style.css` — never hardcode hex values
- Reuse `ALLOWED_CATEGORIES` from `database/db.py` for the category `<select>` and the validation check
- Reuse the `_DATE_RE` / `_valid_date` helpers from `app.py` for date validation (or move them to `db.py` if the edit route needs them)
- Reuse the same amount-validation rule as step 7 (positive number, two decimals allowed)
- The form is a normal HTML form — no JS required
- After a successful update, redirect to `/profile` with a flash message (or just plain redirect — match whatever step 7 does)
- The "Edit" link in the profile table must use `url_for('edit_expense', id=tx.id)` — never a hardcoded path

## Definition of done
- [ ] `GET /expenses/<id>/edit` for an expense owned by the logged-in user returns 200 and a form pre-filled with that row's values
- [ ] `POST /expenses/<id>/edit` with valid fields updates the row and redirects to `/profile`; the new values appear in the recent transactions table
- [ ] `POST /expenses/<id>/edit` with an invalid amount (e.g. `-5`, `abc`, empty) re-renders the form with an error message and the user's other submitted values preserved
- [ ] `POST /expenses/<id>/edit` with an unknown category re-renders with the same error pattern
- [ ] `POST /expenses/<id>/edit` with a malformed date re-renders with an error and the other fields preserved
- [ ] `GET` or `POST` to `/expenses/<id>/edit` for an expense owned by a different user returns 404
- [ ] `GET` or `POST` to `/expenses/999999/edit` (no such id) returns 404
- [ ] `GET /expenses/<id>/edit` while logged out redirects to `/login`
- [ ] Each row in the profile recent-transactions table has an "Edit" link that takes the user to the right form
- [ ] After saving, the user lands on `/profile` and the updated row is visible in the table
- [ ] No hex colour values appear in `edit_expense.html` or `edit_expense.css`
- [ ] All internal links use `url_for()`
- [ ] `update_expense` cannot change a row owned by a different user even if called directly
