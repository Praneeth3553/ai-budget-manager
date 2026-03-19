from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from extensions import db
from models import (
    ExpenseCategory,
    ExpenseEntry,
    STATUS_NOT_PAID,
    STATUS_NOT_REQUIRED,
    STATUS_PAID,
    STATUS_PENDING,
)


expenses_bp = Blueprint("expenses", __name__)

VALID_STATUSES = {STATUS_PAID, STATUS_NOT_PAID, STATUS_NOT_REQUIRED, STATUS_PENDING}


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


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


@expenses_bp.route("/add-expense", methods=["GET"])
@login_required
def add_expense_page():
    if not current_user.setup_completed:
        return redirect(url_for("setup.setup_page"))
    return render_template("add_expense.html", categories=current_user.categories)


@expenses_bp.route("/edit-expenses", methods=["GET"])
@login_required
def edit_expenses_page():
    if not current_user.setup_completed:
        return redirect(url_for("setup.setup_page"))
    return render_template("edit_expenses.html", categories=current_user.categories)


@expenses_bp.route("/api/expenses", methods=["POST"])
@login_required
def create_expense_entry():
    if not current_user.setup_completed:
        return jsonify({"error": "Setup required"}), 400

    data = request.get_json(silent=True) or {}
    entry_date = _parse_date(data.get("date"))
    amount = _parse_decimal(data.get("amount"))
    status = data.get("status") or STATUS_PENDING

    if entry_date is None or amount is None or amount < 0 or status not in VALID_STATUSES:
        return jsonify({"error": "Invalid payload"}), 400

    category_id = data.get("category_id")
    custom_category_name = (data.get("custom_category_name") or "").strip() or None

    if category_id in ("", None):
        category_id_int = None
    else:
        try:
            category_id_int = int(category_id)
        except ValueError:
            category_id_int = None

    if category_id_int is not None:
        # Validate category belongs to user.
        cat = ExpenseCategory.query.filter_by(id=category_id_int, user_id=current_user.id).first()
        if not cat:
            return jsonify({"error": "Invalid category"}), 400
    else:
        category_id_int = None

    if category_id_int is None and not custom_category_name:
        return jsonify({"error": "Custom category name required when category_id is empty."}), 400

    entry = ExpenseEntry(
        user_id=current_user.id,
        category_id=category_id_int,
        custom_category_name=custom_category_name if category_id_int is None else None,
        date=entry_date,
        amount=amount,
        status=status,
        created_from="CUSTOM",
    )
    db.session.add(entry)
    db.session.commit()
    return jsonify(entry.to_dict()), 201


@expenses_bp.route("/api/expenses/<int:entry_id>", methods=["PUT"])
@login_required
def update_expense_entry(entry_id: int):
    entry = ExpenseEntry.query.filter_by(id=entry_id, user_id=current_user.id).first()
    if not entry:
        return jsonify({"error": "Not found"}), 404

    data = request.get_json(silent=True) or {}

    if "date" in data:
        d = _parse_date(data.get("date"))
        if d is None:
            return jsonify({"error": "Invalid date"}), 400
        entry.date = d

    if "amount" in data:
        amt = _parse_decimal(data.get("amount"))
        if amt is None or amt < 0:
            return jsonify({"error": "Invalid amount"}), 400
        entry.amount = amt

    if "status" in data:
        status = data.get("status")
        if status not in VALID_STATUSES:
            return jsonify({"error": "Invalid status"}), 400
        entry.status = status

    if "category_id" in data:
        category_id = data.get("category_id")
        custom_category_name = (data.get("custom_category_name") or "").strip() or None

        if category_id in ("", None):
            category_id_int = None
        else:
            try:
                category_id_int = int(category_id)
            except ValueError:
                category_id_int = None

        if category_id_int is not None:
            cat = ExpenseCategory.query.filter_by(id=category_id_int, user_id=current_user.id).first()
            if not cat:
                return jsonify({"error": "Invalid category"}), 400
            entry.category_id = category_id_int
            entry.custom_category_name = None
        else:
            entry.category_id = None
            if not custom_category_name:
                # Keep existing custom name if it exists.
                if not entry.custom_category_name:
                    return jsonify({"error": "Custom category name required."}), 400
            else:
                entry.custom_category_name = custom_category_name

    db.session.commit()
    return jsonify(entry.to_dict())

