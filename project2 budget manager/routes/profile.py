from __future__ import annotations

import os
from datetime import date
from decimal import Decimal, InvalidOperation

from flask import Blueprint, current_app, jsonify, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_required
from werkzeug.datastructures import FileStorage
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from extensions import db
from models import (
    ExpenseEntry,
    ExpenseCategory,
    STATUS_PENDING,
    STATUS_PAID,
)
from services.calendar_service import compute_cycle_bounds, generate_recurring_entries_for_cycle


profile_bp = Blueprint("profile", __name__)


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


@profile_bp.route("/profile", methods=["GET"])
@login_required
def profile_page():
    if not current_user.setup_completed:
        return redirect(url_for("setup.setup_page"))
    return render_template("profile.html")


@profile_bp.route("/uploads/profile_images/<path:filename>", methods=["GET"])
@login_required
def profile_image(filename: str):
    # Use the configured profile directory from config.py
    upload_dir = current_app.config.get("PROFILE_IMAGE_DIR") or os.path.join(current_app.root_path, "uploads", "profile_images")
    return send_from_directory(upload_dir, filename)


@profile_bp.route("/api/profile", methods=["GET"])
@login_required
def api_get_profile():
    return jsonify(
        {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "age": current_user.age,
            "job": current_user.job,
            "salary": float(current_user.salary or 0),
            "salary_credit_date": current_user.salary_credit_date,
            "previous_month_remaining": float(current_user.previous_month_remaining or 0),
            "total_amount_in_account": float(current_user.total_amount_in_account or 0),
            "profile_image_url": (
                url_for("profile.profile_image", filename=os.path.basename(current_user.profile_image_path))
                if current_user.profile_image_path
                else None
            ),
        }
    )


@profile_bp.route("/api/profile/update", methods=["PUT"])
@login_required
def api_update_profile():
    data = request.get_json(silent=True) or {}

    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    age_raw = data.get("age")
    job = (data.get("job") or "").strip()

    if not name or not email:
        return jsonify({"error": "Name and email are required"}), 400

    # Email uniqueness (exclude current user)
    from models import User

    existing = User.query.filter(User.email == email, User.id != current_user.id).first()
    if existing:
        return jsonify({"error": "Email already in use"}), 400

    try:
        age_int = int(age_raw) if age_raw is not None and str(age_raw).strip() != "" else None
    except ValueError:
        age_int = None

    current_user.name = name
    current_user.email = email
    current_user.age = age_int
    current_user.job = job or None
    db.session.commit()
    return jsonify({"ok": True})


@profile_bp.route("/api/profile/update-financials", methods=["PUT"])
@login_required
def api_update_financials():
    data = request.get_json(silent=True) or {}

    salary = _parse_decimal(data.get("salary"))
    credit_day = data.get("salary_credit_date")
    previous_remaining = _parse_decimal(data.get("previous_month_remaining"))
    total = _parse_decimal(data.get("total_amount_in_account"))

    if salary is None or previous_remaining is None or credit_day is None:
        return jsonify({"error": "Missing required financial fields"}), 400

    try:
        credit_day_int = int(credit_day)
    except ValueError:
        return jsonify({"error": "Invalid credit day"}), 400

    if total is None:
        total = previous_remaining + salary

    current_user.salary = salary
    current_user.salary_credit_date = credit_day_int
    current_user.previous_month_remaining = previous_remaining
    current_user.total_amount_in_account = total
    db.session.commit()

    # Best-effort: regenerate recurring entries for the current cycle window.
    try:
        start, end = compute_cycle_bounds(credit_day_int, ref=date.today())
        ExpenseEntry.query.filter(
            ExpenseEntry.user_id == current_user.id,
            ExpenseEntry.created_from == "RECURRING",
            ExpenseEntry.date >= start,
            ExpenseEntry.date < end,
        ).delete(synchronize_session=False)
        db.session.commit()
        generate_recurring_entries_for_cycle(current_user, start, end)
        db.session.commit()
    except Exception:
        # Don't block profile updates if regeneration fails.
        pass

    return jsonify({"ok": True})


@profile_bp.route("/api/profile/upload-image", methods=["POST"])
@login_required
def api_upload_image():
    if "image" not in request.files:
        return jsonify({"error": "Missing image file"}), 400

    file: FileStorage = request.files["image"]
    if not file or not file.filename:
        return jsonify({"error": "Invalid file"}), 400

    filename = secure_filename(file.filename)
    if not filename:
        return jsonify({"error": "Invalid filename"}), 400

    profile_dir = current_app.config.get("PROFILE_IMAGE_DIR")
    if not profile_dir:
        profile_dir = os.path.join(current_app.root_path, "uploads", "profile_images")

    os.makedirs(profile_dir, exist_ok=True)

    # Keep a stable filename per user.
    _, ext = os.path.splitext(filename)
    ext = ext.lower() if ext else ""
    saved_name = f"user_{current_user.id}{ext}"
    save_path = os.path.join(profile_dir, saved_name)
    file.save(save_path)

    current_user.profile_image_path = os.path.join("uploads", "profile_images", saved_name)
    db.session.commit()

    return jsonify({"ok": True, "profile_image_url": url_for("profile.profile_image", filename=saved_name)})


@profile_bp.route("/api/auth/change-password", methods=["POST"])
@login_required
def api_change_password():
    data = request.get_json(silent=True) or {}
    old_password = data.get("old_password") or ""
    new_password = data.get("new_password") or ""

    if not old_password or not new_password:
        return jsonify({"error": "Missing old_password or new_password"}), 400

    if not check_password_hash(current_user.password_hash, old_password):
        return jsonify({"error": "Old password is incorrect"}), 400

    current_user.password_hash = generate_password_hash(new_password)
    db.session.commit()
    return jsonify({"ok": True})

