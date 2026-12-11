"""Обчислювальне ядро MathSolve: символьні та числові задачі, покрокові пояснення, графіки.

Символьні операції виконує SymPy; числові – власні реалізації методів Рунге–Кутти 4-го порядку
та симплекс-методу (модуль numeric) і метод Ньютона (цей модуль).
"""

from __future__ import annotations

import time

import numpy as np
import sympy as sp
from sympy.integrals.manualintegrate import integral_steps
from sympy.logic.boolalg import BooleanAtom

from . import numeric
from .errors import InputError
from .safe_parser import ParsedInput, parse_input

SYMBOLIC_OPS = ("solve", "differentiate", "integrate", "simplify", "factor", "expand")
NUMERIC_OPS = ("ode", "root", "simplex")
PLOT_RANGE = (-10.0, 10.0)
PLOT_POINTS = 400
NEWTON_MAX_ITER = 50
NEWTON_TOL = 1e-10

_CALL_TO_OP = {"diff": "differentiate", "integrate": "integrate", "solve": "solve",
               "simplify": "simplify", "factor": "factor", "expand": "expand"}


def _fmt_num(value) -> str:
    return f"{float(value):.10g}"


def _single_symbol(expr: sp.Basic):
    symbols = sorted(expr.free_symbols, key=lambda s: s.name)
    if len(symbols) == 1:
        return symbols[0]
    if sp.Symbol("x") in symbols or not symbols:
        return sp.Symbol("x")
    raise InputError("Вкажіть рівно одну змінну (наприклад, x)")


# ---------- символьні обчислення ----------

def _rule_lines(rule, depth: int = 0) -> list[str]:
    """Перетворює дерево правил sympy.integral_steps на список рядків пояснення."""
    pad = "  " * depth
    name = type(rule).__name__
    lines: list[str] = []
    if name == "PartsRule":
        lines.append(f"{pad}Інтегрування частинами: u = {sp.sstr(rule.u)}, "
                     f"dv = {sp.sstr(rule.dv)} dx; ∫u dv = u·v − ∫v du")
        if getattr(rule, "second_step", None) is not None:
            lines += _rule_lines(rule.second_step, depth + 1)
    elif name == "ConstantTimesRule":
        lines.append(f"{pad}Винесення сталого множника {sp.sstr(rule.constant)} за знак інтеграла")
        lines += _rule_lines(rule.substep, depth + 1)
    elif name == "AddRule":
        lines.append(f"{pad}Інтеграл суми дорівнює сумі інтегралів доданків")
        for sub in rule.substeps:
            lines += _rule_lines(sub, depth + 1)
    elif name == "ConstantRule":
        lines.append(f"{pad}∫ {sp.sstr(rule.constant)} dx = {sp.sstr(rule.constant)}·x")
    elif name == "PowerRule":
        lines.append(f"{pad}Степеневе правило: ∫ x^n dx = x^(n+1)/(n+1), n ≠ −1")
    elif name == "ReciprocalRule":
        lines.append(f"{pad}∫ 1/x dx = ln|x|")
    elif name in ("SinRule", "CosRule", "ExpRule", "TrigRule", "AlternativeRule"):
        lines.append(f"{pad}Табличний інтеграл ({name}): {sp.sstr(getattr(rule, 'integrand', ''))}")
    else:
        lines.append(f"{pad}Правило: {name}")
        for attr in ("substep", "second_step"):
            sub = getattr(rule, attr, None)
            if sub is not None and not isinstance(sub, list):
                lines += _rule_lines(sub, depth + 1)
    return lines


def _is_relation(value) -> bool:
    """Рівність або рівність, яку SymPy вже звів до True/False (наприклад, exp(x) = 0 → False)."""
    return isinstance(value, (sp.Equality, BooleanAtom))


def _constant_equation(target):
    """Рівність без змінних після спрощення: тотожність (True) або суперечність (False)."""
    op = "solve"
    if target == sp.true:
        return (op, "success", "Тотожність: рівність виконується для будь-яких значень змінної",
                "\\mathbb{R}", ["Після спрощення рівність не залежить від змінної та є істинною (тотожність)"],
                None)
    return (op, "no_solution", "\\varnothing", [],
            ["Після спрощення рівність не залежить від змінної та є хибною", "Розв’язків немає"], None)


