import os

from flask import Flask, jsonify, redirect, render_template, url_for
from flask_login import current_user
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from extensions import db, login_manager
from models import User


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)

    # Enable behind-proxy deployments without breaking session cookies.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return User.query.get(int(user_id))
        except Exception:
            return None

    @app.route("/health")
    def health():
        return jsonify({"ok": True})

    @app.route("/")
    def index():
        if current_user.is_authenticated:
            if current_user.setup_completed:
                return redirect(url_for("main.dashboard_page"))
            return redirect(url_for("setup.setup_page"))
        return render_template("landing_placeholder.html")

    # Register app routes
    from routes.auth import auth_bp
    from routes.setup import setup_bp
    from routes.main import main_bp
    from routes.calendar import calendar_bp
    from routes.expenses import expenses_bp
    from routes.analytics import analytics_bp
    from routes.category_insights import category_insights_bp
    from routes.ai import ai_bp
    from routes.profile import profile_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(setup_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(category_insights_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(profile_bp)

    # Create tables automatically for the initial scaffold.
    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="127.0.0.1", port=port, debug=True)

