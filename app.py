import os
import re
import sqlite3
from datetime import date

from flask import Flask, render_template, request, redirect, url_for, session, abort

from database.db import (
    get_db,
    init_db,
    seed_db,
    find_user_by_email,
    create_user,
    get_user_by_id,
    count_expenses_for_user,
    get_total_spent_for_user,
    get_top_category_for_user,
    get_recent_expenses_for_user,
    get_category_breakdown_for_user,
    get_expense_by_id,
    update_expense,
    delete_expense as delete_expense_row,
    ALLOWED_CATEGORIES,
)
from database.auth import hash_password, verify_password

# YYYY-MM-DD — strict, so junk like "not-a-date" or "2025-1-1" is rejected
# before it reaches the DB layer.
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Used to render "12 Apr 2025" style short dates. Kept module-scope so the
# /expenses/<id>/delete route can format its summary card the same way the
# profile table does, without re-defining the list inline.
_MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def _format_short_date(iso_date):
    """Render "YYYY-MM-DD" as "12 Apr 2025". Falls back to the input on bad data."""
    if not iso_date:
        return ""
    try:
        y, m, d = iso_date.split("-")
        return f"{int(d)} {_MONTH_NAMES[int(m) - 1][:3]} {y}"
    except (ValueError, IndexError):
        return iso_date


def _valid_date(value):
    """Return the date string if it parses as a real YYYY-MM-DD calendar date, else None."""
    if not value or not _DATE_RE.match(value):
        return None
    try:
        # Round-tripping through date(...) catches "2025-02-31" — valid format,
        # not a valid date.
        date.fromisoformat(value)
    except ValueError:
        return None
    return value


def _parse_profile_filters():
    """Read and validate the /profile query-string filters.

    Bad inputs are silently dropped (per spec) so the page still renders
    instead of 500-ing on a junk URL.
    """
    start_date = _valid_date((request.args.get("start_date") or "").strip())
    end_date = _valid_date((request.args.get("end_date") or "").strip())

    category = (request.args.get("category") or "").strip()
    if category not in ALLOWED_CATEGORIES:
        category = None

    return start_date, end_date, category


def _valid_amount(value):
    """Return a positive float amount, or None if invalid.

    Rules: must parse as a number > 0. Empty / non-numeric / negative / zero
    all return None so the caller can show a single error message.
    """
    s = (value or "").strip()
    if not s:
        return None
    try:
        amount = float(s)
    except ValueError:
        return None
    if amount <= 0:
        return None
    return amount

app = Flask(__name__)
# Override the SECRET_KEY env var in production. The dev fallback is intentionally
# obvious so it never silently leaks into a deployed environment.
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")