def _solve_symbolic(args, call_op, options):
    op = "solve"
    target = args[0]
    if isinstance(target, BooleanAtom):
        return _constant_equation(target)
    if isinstance(target, list):
        if any(e == sp.false for e in target):
            return _constant_equation(sp.false)
        target = [e for e in target if e != sp.true]
        if not target:
            return _constant_equation(sp.true)
        exprs = [e.lhs - e.rhs if isinstance(e, sp.Eq) else e for e in target]
        symbols = sorted({s for e in exprs for s in e.free_symbols}, key=lambda s: s.name)
        solutions = sp.solve(exprs, symbols, dict=True)
        steps = [f"Система рівнянь: {', '.join(sp.sstr(e) + ' = 0' for e in exprs)}",
                 f"Змінні: {', '.join(s.name for s in symbols)}"]
        if not solutions:
            return op, "no_solution", "∅", [], steps + ["Розв’язків немає"], None
        text = "; ".join(str(sol) for sol in solutions)
        steps.append(f"Розв’язок системи: {text}")
        return op, "success", text, sp.latex(solutions), steps, None

    expr = target.lhs - target.rhs if isinstance(target, sp.Eq) else target
    var = _single_symbol(expr)
    # Шукаємо лише дійсні розв’язки: комплексні корені в цьому сервісі не повертаються.
    # Дійсна змінна дозволяє SymPy розв’язувати рівняння з модулем (|x| − 1 = 0).
    real_var = sp.Symbol(var.name, real=True)
    solutions = [s.subs(real_var, var) for s in sp.solve(expr.subs(var, real_var), real_var)
                 if s.is_real is not False]
    steps = [f"Крок 1. Переносимо всі члени в ліву частину: {sp.sstr(expr)} = 0"]
    poly = sp.Poly(expr, var) if expr.is_polynomial(var) else None
    if poly is not None and poly.degree() == 1:
        a, b = poly.all_coeffs()
        steps.append(f"Крок 2. Лінійне рівняння {sp.sstr(a)}·{var} + {sp.sstr(b)} = 0 розв’язуємо за формулою "
                     f"{var} = −b/a")
    elif poly is not None and poly.degree() == 2:
        steps.append("Крок 2. Квадратне рівняння розв’язуємо за формулою коренів "
                     "x = (−b ± √(b² − 4ac)) / (2a)")
    else:
        steps.append(f"Крок 2. Розв’язуємо рівняння відносно {var} засобами SymPy")
    if not solutions:
        steps.append("Крок 3. Дійсних розв’язків немає")
        return op, "no_solution", "\\varnothing", [], steps, None
    values = [sp.sstr(s) for s in solutions]
    steps.append(f"Крок 3. Розв’язки: {var} = " + ", ".join(values))
    result = "[" + ", ".join(values) + "]"
    return op, "success", result, [sp.latex(s) for s in solutions], steps, None


def _differentiate(args, call_op, options):
    expr = args[0]
    var = _single_symbol(expr)
    result = sp.diff(expr, var)
    steps = [f"Крок 1. Функція: f({var}) = {sp.sstr(expr)}"]
    terms = expr.args if isinstance(expr, sp.Add) else (expr,)
    for term in terms:
        steps.append(f"Крок 2. d/d{var} ({sp.sstr(term)}) = {sp.sstr(sp.diff(term, var))}")
    steps.append(f"Крок 3. Сума похідних доданків: {sp.sstr(result)}")
    return "differentiate", "success", sp.sstr(result), sp.latex(result), steps, expr


def _integrate(args, call_op, options):
    expr = args[0]
    var = _single_symbol(expr)
    result = sp.integrate(expr, var)
    steps = [f"Крок 1. Підінтегральна функція: {sp.sstr(expr)}"]
    try:
        steps += _rule_lines(integral_steps(expr, var))
    except Exception:  # покрокове розв’язання доступне не для всіх інтегралів
        steps.append("Покроковий розв’язок для цього інтеграла недоступний")
    steps.append(f"Результат (з сталою інтегрування): {sp.sstr(result)} + C")
    return "integrate", "success", sp.sstr(result) + " + C", sp.latex(result) + " + C", steps, expr


def _simplify(args, call_op, options):
    expr = args[0]
    result = sp.simplify(expr)
    steps = [f"Крок 1. Початковий вираз: {sp.sstr(expr)}",
             f"Крок 2. Спрощення: {sp.sstr(result)}"]
    return "simplify", "success", sp.sstr(result), sp.latex(result), steps, expr


