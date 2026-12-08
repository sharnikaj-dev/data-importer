"""Route registration."""

from __future__ import annotations

from flask import Flask

from .imports import health_bp, imports_bp, schemas_bp


def register_blueprints(app: Flask) -> None:
    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(schemas_bp, url_prefix="/api")
    app.register_blueprint(imports_bp, url_prefix="/api")
