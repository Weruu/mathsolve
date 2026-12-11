"""Числові методи MathSolve (ТЗ, F3): метод Рунге–Кутти 4-го порядку та симплекс-метод.

Обидва методи реалізовано власноруч, щоб формувати покрокове пояснення:
- rk4() – класичний явний метод Рунге–Кутти 4-го порядку зі сталим кроком та оцінкою
  похибки за правилом Рунге (порівняння розв’язків із кроками h і 2h);
- simplex() – двофазний табличний симплекс-метод з правилом Бленда (захист від зациклення)
  у точній раціональній арифметиці (fractions.Fraction).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from fractions import Fraction

import sympy as sp

from .errors import InputError
from .safe_parser import parse_input

RK4_DEFAULT_STEPS = 1000
RK4_MAX_STEPS = 100_000
SIMPLEX_MAX_CONSTRAINTS = 20
SIMPLEX_MAX_ITERATIONS = 200


def _fmt(value) -> str:
    return f"{float(value):.10g}"


# ---------------------------------------------------------------- метод Рунге–Кутти 4-го порядку

@dataclass
class RK4Result:
    ts: list[float]
    ys: list[float]
    first_k: tuple[float, float, float, float]
    h: float


def rk4(f, t0: float, t1: float, y0: float, n: int) -> RK4Result:
    """Інтегрує y′ = f(t, y) на [t0, t1] за n кроків класичним методом RK4."""
    h = (t1 - t0) / n
    t, y = t0, y0
    ts, ys = [t0], [y0]
    first_k = (0.0, 0.0, 0.0, 0.0)
    for i in range(n):
        k1 = f(t, y)
        k2 = f(t + h / 2, y + h * k1 / 2)
        k3 = f(t + h / 2, y + h * k2 / 2)
        k4 = f(t + h, y + h * k3)
        if i == 0:
            first_k = (k1, k2, k3, k4)
        y = y + h * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        t = t0 + (i + 1) * h
        if not math.isfinite(y):
            raise OverflowError("розв’язок необмежено зростає")
        ts.append(t)
        ys.append(y)
    return RK4Result(ts, ys, first_k, h)


def solve_ode(expression: str, options: dict) -> dict:
    try:
        t0 = float(options.get("t0", 0.0))
        t1 = float(options.get("t1", 1.0))
        y0 = float(options.get("y0", 1.0))
        n = int(options.get("n", RK4_DEFAULT_STEPS))
    except (TypeError, ValueError):
        raise InputError("Початкові умови та кількість кроків мають бути числами") from None
    if not all(math.isfinite(v) for v in (t0, t1, y0)):
        raise InputError("Початкові умови мають бути скінченними числами")
    if not t1 > t0:
        raise InputError("Має виконуватися t1 > t0")
    if not 10 <= n <= RK4_MAX_STEPS:
        raise InputError(f"Кількість кроків n має бути від 10 до {RK4_MAX_STEPS}")
    n += n % 2  # парне n потрібне для оцінки похибки з кроком 2h

    parsed = parse_input(expression)
    if parsed.call is not None or len(parsed.args) != 1 or isinstance(parsed.args[0], (list, sp.Eq)):
        raise InputError("Для ОДУ введіть праву частину f(t, y), наприклад -2*y")
    t, y = sp.Symbol("t"), sp.Symbol("y")
    expr = parsed.args[0]
    if not expr.free_symbols <= {t, y}:
        raise InputError("Права частина ОДУ може містити лише змінні t і y")
    func = sp.lambdify((t, y), expr, "math")

    def f(tt: float, yy: float) -> float:
        return float(func(tt, yy))

    try:
        fine = rk4(f, t0, t1, y0, n)
        coarse = rk4(f, t0, t1, y0, n // 2)
    except (OverflowError, ValueError, ZeroDivisionError) as exc:
        return {"status": "no_solution", "result": "Розв’язок не знайдено", "result_latex": None,
                "steps": [f"Задача Коші: y′ = {sp.sstr(expr)}, y({_fmt(t0)}) = {_fmt(y0)}",
                          f"Обчислення зупинено: {exc}"], "plot": None}

    y_end = fine.ys[-1]
    runge_error = abs(y_end - coarse.ys[-1]) / 15  # правило Рунге для методу 4-го порядку
    k1, k2, k3, k4 = fine.first_k
    steps = [
        f"Крок 1. Задача Коші: y′ = {sp.sstr(expr)}, y({_fmt(t0)}) = {_fmt(y0)}, t ∈ [{_fmt(t0)}; {_fmt(t1)}]",
        f"Крок 2. Метод Рунге–Кутти 4-го порядку зі сталим кроком h = (t1 − t0)/n = {_fmt(fine.h)}, n = {n}",
        "Крок 3. Формули: k1 = f(tᵢ, yᵢ); k2 = f(tᵢ + h/2, yᵢ + h·k1/2); k3 = f(tᵢ + h/2, yᵢ + h·k2/2); "
        "k4 = f(tᵢ + h, yᵢ + h·k3); yᵢ₊₁ = yᵢ + h·(k1 + 2k2 + 2k3 + k4)/6",
        f"Крок 4. Перший крок: k1 = {_fmt(k1)}, k2 = {_fmt(k2)}, k3 = {_fmt(k3)}, k4 = {_fmt(k4)}, "
        f"y₁ = y({_fmt(fine.ts[1])}) = {_fmt(fine.ys[1])}",
    ]
    for fraction in (0.25, 0.5, 0.75):
        idx = int(n * fraction)
        steps.append(f"Проміжне значення: y({_fmt(fine.ts[idx])}) = {_fmt(fine.ys[idx])}")
    steps += [
        f"Крок 5. Значення розв’язку в точці t = {_fmt(t1)}: y = {_fmt(y_end)}",
        f"Крок 6. Оцінка похибки за правилом Рунге: |y(h) − y(2h)| / 15 = {runge_error:.3e}",
    ]
    stride = max(1, n // 400)
    plot = {"x": [round(v, 6) for v in fine.ts[::stride]], "y": [round(v, 10) for v in fine.ys[::stride]],
            "x_label": "t", "y_label": "y(t)"}
    return {"status": "success", "result": _fmt(y_end), "result_latex": sp.latex(sp.Float(y_end, 10)),
            "steps": steps, "plot": plot, "error_estimate": runge_error}


# ---------------------------------------------------------------- симплекс-метод

LP_HEADER = re.compile(r"^\s*(max|min)(?:imize|imise)?\s*:?\s*", re.IGNORECASE)
_RELATION = re.compile(r"(<=|>=|≤|≥|=)")


def looks_like_lp(text: str) -> bool:
    return bool(LP_HEADER.match(text or ""))


@dataclass
class LinearProblem:
    sense: str                       # "max" або "min"
    variables: list[str]
    objective: list[Fraction]
    rows: list[tuple[list[Fraction], str, Fraction]]   # (коефіцієнти, відношення, права частина)


def _to_fraction(value) -> Fraction:
    value = sp.nsimplify(value) if isinstance(value, sp.Float) else value
    if isinstance(value, sp.Rational):
        return Fraction(int(value.p), int(value.q))
    if getattr(value, "is_number", False):
        return Fraction(str(float(value))).limit_denominator(10**9)
    raise InputError("Коефіцієнти задачі лінійного програмування мають бути числами")


def _linear_parts(expr, variables: list[sp.Symbol], what: str) -> tuple[list[Fraction], Fraction]:
    if isinstance(expr, (list, sp.Eq)):
        raise InputError(f"{what}: очікувався лінійний вираз")
    expr = sp.expand(expr)
    poly = sp.Poly(expr, *variables) if variables else None
    if poly is not None and poly.total_degree() > 1:
        raise InputError(f"{what}: вираз має бути лінійним")
    coeffs = [_to_fraction(expr.coeff(v)) for v in variables]
    constant = _to_fraction(expr.subs({v: 0 for v in variables}))
    return coeffs, constant


def parse_lp(text: str) -> LinearProblem:
    """Розбирає задачу у форматі «max 3x + 5y; x <= 4; 2y <= 12; 3x + 2y <= 18».

    Кожна частина розбирається безпечним парсером; змінні вважаються невід’ємними.
    """
    header = LP_HEADER.match(text or "")
    if not header:
        raise InputError("Задача ЛП має починатися з max або min")
    sense = header.group(1).lower()
    parts = [p.strip() for p in re.split(r"[;\n]", text[header.end():]) if p.strip()]
    if len(parts) < 2:
        raise InputError("Вкажіть цільову функцію та хоча б одне обмеження через «;»")
    if len(parts) - 1 > SIMPLEX_MAX_CONSTRAINTS:
        raise InputError(f"Не більше {SIMPLEX_MAX_CONSTRAINTS} обмежень", "EXPRESSION_TOO_COMPLEX")

    objective_expr = parse_input(parts[0])
    if objective_expr.call is not None:
        raise InputError("Цільова функція має бути лінійним виразом")
    constraint_sides = []
    for part in parts[1:]:
        pieces = _RELATION.split(part)
        if len(pieces) != 3:
            raise InputError(f"Обмеження «{part}» має містити один знак <=, >= або =")
        left, rel, right = pieces
        rel = {"≤": "<=", "≥": ">="}.get(rel, rel)
        lhs, rhs = parse_input(left), parse_input(right)
        if lhs.call or rhs.call:
            raise InputError(f"Обмеження «{part}» має бути лінійним")
        constraint_sides.append((lhs.args[0], rel, rhs.args[0], part))

    symbols = set(getattr(objective_expr.args[0], "free_symbols", set()))
    for lhs, _, rhs, _ in constraint_sides:
        symbols |= lhs.free_symbols | rhs.free_symbols
    variables = sorted(symbols, key=lambda s: s.name)
    if not variables:
        raise InputError("Задача не містить змінних")

    objective, _ = _linear_parts(objective_expr.args[0], variables, "Цільова функція")
    rows = []
    for lhs, rel, rhs, part in constraint_sides:
        coeffs, constant = _linear_parts(lhs - rhs, variables, f"Обмеження «{part}»")
        rows.append((coeffs, rel, -constant))
    return LinearProblem(sense, [v.name for v in variables], objective, rows)


class _Tableau:
    """Симплекс-таблиця у канонічному вигляді відносно поточного базису."""

    def __init__(self, a: list[list[Fraction]], b: list[Fraction], basis: list[int], names: list[str]):
        self.a, self.b, self.basis, self.names = a, b, basis, names

    def pivot(self, row: int, col: int) -> None:
        pivot = self.a[row][col]
        self.a[row] = [v / pivot for v in self.a[row]]
        self.b[row] /= pivot
        for i in range(len(self.a)):
            if i != row and self.a[i][col] != 0:
                factor = self.a[i][col]
                self.a[i] = [v - factor * p for v, p in zip(self.a[i], self.a[row])]
                self.b[i] -= factor * self.b[row]
        self.basis[row] = col

    def value(self, c: list[Fraction]) -> Fraction:
        return sum((c[j] * self.b[i] for i, j in enumerate(self.basis)), Fraction(0))

    def maximize(self, c: list[Fraction], allowed: set[int], steps: list[str], label: str) -> str:
        """Максимізує c·x. Повертає "optimal" або "unbounded"."""
        for iteration in range(1, SIMPLEX_MAX_ITERATIONS + 1):
            # Оцінки Δj = cj − zj; вхідна – перша змінна з Δj > 0 (правило Бленда)
            entering = None
            for j in sorted(allowed):
                if j in self.basis:
                    continue
                delta = c[j] - sum((c[bj] * self.a[i][j] for i, bj in enumerate(self.basis)), Fraction(0))
                if delta > 0:
                    entering = j
                    break
            if entering is None:
                return "optimal"
            candidates = [(self.b[i] / self.a[i][entering], self.basis[i], i)
                          for i in range(len(self.a)) if self.a[i][entering] > 0]
            if not candidates:
                return "unbounded"
            _, _, leaving_row = min(candidates)
            leaving = self.basis[leaving_row]
            self.pivot(leaving_row, entering)
            steps.append(f"{label}, ітерація {iteration}: у базис вводимо {self.names[entering]}, "
                         f"виводимо {self.names[leaving]}; значення функції {_fmt(self.value(c))}")
        raise InputError("Перевищено кількість ітерацій симплекс-методу", "EXPRESSION_TOO_COMPLEX")


def simplex(problem: LinearProblem) -> dict:
    n = len(problem.variables)
    names = list(problem.variables)
    rows = []
    for coeffs, rel, rhs in problem.rows:
        if rhs < 0:  # права частина має бути невід’ємною: множимо обмеження на −1
            coeffs, rhs = [-v for v in coeffs], -rhs
            rel = {"<=": ">=", ">=": "<=", "=": "="}[rel]
        rows.append((coeffs, rel, rhs))

    slack_cols, art_cols = [], []
    for i, (_, rel, _) in enumerate(rows):
        if rel in ("<=", ">="):
            slack_cols.append((i, 1 if rel == "<=" else -1))
            names.append(f"s{len(slack_cols)}")
    for i, (_, rel, _) in enumerate(rows):
        if rel in (">=", "="):
            art_cols.append(i)
            names.append(f"w{len(art_cols)}")
    total = len(names)
    a = [[Fraction(0)] * total for _ in rows]
    b = [rhs for _, _, rhs in rows]
    basis = [-1] * len(rows)
    for i, (coeffs, _, _) in enumerate(rows):
        a[i][:n] = list(coeffs)
    for k, (i, sign) in enumerate(slack_cols):
        a[i][n + k] = Fraction(sign)
        if sign == 1:
            basis[i] = n + k
    first_art = n + len(slack_cols)
    for k, i in enumerate(art_cols):
        a[i][first_art + k] = Fraction(1)
        basis[i] = first_art + k

    tab = _Tableau(a, b, basis, names)
    sign = Fraction(1) if problem.sense == "max" else Fraction(-1)
    objective_text = " + ".join(f"{_fmt(c)}·{v}" for c, v in zip(problem.objective, problem.variables))
    steps = [
        f"Крок 1. Цільова функція: Z = {objective_text} → {problem.sense}",
        f"Крок 2. Зведення до канонічної форми: додано {len(slack_cols)} балансових (s) і "
        f"{len(art_cols)} штучних (w) змінних; усі змінні невід’ємні",
        f"Крок 3. Початковий базис: {', '.join(names[j] for j in basis)}",
    ]

    real_cols = set(range(first_art))
    if art_cols:
        c1 = [Fraction(0)] * total
        for k in range(len(art_cols)):
            c1[first_art + k] = Fraction(-1)
        tab.maximize(c1, set(range(total)), steps, "Фаза 1")
        if tab.value(c1) < 0:
            steps.append("Фаза 1 завершилася з ненульовими штучними змінними: допустимих розв’язків немає")
            return {"status": "no_solution", "result": "Допустимих розв’язків немає", "result_latex": None,
                    "steps": steps, "plot": None}
        # Виводимо штучні змінні з нульовим значенням з базису або видаляємо надлишкові рядки
        for i in reversed(range(len(tab.basis))):
            if tab.basis[i] >= first_art:
                col = next((j for j in real_cols if tab.a[i][j] != 0), None)
                if col is None:
                    del tab.a[i], tab.b[i], tab.basis[i]
                else:
                    tab.pivot(i, col)
        steps.append("Фаза 1 завершена: знайдено допустимий базисний розв’язок")

    c2 = [Fraction(0)] * total
    for j in range(n):
        c2[j] = sign * problem.objective[j]
    outcome = tab.maximize(c2, real_cols, steps, "Фаза 2" if art_cols else "Симплекс")
    if outcome == "unbounded":
        steps.append("Цільова функція необмежена на допустимій множині")
        return {"status": "no_solution", "result": "Цільова функція необмежена", "result_latex": None,
                "steps": steps, "plot": None}

    values = [Fraction(0)] * total
    for i, j in enumerate(tab.basis):
        values[j] = tab.b[i]
    optimum = sum((c * values[j] for j, c in enumerate(problem.objective)), Fraction(0))
    assignment = ", ".join(f"{v} = {_fmt(values[j])}" for j, v in enumerate(problem.variables))
    steps.append(f"Оптимальний план: {assignment}")
    steps.append(f"Оптимальне значення: Z{problem.sense} = {_fmt(optimum)}")
    latex = ",\\ ".join(f"{v} = {sp.latex(sp.Rational(values[j].numerator, values[j].denominator))}"
                        for j, v in enumerate(problem.variables))
    latex += f",\\ Z_{{\\{problem.sense}}} = {sp.latex(sp.Rational(optimum.numerator, optimum.denominator))}"
    return {"status": "success", "result": f"{assignment}; Z{problem.sense} = {_fmt(optimum)}",
            "result_latex": latex, "steps": steps, "plot": _lp_plot(problem, values)}


def _lp_plot(problem: LinearProblem, values: list[Fraction]):
    """Для задач із двома змінними – прямі обмежень та оптимальна точка."""
    if len(problem.variables) != 2:
        return None
    opt_x, opt_y = float(values[0]), float(values[1])
    limit = max([opt_x, opt_y, 1.0] + [float(rhs / c) for coeffs, _, rhs in problem.rows
                                       for c in coeffs if c > 0 and rhs > 0]) * 1.25
    traces = []
    for k, (coeffs, rel, rhs) in enumerate(problem.rows, start=1):
        a1, a2 = float(coeffs[0]), float(coeffs[1])
        if a2 != 0:
            xs = [0.0, limit]
            ys = [(float(rhs) - a1 * x) / a2 for x in xs]
        elif a1 != 0:
            xs = [float(rhs) / a1] * 2
            ys = [0.0, limit]
        else:
            continue
        label = f"{_fmt(a1)}·{problem.variables[0]} + {_fmt(a2)}·{problem.variables[1]} {rel} {_fmt(rhs)}"
        traces.append({"x": xs, "y": ys, "name": f"({k}) {label}", "mode": "lines"})
    traces.append({"x": [opt_x], "y": [opt_y], "name": "Оптимум", "mode": "markers"})
    return {"traces": traces, "x_label": problem.variables[0], "y_label": problem.variables[1],
            "x_range": [0, limit], "y_range": [0, limit]}


def solve_lp(expression: str, options: dict) -> dict:
    return simplex(parse_lp(expression))
