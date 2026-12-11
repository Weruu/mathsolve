"""Міст між браузерною версією MathSolve (GitHub Pages) та обчислювальним ядром compute.

Виконується в Pyodide (Python у WebAssembly) всередині Web Worker. Повторює контракт
обчислювального мікросервісу (compute/app.py) і перевірки веб-застосунку (web/app/api.py),
але без HTTP: JavaScript викликає handle(kind, body_json) і отримує (статус, JSON).
Модулі compute/ використовуються без змін.
"""

from __future__ import annotations

import json

import sympy as sp

from compute import engine
from compute.errors import InputError
from compute.numeric import looks_like_lp, parse_lp
from compute.recommend import recommend
from compute.safe_parser import parse_input

MAX_EXPRESSION = 512
SYMBOLIC_OPS = {"solve", "differentiate", "integrate", "simplify", "factor", "expand"}
NUMERIC_OPS = {"ode", "root", "simplex"}


def _input_latex(parsed) -> str | None:
    """LaTeX введеного виразу для попереднього перегляду (як у compute/app.py)."""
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
    except Exception:
        return None


def _error(status: int, code: str, message: str, position: int | None = None):
    error = {"code": code, "message": message}
    if position is not None:
        error["position"] = position
    return status, {"error": error}


def _validate(body: dict):
    text = body.get("expression", "")
    if not isinstance(text, str) or len(text) > MAX_EXPRESSION:
        return _error(400, "EXPRESSION_TOO_COMPLEX", "Вираз довший за 512 символів")
    if looks_like_lp(text):
        parse_lp(text)
        parsed = None
    else:
        parsed = parse_input(text)
    return 200, {
        "valid": True,
        "call": parsed.call if parsed else None,
        "interpreted_as": parsed.python if parsed and parsed.from_latex else None,
        "latex": _input_latex(parsed),
        "recommendation": recommend(text, parsed),
    }


def _solve(body: dict):
    expression = body.get("expression")
    kind = body.get("type")
    operation = body.get("operation")
    options = body.get("options") or {}
    if not isinstance(expression, str) or not expression.strip():
        return _error(400, "INVALID_EXPRESSION", "Вираз порожній")
    if len(expression) > MAX_EXPRESSION:
        return _error(400, "EXPRESSION_TOO_COMPLEX", "Вираз довший за 512 символів")
    if kind not in ("symbolic", "numeric"):
        return _error(400, "INVALID_REQUEST", "Тип обчислень: symbolic або numeric")
    if operation not in (SYMBOLIC_OPS if kind == "symbolic" else NUMERIC_OPS):
        return _error(400, "INVALID_REQUEST", "Операція не відповідає типу обчислень")
    if not isinstance(options, dict):
        return _error(400, "INVALID_REQUEST", "options має бути об’єктом")
    result = engine.compute({"expression": expression, "type": kind,
                             "operation": operation, "options": options})
    result.update({"expression": expression, "type": kind})
    return 200, result


def handle(kind: str, body_json: str) -> str:
    """Точка входу з JavaScript. Повертає JSON {"status": код, "data": тіло відповіді}."""
    try:
        body = json.loads(body_json or "{}")
        if not isinstance(body, dict):
            status, data = _error(400, "INVALID_REQUEST", "Очікувався JSON-об’єкт")
        elif kind == "validate":
            status, data = _validate(body)
        elif kind == "solve":
            status, data = _solve(body)
        else:
            status, data = _error(404, "NOT_FOUND", "Невідомий запит")
    except InputError as exc:
        status, data = _error(400, exc.code, exc.message, exc.position)
    except MemoryError:
        status, data = _error(400, "EXPRESSION_TOO_COMPLEX", "Перевищено ліміт пам’яті")
    except Exception:
        status, data = _error(500, "COMPUTE_FAILED", "Внутрішня помилка обчислювача")
    return json.dumps({"status": status, "data": data}, ensure_ascii=False, default=str)
