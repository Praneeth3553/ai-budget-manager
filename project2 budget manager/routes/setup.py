from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from extensions import db
from models import ExpenseCategory, ExpenseEntry, STATUS_PENDING
from services.calendar_service import compute_cycle_bounds, generate_recurring_entries_for_cycle


setup_bp = Blueprint("setup", __name__)

PREDEFINED_CATEGORIES = [
    "Food",
    "Rent",
    "Travel",
    "EMIs",
    "Bills",
    "Groceries",
    "Utilities",
    "Transport",
    "Entertainment",
    "Healthcare",
    "Savings",
]


def _parse_decimal(s: str | None) -> Decimal | None:
    if s is None:
        return None
    s = str(s).strip()
    if not s:
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


@setup_bp.route("/setup", methods=["GET"])
@login_required
def setup_page():
    if current_user.setup_completed:
        return redirect(url_for("main.dashboard_page"))
    return render_template("setup.html", predefined_categories=PREDEFINED_CATEGORIES)


@setup_bp.route("/setup", methods=["POST"])
@login_required
def setup_submit():
    if current_user.setup_completed:
        return redirect(url_for("main.dashboard_page"))

    name = (request.form.get("name") or "").strip()
    age = (request.form.get("age") or "").strip()
    job = (request.form.get("job") or "").strip()

    salary = _parse_decimal(request.form.get("salary"))
    salary_credit_date = (request.form.get("salary_credit_date") or "").strip()
    previous_month_remaining = _parse_decimal(request.form.get("previous_month_remaining"))
    total_amount_in_account = _parse_decimal(request.form.get("total_amount_in_account"))

    if not name or salary is None or not salary_credit_date or previous_month_remaining is None:
        return render_template("setup.html", predefined_categories=PREDEFINED_CATEGORIES, error="Please fill all required fields."), 400

    try:
        salary_credit_date_int = int(salary_credit_date)
    except ValueError:
        return render_template("setup.html", predefined_categories=PREDEFINED_CATEGORIES, error="Invalid salary credit date."), 400

    if total_amount_in_account is None:
        total_amount_in_account = previous_month_remaining + salary

    try:
        age_int = int(age) if age else None
    except ValueError:
        age_int = None

    categories_json = request.form.get("categories_json") or "[]"
    try:
        categories_payload = json.loads(categories_json)
    except json.JSONDecodeError:
        categories_payload = []

    if not isinstance(categories_payload, list) or len(categories_payload) == 0:
        return render_template(
            "setup.html",
            predefined_categories=PREDEFINED_CATEGORIES,
            error="Please add at least one expense category.",
        ), 400

    # Update user profile + financials
    current_user.name = name
    current_user.age = age_int
    current_user.job = job
    current_user.salary = salary
    current_user.salary_credit_date = salary_credit_date_int
    current_user.previous_month_remaining = previous_month_remaining
    current_user.total_amount_in_account = total_amount_in_account

    # Replace categories (first-time setup but keep safe behavior).
    ExpenseCategory.query.filter_by(user_id=current_user.id).delete()
    db.session.commit()

    for item in categories_payload:
        cat_name = (item.get("name") or "").strip()
        expected_amount = _parse_decimal(str(item.get("expected_amount") or "") or None)
        frequency = item.get("frequency")
        specific_day = item.get("specific_day")  # stored as string or None
        is_predefined = bool(item.get("is_predefined", False))

        if not cat_name or expected_amount is None or not frequency:
            continue

        db.session.add(
            ExpenseCategory(
                user_id=current_user.id,
                name=cat_name,
                expected_amount=expected_amount,
                frequency=frequency,
                specific_date=str(specific_day).strip() if specific_day not in (None, "", []) else None,
                is_predefined=is_predefined,
            )
        )

    db.session.commit()

    # Generate the initial cycle entries.
    start, end = compute_cycle_bounds(current_user.salary_credit_date, ref=date.today())

    ExpenseEntry.query.filter(
        ExpenseEntry.user_id == current_user.id,
        ExpenseEntry.created_from == "RECURRING",
        ExpenseEntry.date >= start,
        ExpenseEntry.date < end,
    ).delete(synchronize_session=False)
    db.session.commit()

    generate_recurring_entries_for_cycle(current_user, start, end)
    db.session.commit()

    current_user.setup_completed = True
    db.session.commit()

    return redirect(url_for("main.dashboard_page"))

