from __future__ import annotations

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required


main_bp = Blueprint("main", __name__)


@main_bp.route("/dashboard", methods=["GET"])
@login_required
def dashboard_page():
    if not current_user.setup_completed:
        return redirect(url_for("setup.setup_page"))
    return render_template("dashboard.html")


@main_bp.route("/monthly-balance", methods=["GET"])
@login_required
def monthly_balance_page():
    if not current_user.setup_completed:
        return redirect(url_for("setup.setup_page"))
    return render_template("monthly_balance.html")


@main_bp.route("/settings", methods=["GET"])
@login_required
def settings_page():
    if not current_user.setup_completed:
        return redirect(url_for("setup.setup_page"))
    return render_template("settings.html")