def _factor(args, call_op, options):
    expr = args[0]
    result = sp.factor(expr)
    return "factor", "success", sp.sstr(result), sp.latex(result), [f"Розкладання на множники: {sp.sstr(result)}"], expr


def _expand(args, call_op, options):
    expr = args[0]
    result = sp.expand(expr)
    return "expand", "success", sp.sstr(result), sp.latex(result), [f"Розкриття дужок: {sp.sstr(result)}"], expr


SYMBOLIC_HANDLERS = {
    "solve": _solve_symbolic,
    "differentiate": _differentiate,
    "integrate": _integrate,
    "simplify": _simplify,
    "factor": _factor,
    "expand": _expand,
}


def _symbolic_plot(expr):
    """Графік f(x), якщо вираз залежить рівно від x."""
    if expr is None or not isinstance(expr, sp.Basic):
        return None
    if expr.free_symbols and expr.free_symbols != {sp.Symbol("x")}:
        return None
    if not expr.free_symbols:
        return None
    try:
        func = sp.lambdify(sp.Symbol("x"), expr, "numpy")
        xs = np.linspace(*PLOT_RANGE, PLOT_POINTS)
        ys = np.asarray(func(xs), dtype=float) * np.ones_like(xs)
    except Exception:
        return None
    mask = np.isfinite(ys)
    return {"x": xs[mask].round(6).tolist(), "y": ys[mask].round(6).tolist(),
            "x_label": "x", "y_label": "f(x)"}


# ---------- числові обчислення ----------

def _root(expression: str, options: dict):
    try:
        x0 = float(options.get("x0", 1.0))
    except (TypeError, ValueError):
        raise InputError("Початкове наближення x0 має бути числом")
    parsed = parse_input(expression)
    if parsed.call is not None or len(parsed.args) != 1:
        raise InputError("Для пошуку кореня введіть функцію f(x)")
    expr = parsed.args[0]
    if isinstance(expr, list):
        raise InputError("Метод Ньютона розв’язує одне рівняння f(x) = 0, а не систему")
    if isinstance(expr, BooleanAtom):
        raise InputError("Рівність не містить змінної x – метод Ньютона не застосовний")
    if isinstance(expr, sp.Equality):
        # Рівняння g(x) = h(x) зводиться до f(x) = g(x) − h(x) = 0 (саме таку форму рекомендує сервіс)
        expr = expr.lhs - expr.rhs
    x = sp.Symbol("x")
    if not expr.free_symbols <= {x}:
        raise InputError("Функція має залежати лише від x")
    # Дійсна змінна: похідна |x| тоді дорівнює sign(x), а не невизначеній Derivative(Abs(x))
    xr = sp.Symbol("x", real=True)
    expr = expr.subs(x, xr)
    derivative = sp.diff(expr, xr)
    if derivative.has(sp.Derivative):
        raise InputError("Не вдалося обчислити похідну f′(x) аналітично")
    f = sp.lambdify(xr, expr, "numpy")
    df = sp.lambdify(xr, derivative, "numpy")
    steps = [f"Крок 1. Рівняння f(x) = 0, f(x) = {sp.sstr(expr)}",
             f"Крок 2. Метод Ньютона: x(n+1) = x(n) − f(x(n)) / f′(x(n)), f′(x) = {sp.sstr(derivative)}, "
             f"початкове x0 = {_fmt_num(x0)}"]
    xn = x0
    for i in range(1, NEWTON_MAX_ITER + 1):
        try:
            with np.errstate(all="ignore"):
                fx, dfx = float(f(xn)), float(df(xn))
                x_next = xn - fx / dfx if dfx != 0.0 else None
                f_next = float(f(x_next)) if x_next is not None else None
        except (ZeroDivisionError, ValueError, OverflowError, TypeError):
            fx = dfx = float("nan")
            x_next = f_next = None
        if not (np.isfinite(fx) and np.isfinite(dfx)):
            steps.append(f"Ітерація {i}: функцію або похідну не визначено в точці x = {_fmt_num(xn)}")
            return "root", "no_solution", "Розв’язок не знайдено", None, steps, None
        if dfx == 0.0:
            steps.append(f"Ітерація {i}: f′(x) = 0, метод не може продовжити")
            return "root", "no_solution", "Розв’язок не знайдено", None, steps, None
        if f_next is None or not (np.isfinite(x_next) and np.isfinite(f_next)):
            steps.append(f"Ітерація {i}: наступне наближення виходить за область визначення функції")
            return "root", "no_solution", "Розв’язок не знайдено", None, steps, None
        steps.append(f"Ітерація {i}: x = {_fmt_num(x_next)}, f(x) = {_fmt_num(f_next)}")
        if abs(x_next - xn) < NEWTON_TOL:
            xn = x_next
            break
        xn = x_next
    else:
        return "root", "no_solution", "Розв’язок не знайдено", None, steps, None
    xs = np.linspace(xn - 5, xn + 5, PLOT_POINTS)
    try:
        with np.errstate(all="ignore"):
            ys = np.asarray(f(xs), dtype=float) * np.ones_like(xs)
        mask = np.isfinite(ys)
        plot = {"x": xs[mask].round(6).tolist(), "y": ys[mask].round(6).tolist(),
                "x_label": "x", "y_label": "f(x)"}
    except (ZeroDivisionError, ValueError, TypeError):
        plot = None
    return "root", "success", _fmt_num(xn), sp.latex(sp.Float(xn, 10)), steps, plot


