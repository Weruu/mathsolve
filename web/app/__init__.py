"""Фабрика застосунку MathSolve (Flask)."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

from flask import Flask, jsonify, render_template
from flask_jwt_extended import JWTManager
from werkzeug.middleware.proxy_fix import ProxyFix

from .models import TokenRevocation, db
from .security import SlidingWindowLimiter
from .task_manager import ServiceError, TaskManager


def _default_config() -> dict:
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY", "dev-only-change-me"),
        "SQLALCHEMY_DATABASE_URI": os.environ.get("DATABASE_URL", "sqlite:///mathsolve_dev.db"),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "JWT_SECRET_KEY": os.environ.get("JWT_SECRET_KEY", os.environ.get("SECRET_KEY", "dev-only-change-me")),
        "JWT_ALGORITHM": "HS256",
        "JWT_TOKEN_LOCATION": ["cookies"],
        "JWT_ACCESS_TOKEN_EXPIRES": 60 * 60,          # 60 хв згідно з ТЗ, п. 4.1.2.3
        "JWT_COOKIE_SECURE": os.environ.get("COOKIE_SECURE", "0") == "1",
        "JWT_COOKIE_SAMESITE": "Lax",
        "JWT_COOKIE_CSRF_PROTECT": True,              # double-submit: cookie + заголовок X-CSRF-TOKEN
        "JWT_ACCESS_CSRF_HEADER_NAME": "X-CSRF-TOKEN",
        "COMPUTE_URL": os.environ.get("COMPUTE_URL", "http://localhost:5001"),
        "COMPUTE_TIMEOUT_S": float(os.environ.get("COMPUTE_TIMEOUT_S", "12")),
        "MAX_PARALLEL_TASKS": int(os.environ.get("MAX_PARALLEL_TASKS", "4")),
        "LOGIN_RATE_LIMIT": 5,                        # спроб входу за хвилину для пари IP + email
        "PASSWORD_MIN_LENGTH": 8,
        "BCRYPT_ROUNDS": int(os.environ.get("BCRYPT_ROUNDS", "12")),   # work factor 12 (ТЗ, п. 4.1.2.3)
        "LOG_FILE": os.environ.get("LOG_FILE", ""),   # шлях до файлу журналу; порожньо – лише stdout
        "TRUSTED_PROXIES": int(os.environ.get("TRUSTED_PROXIES", "0")),  # 1 за Nginx
        "MAX_HISTORY_RESULT_BYTES": 2 * 1024 * 1024,
    }


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(_default_config())
    if config:
        app.config.update(config)

    _configure_logging(app.config["LOG_FILE"])
    if app.config["TRUSTED_PROXIES"]:
        # За Nginx справжня IP-адреса клієнта приходить у X-Forwarded-For
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config["TRUSTED_PROXIES"],
                                x_proto=app.config["TRUSTED_PROXIES"])

    db.init_app(app)
    jwt = JWTManager(app)
    app.extensions["task_manager"] = TaskManager(
        compute_url=app.config["COMPUTE_URL"],
        max_parallel=app.config["MAX_PARALLEL_TASKS"],
        timeout_s=app.config["COMPUTE_TIMEOUT_S"],
    )
    app.extensions["login_limiter"] = SlidingWindowLimiter(app.config["LOGIN_RATE_LIMIT"], window_s=60.0)

    @jwt.token_in_blocklist_loader
    def _is_revoked(_jwt_header, jwt_payload) -> bool:
        return db.session.get(TokenRevocation, jwt_payload["jti"]) is not None

    @jwt.revoked_token_loader
    def _revoked(_header, _payload):
        return jsonify({"error": {"code": "TOKEN_REVOKED", "message": "Сеанс завершено",
                                  "request_id": ""}}), 401

    @jwt.unauthorized_loader
    def _unauthorized(reason):
        return jsonify({"error": {"code": "UNAUTHORIZED", "message": "Потрібна автентифікація",
                                  "request_id": ""}}), 401

    @jwt.invalid_token_loader
    def _invalid(reason):
        return jsonify({"error": {"code": "UNAUTHORIZED", "message": "Недійсний токен",
                                  "request_id": ""}}), 401

    @jwt.expired_token_loader
    def _expired(_header, _payload):
        return jsonify({"error": {"code": "UNAUTHORIZED", "message": "Строк дії токена минув",
                                  "request_id": ""}}), 401

    from .api import api_bp
    from .views import pages_bp

    app.register_blueprint(api_bp, url_prefix="/api/v1")
    app.register_blueprint(pages_bp)

    @app.errorhandler(ServiceError)
    def _service_error(exc: ServiceError):
        return jsonify({"error": exc.to_dict()}), exc.status, \
            ({"Retry-After": str(exc.retry_after)} if exc.retry_after else {})

    @app.get("/health")
    def health():
        try:
            db.session.execute(db.text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
        return jsonify({"status": "ok" if db_ok else "degraded", "database": db_ok,
                        "time": datetime.now(timezone.utc).isoformat()}), (200 if db_ok else 503)

    @app.errorhandler(404)
    def _not_found(_err):
        if _wants_html():
            return render_template("error.html", code=404, message="Сторінку не знайдено"), 404
        return jsonify({"error": {"code": "NOT_FOUND", "message": "Ресурс не знайдено",
                                  "request_id": ""}}), 404

    with app.app_context():
        db.create_all()
    return app


def _configure_logging(log_file: str) -> None:
    """Журнал критичних операцій у stdout і, якщо задано LOG_FILE, у файл з ротацією (ТЗ, п. 4.2)."""
    root = logging.getLogger()
    if getattr(root, "_mathsolve_configured", False):
        return
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    root.setLevel(logging.INFO)
    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    root.addHandler(stream)
    if log_file:
        os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)
        file_handler = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    root._mathsolve_configured = True


def _wants_html() -> bool:
    from flask import request
    return request.accept_mimetypes.accept_html and not request.path.startswith("/api/")
