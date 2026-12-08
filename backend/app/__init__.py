"""Flask application factory for the self-serve data importer."""

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify
from flask_cors import CORS

from .config import Config
from .db import init_db
from .errors import register_error_handlers
from .routes import register_blueprints


def create_app(config_overrides: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    origins = app.config.get("CORS_ORIGINS", "*")
    if isinstance(origins, str):
        origins = [origin.strip() for origin in origins.split(",") if origin.strip()]
    CORS(app, resources={r"/api/*": {"origins": origins or "*"}})

    init_db(app)
    register_blueprints(app)
    register_error_handlers(app)

    @app.get("/")
    def index():
        return jsonify(
            {
                "service": "data-importer-api",
                "version": "1.0.0-phase1",
                "docs": "/api/health",
            }
        )

    return app