# ------------------------------------------------------------------ #
# Database bootstrap                                                  #
# ------------------------------------------------------------------ #
with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = (request.form.get("name") or "").strip()
    email = (request.form.get("email") or "").strip()
    password = request.form.get("password") or ""

    error = None
    if not name:
        error = "Please enter your name."
    elif not email:
        error = "Please enter your email address."
    elif not password:
        error = "Please choose a password."
    elif "@" not in email or "." not in email:
        error = "Please enter a valid email address."
    elif len(password) < 8:
        error = "Password must be at least 8 characters."
    elif find_user_by_email(email) is not None:
        error = "An account with that email already exists."
    else:
        try:
            new_id = create_user(name, email, hash_password(password))
        except sqlite3.IntegrityError:
            # Backstop for the race where two requests with the same email both
            # pass the find_user_by_email check before either insert commits.
            error = "An account with that email already exists."
        else:
            session["user_id"] = new_id
            session["user_name"] = name
            return redirect(url_for("profile"))

    return render_template("register.html", name=name, email=email, error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = (request.form.get("email") or "").strip()
    password = request.form.get("password") or ""

    error = None
    if not email:
        error = "Please enter your email address."
    elif not password:
        error = "Please enter your password."
    else:
        row = find_user_by_email(email)
        if row is None or not verify_password(password, row["password_hash"]):
            # Generic error — do not leak which field failed.
            error = "Invalid email or password."
        else:
            session["user_id"] = row["id"]
            session["user_name"] = row["name"]
            return redirect(url_for("profile"))

    return render_template("login.html", email=email, error=error)


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    return "Logout — coming in Step 3"


@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if user_id is None:
        return redirect(url_for("login"))

    user = get_user_by_id(user_id)
    if user is None:
        # Session points at a deleted user — clear and bounce to login.
        session.clear()
        return redirect(url_for("login"))

    # Format member-since as "Joined <Month> <Year>" without importing
    # datetime into the template. SQLite default is "YYYY-MM-DD HH:MM:SS".
    date_part = (user["created_at"] or "").split(" ")[0]
    year, month, _ = date_part.split("-")
    member_since = f"Joined {_MONTH_NAMES[int(month) - 1]} {year}"

    expense_count = count_expenses_for_user(user_id)
    total_spent = get_total_spent_for_user(user_id)
    top_category = get_top_category_for_user(user_id)
    recent_expenses = get_recent_expenses_for_user(user_id, limit=10)
    category_breakdown = get_category_breakdown_for_user(user_id)

    # Re-read the just-inserted filter vars and apply them to the DB helpers.
    # Done as a second pass so the same filter values drive every helper and
    # the "filtered" indicator in the template can echo the values back.
    start_date, end_date, category = _parse_profile_filters()
    filters_active = bool(start_date or end_date or category)

    expense_count = count_expenses_for_user(
        user_id, start_date=start_date, end_date=end_date, category=category
    )
    total_spent = get_total_spent_for_user(
        user_id, start_date=start_date, end_date=end_date, category=category
    )
    top_category = get_top_category_for_user(
        user_id, start_date=start_date, end_date=end_date, category=category
    )
    recent_expenses = get_recent_expenses_for_user(
        user_id, limit=10, start_date=start_date, end_date=end_date, category=category
    )
    category_breakdown = get_category_breakdown_for_user(
        user_id, start_date=start_date, end_date=end_date, category=category
    )

    # Format each row's date as "12 Apr 2025" and amount as ₹1,234.56.
    display_rows = []
    for row in recent_expenses:
        display_rows.append({
            "id": row["id"],
            "date": _format_short_date(row["date"]),
            "description": row["description"] or "—",
            "category": row["category"],
            "amount": f"₹{row['amount']:,.2f}",
        })

    breakdown_max = max((b["total"] for b in category_breakdown), default=0) or 1
    display_breakdown = [
        {
            "category": b["category"],
            "total": f"₹{b['total']:,.2f}",
            "percent": round((b["total"] / breakdown_max) * 100),
        }
        for b in category_breakdown
    ]

    return render_template(
        "profile.html",
        user=user,
        member_since=member_since,
        expense_count=expense_count,
        total_spent=f"₹{total_spent:,.2f}",
        top_category=top_category or "—",
        recent_expenses=display_rows,
        category_breakdown=display_breakdown,
        # Filter UI context — echoed into the form so values persist after submit.
        allowed_categories=ALLOWED_CATEGORIES,
        filter_start_date=start_date or "",
        filter_end_date=end_date or "",
        filter_category=category or "",
        filters_active=filters_active,
        result_count=expense_count,
    )


@app.route("/analytics")
def analytics():
    user_id = session.get("user_id")
    if user_id is None:
        return redirect(url_for("login"))
    return render_template("analytics.html")


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    # Auth + ownership in one place: any GET or POST without a valid owner
    # returns 404, NOT 403, so we never leak whether the expense exists.
    user_id = session.get("user_id")
    if user_id is None:
        return redirect(url_for("login"))

    expense = get_expense_by_id(id, user_id=user_id)
    if expense is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "edit_expense.html",
            expense=expense,
            allowed_categories=ALLOWED_CATEGORIES,
            form={},  # empty: GET uses the row's own values, not form echo
            error=None,
        )

    # POST — validate, update, redirect.
    amount_raw = (request.form.get("amount") or "").strip()
    category = (request.form.get("category") or "").strip()
    date_raw = (request.form.get("date") or "").strip()
    description = (request.form.get("description") or "").strip() or None

    amount = _valid_amount(amount_raw)
    valid_date = _valid_date(date_raw)

    error = None
    if amount is None:
        error = "Please enter a positive amount."
    elif category not in ALLOWED_CATEGORIES:
        error = "Please pick one of the seven categories."
    elif valid_date is None:
        error = "Please enter a valid date."

    if error is not None:
        # Echo the user's submitted values back so the form doesn't reset.
        # The `expense` row still drives the fallback so a partially-typed
        # submission still has a sensible display.
        return render_template(
            "edit_expense.html",
            expense=expense,
            allowed_categories=ALLOWED_CATEGORIES,
            form={
                "amount": amount_raw,
                "category": category,
                "date": date_raw,
                "description": description or "",
            },
            error=error,
        )

    # rowcount == 0 only if the row vanished between the GET and the POST
    # (e.g. concurrent delete). Treat as 404 — update_expense already
    # verified user_id in its WHERE clause.
    changed = update_expense(
        expense_id=id,
        user_id=user_id,
        amount=amount,
        category=category,
        date=valid_date,
        description=description,
    )
    if changed == 0:
        abort(404)

    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete", methods=["GET", "POST"])
def delete_expense(id):
    # Auth + ownership in one place: any GET or POST without a valid owner
    # returns 404, NOT 403, so we never leak whether the expense exists.
    user_id = session.get("user_id")
    if user_id is None:
        return redirect(url_for("login"))

    expense = get_expense_by_id(id, user_id=user_id)
    if expense is None:
        abort(404)

    if request.method == "GET":
        # Pre-format the date and amount so the template stays dumb and
        # matches the look of the row in the profile table.
        return render_template(
            "delete_expense.html",
            expense=expense,
            display_date=_format_short_date(expense["date"]),
            display_amount=f"₹{expense['amount']:,.2f}",
        )

    # POST — delete the row, then redirect to /profile.
    # rowcount == 0 only if the row vanished between the GET and the POST
    # (e.g. concurrent delete). Treat as 404 — delete_expense already
    # verified user_id in its WHERE clause.
    removed = delete_expense_row(expense_id=id, user_id=user_id)
    if removed == 0:
        abort(404)

    return redirect(url_for("profile"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