# ---------- публічна функція ----------

def _as_dict(op, status, result, latex, steps, plot) -> dict:
    return {"operation": op, "status": status, "result": result, "result_latex": latex,
            "steps": steps, "plot": plot}


def compute(payload: dict) -> dict:
    """Виконує задачу. payload містить expression, type, operation, options.

    Повертає словник без поля request_id; помилки вхідних даних піднімає InputError.
    """
    started = time.perf_counter()
    kind = payload.get("type")
    operation = payload.get("operation")
    options = payload.get("options") or {}
    expression = payload.get("expression", "")
    interpreted = None

    if kind == "numeric":
        if operation not in NUMERIC_OPS:
            raise InputError("Для числового типу оберіть операцію ode, root або simplex")
        if operation == "ode":
            data = {"operation": "ode", **numeric.solve_ode(expression, options)}
        elif operation == "simplex":
            data = {"operation": "simplex", **numeric.solve_lp(expression, options)}
        else:
            data = _as_dict(*_root(expression, options))
    elif kind == "symbolic":
        if numeric.looks_like_lp(expression):
            raise InputError("Задачу лінійного програмування розв’язує числовий тип (симплекс-метод)")
        parsed: ParsedInput = parse_input(expression)
        if parsed.from_latex:
            interpreted = parsed.python
        if parsed.call is not None:
            op_name = _CALL_TO_OP[parsed.call]
        elif operation in SYMBOLIC_OPS:
            op_name = operation
        else:
            raise InputError("Оберіть операцію для символьного обчислення")
        if op_name != "solve" and parsed.args and (isinstance(parsed.args[0], list)
                                                   or _is_relation(parsed.args[0])):
            # Рівняння або систему не диференціюють і не інтегрують: це помилка вибору операції
            raise InputError("Вираз є рівнянням або системою – оберіть операцію «Розв’язати рівняння»",
                             position=None)
        handler = SYMBOLIC_HANDLERS[op_name]
        try:
            op, status, result, latex, steps, src = handler(parsed.args, parsed.call, options)
        except NotImplementedError:
            # SymPy не має аналітичного алгоритму (наприклад, cos x = x): це не збій, а відсутність
            # символьного розв’язку, тож користувачу пропонується числовий метод
            op, status, result, latex, src = op_name, "no_solution", "Аналітичний розв’язок не знайдено", None, None
            steps = ["SymPy не має алгоритму для аналітичного розв’язання цієї задачі",
                     "Рекомендація: оберіть тип «Числове» та метод Ньютона (для рівняння f(x) = 0)"]
        if op_name == "solve":
            src = _equation_function(parsed.args[0])
        data = _as_dict(op, status, result, latex, steps, _symbolic_plot(src))
    else:
        raise InputError("Тип обчислень має бути symbolic або numeric")

    latex = data.get("result_latex")
    if isinstance(latex, list):
        data["result_latex"] = ", ".join(latex) if latex else ""
    data.pop("error_estimate", None)
    data["interpreted_as"] = interpreted
    data["computation_time_ms"] = int((time.perf_counter() - started) * 1000)
    return data


def _equation_function(target):
    """Для рівняння f(x) = g(x) графік будується для f(x) − g(x): корені – точки перетину з віссю."""
    if isinstance(target, (list, BooleanAtom)):
        return None
    return target.lhs - target.rhs if isinstance(target, sp.Eq) else target
