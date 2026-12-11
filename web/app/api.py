"""REST API MathSolve (/api/v1): автентифікація, обчислення, валідація, історія."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import create_access_token, get_jwt, get_jwt_identity, jwt_required, set_access_cookies, \
    unset_jwt_cookies

from .models import Computation, TokenRevocation, User, db
from .security import hash_password, is_valid_email, password_too_long, verify_password
from .task_manager import ServiceError

api_bp = Blueprint("api", __name__)
logger = logging.getLogger("mathsolve.api")

SYMBOLIC_OPS = {"solve", "differentiate", "integrate", "simplify", "factor", "expand"}
NUMERIC_OPS = {"ode", "root", "simplex"}
MAX_EXPRESSION = 512


def _error(code: str, message: str, status: int, retry_after: int | None = None,
           position: int | None = None):
    body = {"error": {"code": code, "message": message, "request_id": str(uuid.uuid4())}}
    if position is not None:
        body["error"]["position"] = position
    headers = {"Retry-After": str(retry_after)} if retry_after else {}
    return jsonify(body), status, headers


def _service_error(exc: ServiceError):
    return _error(exc.code, exc.message, exc.status, exc.retry_after, exc.position)


def _json_body() -> dict:
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ServiceError(400, "INVALID_REQUEST", "Очікувався JSON-об’єкт")
    return body


def _request_hash(user_id: str, kind: str, operation: str, expression: str) -> str:
    normalized = "".join(expression.split())
    raw = f"{user_id}|{kind}|{operation}|{normalized}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _serialize_computation(item: Computation, full: bool) -> dict:
    data = {
        "id": item.id,
        "expression": item.expression,
        "type": item.computation_type,
        "operation": item.operation,
        "status": item.status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }
    if full:
        data["result"] = item.result
    else:
        data["result"] = item.result.get("result")
    return data


# ---------- автентифікація ----------

@api_bp.post("/auth/register")
def register():
    try:
        body = _json_body()
    except ServiceError as exc:
        return _service_error(exc)
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    confirm = body.get("password_confirm")

    if not is_valid_email(email):
        return _error("INVALID_EMAIL", "Некоректний формат електронної пошти", 400)
    if len(password) < current_app.config["PASSWORD_MIN_LENGTH"]:
        return _error("INVALID_PASSWORD", "Пароль має містити не менше 8 символів", 400)
    if password_too_long(password):
        return _error("INVALID_PASSWORD", "Пароль не може бути довшим за 72 байти", 400)
    if confirm is not None and confirm != password:
        return _error("PASSWORD_MISMATCH", "Паролі не збігаються", 400)
    if db.session.query(User.id).filter_by(email=email).first():
        return _error("EMAIL_EXISTS", "Обліковий запис з такою поштою вже існує", 409)

    user = User(email=email, password_hash=hash_password(password, current_app.config["BCRYPT_ROUNDS"]))
    db.session.add(user)
    db.session.commit()
    logger.info("user registered id=%s", user.id)  # журнал без адреси електронної пошти
    return jsonify({"id": user.id, "email": user.email}), 201


@api_bp.post("/auth/login")
def login():
    try:
        body = _json_body()
    except ServiceError as exc:
        return _service_error(exc)
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))
    # Ключ обмеження – IP-адреса клієнта разом з email: перебір паролів до одного облікового запису
    # блокується, а користувачі за спільною адресою (NAT, проксі) не блокують один одного
    limiter = current_app.extensions["login_limiter"]
    allowed, wait_s = limiter.allow(f"{request.remote_addr or 'unknown'}|{email}")
    if not allowed:
        logger.warning("login rate limited ip=%s", request.remote_addr)
        return _error("RATE_LIMITED", "Забагато спроб входу, спробуйте пізніше", 429,
                      retry_after=max(1, int(wait_s) + 1))
    user = db.session.query(User).filter_by(email=email).first()
    # Не уточнюємо, яке саме поле невірне (ТЗ, п. 4.1.2.3)
    if user is None or not verify_password(user.password_hash, password):
        logger.warning("login failed ip=%s", request.remote_addr)
        return _error("INVALID_CREDENTIALS", "Невірна електронна пошта або пароль", 401)

    logger.info("login ok user_id=%s", user.id)
    token = create_access_token(identity=user.id)
    response = jsonify({"id": user.id, "email": user.email})
    set_access_cookies(response, token)
    return response, 200


@api_bp.post("/auth/logout")
@jwt_required()
def logout():
    claims = get_jwt()
    user_id = get_jwt_identity()
    expires_at = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
    if db.session.get(TokenRevocation, claims["jti"]) is None:
        db.session.add(TokenRevocation(jti=claims["jti"], token_type="access", user_id=user_id,
                                       expires_at=expires_at, revoked_at=datetime.now(timezone.utc)))
        db.session.commit()
    logger.info("logout user_id=%s jti revoked", user_id)
    response = jsonify({})
    unset_jwt_cookies(response)
    return response, 204


# ---------- обчислення ----------

def _validate_task_body(body: dict) -> tuple[str, str, str, dict]:
    expression = body.get("expression")
    kind = body.get("type")
    operation = body.get("operation")
    options = body.get("options") or {}
    if not isinstance(expression, str) or not expression.strip():
        raise ServiceError(400, "INVALID_EXPRESSION", "Вираз порожній")
    if len(expression) > MAX_EXPRESSION:
        raise ServiceError(400, "EXPRESSION_TOO_COMPLEX", "Вираз довший за 512 символів")
    if kind not in ("symbolic", "numeric"):
        raise ServiceError(400, "INVALID_REQUEST", "Тип обчислень: symbolic або numeric")
    allowed = SYMBOLIC_OPS if kind == "symbolic" else NUMERIC_OPS
    if operation not in allowed:
        raise ServiceError(400, "INVALID_REQUEST", "Операція не відповідає типу обчислень")
    if not isinstance(options, dict):
        raise ServiceError(400, "INVALID_REQUEST", "options має бути об’єктом")
    return expression, kind, operation, options


@api_bp.post("/solve")
@jwt_required()
def solve():
    try:
        expression, kind, operation, options = _validate_task_body(_json_body())
        request_id = str(uuid.uuid4())
        result = current_app.extensions["task_manager"].run({
            "expression": expression, "type": kind, "operation": operation, "options": options,
        })
    except ServiceError as exc:
        if exc.status >= 500:
            logger.error("solve failed user_id=%s code=%s", get_jwt_identity(), exc.code)
        return _service_error(exc)
    logger.info("solve ok user_id=%s type=%s op=%s status=%s ms=%s", get_jwt_identity(), kind,
                result.get("operation"), result.get("status"), result.get("computation_time_ms"))
    result.update({"expression": expression, "type": kind, "request_id": request_id})
    return jsonify(result), 200


@api_bp.post("/validate")
@jwt_required()
def validate():
    try:
        body = _json_body()
        expression = body.get("expression", "")
        if not isinstance(expression, str) or len(expression) > MAX_EXPRESSION:
            raise ServiceError(400, "EXPRESSION_TOO_COMPLEX", "Вираз довший за 512 символів")
        result = current_app.extensions["task_manager"].validate(expression)
    except ServiceError as exc:
        return _service_error(exc)
    return jsonify({"valid": bool(result.get("valid")), "call": result.get("call"),
                    "interpreted_as": result.get("interpreted_as"), "latex": result.get("latex"),
                    "recommendation": result.get("recommendation")}), 200


# ---------- історія ----------

@api_bp.get("/history")
@jwt_required()
def history_list():
    user_id = get_jwt_identity()
    items = (db.session.query(Computation).filter_by(user_id=user_id)
             .order_by(Computation.created_at.desc()).all())
    return jsonify([_serialize_computation(item, full=False) for item in items]), 200


@api_bp.get("/history/<item_id>")
@jwt_required()
def history_get(item_id: str):
    item = db.session.query(Computation).filter_by(id=item_id, user_id=get_jwt_identity()).first()
    if item is None:
        return _error("NOT_FOUND", "Запис не знайдено", 404)
    return jsonify(_serialize_computation(item, full=True)), 200


@api_bp.post("/history")
@jwt_required()
def history_save():
    try:
        body = _json_body()
        expression, kind, operation, _ = _validate_task_body({**body, "options": {}})
        result = body.get("result")
        if not isinstance(result, dict) or "status" not in result:
            raise ServiceError(400, "INVALID_REQUEST", "Поле result обов’язкове")
        if len(json.dumps(result, ensure_ascii=False)) > current_app.config["MAX_HISTORY_RESULT_BYTES"]:
            raise ServiceError(400, "RESULT_TOO_LARGE", "Результат занадто великий для збереження")
    except ServiceError as exc:
        return _service_error(exc)

    user_id = get_jwt_identity()
    digest = _request_hash(user_id, kind, operation, expression)
    if db.session.query(Computation.id).filter_by(user_id=user_id, request_hash=digest).first():
        return _error("ALREADY_SAVED", "Це обчислення вже збережено", 409)
    item = Computation(user_id=user_id, expression=expression, computation_type=kind,
                       operation=operation, status=result["status"], result=result, request_hash=digest)
    db.session.add(item)
    db.session.commit()
    logger.info("history saved user_id=%s item_id=%s", user_id, item.id)
    return jsonify({"id": item.id}), 201


@api_bp.delete("/history/<item_id>")
@jwt_required()
def history_delete(item_id: str):
    item = db.session.query(Computation).filter_by(id=item_id, user_id=get_jwt_identity()).first()
    if item is None:
        return _error("NOT_FOUND", "Запис не знайдено", 404)
    db.session.delete(item)
    db.session.commit()
    logger.info("history deleted user_id=%s item_id=%s", get_jwt_identity(), item_id)
    return "", 204
