from __future__ import annotations

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash, generate_password_hash

from models import User
from extensions import db


auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/auth/login", methods=["GET"])
def login_page():
    return render_template("auth_login.html")


@auth_bp.route("/auth/login", methods=["POST"])
def login_post():
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    user = User.query.filter_by(email=email).first()
    if not user or not check_password_hash(user.password_hash, password):
        return render_template("auth_login.html", error="Invalid email or password."), 400

    login_user(user)
    if not user.setup_completed:
        return redirect(url_for("setup.setup_page"))
    return redirect(url_for("main.dashboard_page"))


@auth_bp.route("/auth/signup", methods=["GET"])
def signup_page():
    return render_template("auth_signup.html")


@auth_bp.route("/auth/signup", methods=["POST"])
def signup_post():
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    if not email or not password:
        return render_template("auth_signup.html", error="Email and password are required."), 400

    if User.query.filter_by(email=email).first():
        return render_template("auth_signup.html", error="Email already exists."), 400

    user = User(
        email=email,
        password_hash=generate_password_hash(password),
        setup_completed=False,
    )
    db.session.add(user)
    db.session.commit()

    login_user(user)
    return redirect(url_for("setup.setup_page"))


@auth_bp.route("/auth/logout", methods=["POST", "GET"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login_page"))


@auth_bp.route("/api/auth/me", methods=["GET"])
@login_required
def me():
    return jsonify(
        {
            "id": current_user.id,
            "email": current_user.email,
            "name": current_user.name,
            "setup_completed": current_user.setup_completed,
        }
    )

