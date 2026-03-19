from __future__ import annotations

from flask import Blueprint, jsonify
from flask_login import current_user, login_required

from services.ai_service import get_ai_insights


ai_bp = Blueprint("ai", __name__)


@ai_bp.route("/api/ai/insights", methods=["GET"])
@login_required
def ai_insights_api():
    if not current_user.setup_completed:
        return jsonify({"error": "Setup required"}), 400

    payload = get_ai_insights(current_user)
    return jsonify(payload)

