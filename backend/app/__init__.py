from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)
load_dotenv(PROJECT_ROOT / "backend" / ".env", override=False)

from flask import Flask, g, request
from flask_jwt_extended.exceptions import CSRFError
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from app.api.v1 import api_v1
from app.config import get_config
from app.extensions import cors, db, jwt, limiter, migrate
from app.platforms.registry import load_connectors
from app.utils.errors import AppError
from app.utils.http import error_payload, initialize_request_id, request_id, success


def create_app(config_object=None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object or get_config())
    _validate_configuration(app)

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=True,
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-TOKEN", "X-Request-ID", "Idempotency-Key"],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    limiter.init_app(app)

    for folder in ("media", "thumbnails", "temp"):
        Path(app.config["STORAGE_ROOT"], folder).mkdir(parents=True, exist_ok=True)

    from app import models  # noqa: F401

    load_connectors()
    app.register_blueprint(api_v1)
    _register_jwt_errors(app)
    _register_http_hooks(app)

    if app.config["SCHEDULER_ENABLED"] and not app.testing:
        from app.workers.scheduler import start_scheduler

        start_scheduler(app)
    return app


def _validate_configuration(app: Flask) -> None:
    missing = []
    if not app.config.get("SECRET_KEY"):
        missing.append("SECRET_KEY")
    if not app.config.get("JWT_SECRET_KEY"):
        missing.append("JWT_SECRET_KEY")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        missing.append("DATABASE_URL")
    if missing:
        raise RuntimeError(f"Missing required environment configuration: {', '.join(missing)}")
    if app.config.get("ENV") == "production":
        if not app.config.get("TOKEN_ENCRYPTION_KEY"):
            missing.append("TOKEN_ENCRYPTION_KEY")
        if not app.config.get("JWT_COOKIE_SECURE"):
            raise RuntimeError("JWT_COOKIE_SECURE must be true in production.")
        if app.config["SQLALCHEMY_DATABASE_URI"].startswith("sqlite"):
            raise RuntimeError("Production requires the MySQL DATABASE_URL.")
        if missing:
            raise RuntimeError(f"Missing required environment configuration: {', '.join(missing)}")


def _register_jwt_errors(app: Flask) -> None:
    @jwt.unauthorized_loader
    def unauthorized(reason):
        return error_payload("AUTHENTICATION_REQUIRED", reason), 401

    @jwt.invalid_token_loader
    def invalid(reason):
        return error_payload("INVALID_TOKEN", "The authentication session is invalid."), 401

    @jwt.expired_token_loader
    def expired(header, payload):
        return error_payload("SESSION_EXPIRED", "The authentication session has expired."), 401

    @app.errorhandler(CSRFError)
    def csrf_error(exc):
        return error_payload("CSRF_VALIDATION_FAILED", "The CSRF token is missing or invalid."), 403


def _register_http_hooks(app: Flask) -> None:
    @app.before_request
    def before_request():
        initialize_request_id()

    @app.after_request
    def after_request(response):
        response.headers["X-Request-ID"] = request_id()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        if request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.errorhandler(AppError)
    def app_error(exc: AppError):
        response = error_payload(exc.code, exc.message, exc.details)
        if exc.retryable:
            response["error"]["retryable"] = True
        if exc.retry_after is not None:
            response["error"]["retry_after"] = exc.retry_after
        from flask import jsonify

        result = jsonify(response)
        result.status_code = exc.status_code
        if exc.retry_after is not None:
            result.headers["Retry-After"] = str(exc.retry_after)
        return result

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(exc):
        from flask import jsonify

        return jsonify(error_payload("FILE_TOO_LARGE", "The uploaded file exceeds the configured size limit.")), 413

    @app.errorhandler(HTTPException)
    def http_error(exc: HTTPException):
        from flask import jsonify

        code = (exc.name or "HTTP_ERROR").upper().replace(" ", "_")
        return jsonify(error_payload(code, exc.description)), exc.code

    @app.errorhandler(Exception)
    def unexpected(exc: Exception):
        from flask import jsonify

        app.logger.error("Unhandled request error %s; request_id=%s", type(exc).__name__, request_id())
        if app.testing:
            raise exc
        return jsonify(error_payload("INTERNAL_ERROR", "An unexpected error occurred.")), 500

    @app.get("/api/v1")
    def api_index():
        return success({"name": "Social Publisher API", "version": "1.0.0"})
