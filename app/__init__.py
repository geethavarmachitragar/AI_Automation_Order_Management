from flask import Flask, g, jsonify
from app.config import CONFIG_MAP
from app.extensions import db
from app.routes.auth_utils import load_current_user


def create_app(config_name: str = "development") -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    cfg_cls = CONFIG_MAP.get(config_name, CONFIG_MAP["development"])
    app.config.from_object(cfg_cls)

    db.init_app(app)

    # Import models so SQLAlchemy registers metadata
    from app import models  # noqa: F401

    @app.before_request
    def _inject_user():
        load_current_user()

    @app.context_processor
    def _template_globals():
        return {
            "current_user": g.get("current_user"),
            "currency": app.config.get("CURRENCY", "USD"),
            "llm_provider": app.config.get("LLM_PROVIDER", "demo"),
            "email_enabled": app.config.get("ENABLE_EMAIL_NOTIFICATIONS", False),
            "n8n_enabled": app.config.get("ENABLE_N8N_WEBHOOK", False),
        }

    from app.routes.pages import pages_bp
    from app.routes.auth_api import auth_bp
    from app.routes.catalog_api import catalog_bp
    from app.routes.chat_api import chat_bp
    from app.routes.orders_api import orders_bp
    from app.routes.admin_api import admin_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)

    @app.get("/api/health")
    def health():
        return jsonify({
            "ok": True,
            "service": "MetalWorks Conversational AI Order Management System",
            "llm_provider": app.config.get("LLM_PROVIDER", "demo"),
        })

    return app
