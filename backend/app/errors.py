"""Shared API error type and Flask error handlers."""

from __future__ import annotations

from typing import Any

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "bad_request",
        details: Any | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


def register_error_handlers(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        payload: dict[str, Any] = {"error": error.message, "code": error.code}
        if error.details is not None:
            payload["details"] = error.details
        return jsonify(payload), error.status_code

    @app.errorhandler(413)
    def handle_too_large(_error):
        max_mb = app.config["MAX_UPLOAD_MB"]
        return (
            jsonify(
                {
                    "error": f"File exceeds the {max_mb} MB upload limit.",
                    "code": "file_too_large",
                }
            ),
            413,
        )

    @app.errorhandler(404)
    def handle_not_found(_error):
        return jsonify({"error": "Resource not found.", "code": "not_found"}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        return jsonify({"error": "Method not allowed.", "code": "method_not_allowed"}), 405

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        return (
            jsonify({"error": error.description, "code": "http_error"}),
            error.code or 500,
        )

    @app.errorhandler(Exception)
    def handle_unexpected(error: Exception):
        if app.config.get("TESTING"):
            raise error
        app.logger.exception("Unhandled application error")
        return jsonify({"error": "Internal server error.", "code": "internal_error"}), 500
