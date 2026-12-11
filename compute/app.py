"""Внутрішній HTTP-сервіс обчислень: POST /compute, POST /validate, GET /health."""

from __future__ import annotations

import logging
import uuid

import sympy as sp
from flask import Flask, jsonify, request

from .errors import InputError
from .numeric import looks_like_lp, parse_lp
from .recommend import recommend
from .safe_parser import parse_input
from .worker import ComputationTimeout, run_with_timeout

logger = logging.getLogger("mathsolve.compute")
VALID_TYPES = ("symbolic", "numeric")
VALID_OPERATIONS = ("solve", "differentiate", "integrate", "simplify", "factor", "expand",
                    "ode", "root", "simplex")


def input_latex(parsed) -> str | None:
    """LaTeX введеного виразу для попереднього перегляду (ТЗ, рис. 4.3)."""
    if parsed is None or not parsed.args:
        return None
    try:
        first = parsed.args[0]
        if parsed.call == "integrate":
            var = parsed.args[1] if len(parsed.args) > 1 else sp.Symbol("x")
            return sp.latex(sp.Integral(first, var))
        if parsed.call == "diff":
            var = parsed.args[1] if len(parsed.args) > 1 else sp.Symbol("x")
            return sp.latex(sp.Derivative(first, var))
        if isinstance(first, list):
            return r"\begin{cases}" + r" \\ ".join(sp.latex(e) for e in first) + r"\end{cases}"
        return sp.latex(first)
    except Exception:  # попередній перегляд не є обов’язковим
        return None


def _error(code: str, message: str, request_id: str, status: int, position: int | None = None):
    error = {"code": code, "message": message, "request_id": request_id}
    if position is not None:
        error["position"] = position
    return jsonify({"error": error}), status


def create_app() -> Flask:
    app = Flask(__name__)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "service": "compute"})

    @app.post("/validate")
    def validate():
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        body = request.get_json(silent=True) or {}
        text = body.get("expression", "")
        try:
            if looks_like_lp(text):
                parse_lp(text)
                parsed = None
            else:
                parsed = parse_input(text)
        except InputError as exc:
            return _error(exc.code, exc.message, request_id, 400, exc.position)
        return jsonify({
            "valid": True,
            "call": parsed.call if parsed else None,
            "interpreted_as": parsed.python if parsed and parsed.from_latex else None,
            "latex": input_latex(parsed),
            "recommendation": recommend(text, parsed),
            "request_id": request_id,
        })

    @app.post("/compute")
    def compute_endpoint():
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return _error("INVALID_REQUEST", "Очікувався JSON-об’єкт", request_id, 400)
        if body.get("type") not in VALID_TYPES:
            return _error("INVALID_REQUEST", "Поле type: symbolic або numeric", request_id, 400)
        if body.get("operation") not in VALID_OPERATIONS:
            return _error("INVALID_REQUEST", "Невідома операція", request_id, 400)
        payload = {
            "expression": body.get("expression", ""),
            "type": body["type"],
            "operation": body["operation"],
            "options": body.get("options") or {},
        }
        try:
            result = run_with_timeout(payload)
        except InputError as exc:
            return _error(exc.code, exc.message, request_id, 400, exc.position)
        except ComputationTimeout:
            return _error("COMPUTATION_TIMEOUT", "Перевищено час обчислення", request_id, 504)
        except RuntimeError as exc:
            logger.error("compute failed request_id=%s error=%s", request_id, exc)
            return _error("COMPUTE_FAILED", "Внутрішня помилка обчислювача", request_id, 500)
        result["request_id"] = request_id
        logger.info("compute ok request_id=%s type=%s op=%s status=%s ms=%s", request_id,
                    payload["type"], result["operation"], result["status"], result["computation_time_ms"])
        return jsonify(result)

    return app


app = create_app()
