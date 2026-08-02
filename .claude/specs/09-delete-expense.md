# Spec: Delete Expense

## Overview
This feature lets a logged-in user permanently delete one of their existing expenses. A small "Delete" link/button is exposed next to the existing "Edit" link on each row of the recent transactions table on `/profile`. Clicking it opens a confirmation page at `/expenses/<id>/delete` (rendered via GET) that asks the user to confirm — confirmation is required because deletion is destructive and there is no undo. Submitting the confirmation form (POST) deletes the row and redirects back to `/profile` so the user sees the updated list. Users can only delete expenses they own; any attempt to delete someone else's expense returns 404 (do not leak that the expense exists). This is step 9 of the Spendly roadmap and assumes step 8 (edit expense) is shipping the same per-row action pattern.

## Depends on
- Step 1: Database setup (`expenses` table with `id`, `user_id`)
- Step 2: Registration (user accounts)
- Step 3: Login + Logout (session)
- Step 4: Profile page UI (recent transactions table — this is where the Delete link lives)
- Step 5: Profile backend connection (recent-expenses query must include `id`)
- Step 8: Edit expense (the `get_expense_by_id(id, user_id)` helper and the per-row action pattern in `profile.html` — copy that look and feel)

## Routes
- `GET /expenses/<int:id>/delete` — render a confirmation page showing the expense's details (date, description, category, amount) and a confirm-cancel form; 404 if the expense does not exist or is owned by another user; logged-in only
- `POST /expenses/<int:id>/delete` — delete the row owned by the logged-in user and redirect to `/profile`; 404 if the expense does not exist or is owned by another user; logged-in only

No new routes beyond these two.

## Database changes
No database changes. Reuse the existing `expenses` table. The `expenses` rows are removed with `DELETE` — no soft-delete column is added in this step.

## Templates
- **Create:** `templates/delete_expense.html` — extends `base.html`, links `static/css/delete_expense.css`, contains the confirmation page
  - Header echoing the expense being deleted (e.g. "Delete this expense?" with the date + description + amount as context)
  - A `<form method="post">` with a single "Yes, delete" submit button
  - A "Cancel" link back to `/profile` (discards the delete)
  - No inline confirmation JS — confirmation is a full-page form, not a `confirm()` dialog
- **Modify:** `templates/profile.html` — add a "Delete" link/button in the existing `profile-tx-actions` cell of each row in the recent-transactions table, immediately after the existing Edit link. Link to `url_for('delete_expense', id=tx.id)`.

## Files to change
- `app.py` — replace the `/expenses/<int:id>/delete` stub route with:
  - GET handler: redirect to `/login` if not logged in → 404 if expense missing or owned by another user (reuse `get_expense_by_id(id, user_id=user_id)`) → render `delete_expense.html` with the row's details
  - POST handler: same ownership check → run a `DELETE` (via a new `delete_expense` helper in `database/db.py`) → redirect to `/profile`
- `database/db.py` — add a new helper:
  - `delete_expense(expense_id, user_id)` — run `DELETE FROM expenses WHERE id = ? AND user_id = ?` and commit; the `AND user_id = ?` clause is a defence-in-depth so a bug in the route layer cannot delete someone else's row. Returns the rowcount so the route can treat `rowcount == 0` as 404.
- `templates/profile.html` — add the Delete link to each recent-transactions row

## Files to create
- `templates/delete_expense.html` — the confirmation page (described above)
- `static/css/delete_expense.css` — page-specific styles (header, summary card, confirm-cancel button row); all colours via CSS variables from `style.css`

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs — use raw sqlite3 via `get_db()`
- Parameterised queries only — never string-format SQL
- The ownership check MUST be enforced in two places: (1) when reading the row to render the confirmation page, (2) inside the `DELETE` `WHERE` clause itself
- Do not leak whether an expense exists when it belongs to another user — return 404, not 403
- All templates extend `base.html` and use `url_for()` for every internal link
- Use CSS variables from `style.css` — never hardcode hex values
- The `delete_expense` helper returns the rowcount so the route can treat a zero rowcount as 404 (mirrors `update_expense` from step 8)
- Reuse `get_expense_by_id(id, user_id=user_id)` from `database/db.py` for the ownership check on the GET path
- The confirmation page is a normal HTML form — no JS required, no `confirm()` dialog
- After a successful delete, redirect to `/profile` (no flash message required — the row simply disappears from the table)
- The "Delete" link in the profile table must use `url_for('delete_expense', id=tx.id)` — never a hardcoded path
- Style the "Yes, delete" submit as a destructive action (use the existing danger/red CSS variable) so it is visually distinct from the neutral Edit link

## Definition of done
- [ ] `GET /expenses/<id>/delete` for an expense owned by the logged-in user returns 200 and a confirmation page showing that row's date, description, category, and amount
- [ ] `POST /expenses/<id>/delete` for an expense owned by the logged-in user deletes the row and redirects to `/profile`; the row no longer appears in the recent transactions table and the stats update accordingly
- [ ] `POST /expenses/<id>/delete` is the only path that actually deletes — `GET` alone must NOT delete
- [ ] `GET /expenses/<id>/delete` for an expense owned by a different user returns 404
- [ ] `POST /expenses/<id>/delete` for an expense owned by a different user returns 404 (and does NOT delete the row)
- [ ] `GET` or `POST` to `/expenses/999999/delete` (no such id) returns 404
- [ ] `GET /expenses/<id>/delete` while logged out redirects to `/login`
- [ ] `POST /expenses/<id>/delete` while logged out redirects to `/login`
- [ ] Each row in the profile recent-transactions table has a "Delete" link that takes the user to the right confirmation page
- [ ] The confirmation page has a "Cancel" link that returns the user to `/profile` without deleting
- [ ] No hex colour values appear in `delete_expense.html` or `delete_expense.css`
- [ ] All internal links use `url_for()`
- [ ] `delete_expense` cannot remove a row owned by a different user even if called directly
