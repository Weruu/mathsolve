"""Тести власних числових методів (ТЗ, F3) з еталонами SciPy: RK4 проти solve_ivp, симплекс проти linprog."""

import math

import pytest
from scipy.integrate import solve_ivp
from scipy.optimize import linprog

from compute.engine import compute
from compute.errors import InputError
from compute.numeric import parse_lp, rk4, simplex


def numeric(expression, operation, **options):
    return compute({"expression": expression, "type": "numeric", "operation": operation, "options": options})


# ---------------------------------------------------------------- RK4

@pytest.mark.parametrize("expression, exact", [
    ("-2*y", lambda t: math.exp(-2 * t)),                     # y' = -2y, y(0) = 1
    ("t", lambda t: 1 + t * t / 2),                           # y' = t, y(0) = 1
    ("y*cos(t)", lambda t: math.exp(math.sin(t))),            # y' = y cos t, y(0) = 1
])
def test_rk4_matches_exact_solution(expression, exact):
    result = numeric(expression, "ode", t0=0, t1=3, y0=1, n=1000)
    assert result["status"] == "success"
    assert math.isclose(float(result["result"]), exact(3), rel_tol=1e-8)


def test_rk4_has_fourth_order_convergence():
    # Зменшення кроку вдвічі має зменшувати похибку приблизно в 2^4 = 16 разів
    errors = []
    for n in (20, 40, 80):
        res = rk4(lambda t, y: -2 * y, 0.0, 2.0, 1.0, n)
        errors.append(abs(res.ys[-1] - math.exp(-4)))
    assert 12 < errors[0] / errors[1] < 20
    assert 12 < errors[1] / errors[2] < 20


def test_rk4_agrees_with_scipy_solve_ivp():
    result = numeric("t - y**2", "ode", t0=0, t1=2, y0=0.5, n=2000)
    reference = solve_ivp(lambda t, y: [t - y[0] ** 2], (0, 2), [0.5], rtol=1e-11, atol=1e-12)
    assert math.isclose(float(result["result"]), reference.y[0, -1], rel_tol=1e-7)


def test_rk4_steps_contain_method_details():
    steps = "\n".join(numeric("-2*y", "ode", t0=0, t1=1, y0=1)["steps"])
    assert "k1 =" in steps and "правилом Рунге" in steps


def test_rk4_overflow_reports_no_solution():
    result = numeric("y**2", "ode", t0=0, t1=5, y0=1, n=1000)   # розв’язок 1/(1−t) розбігається при t=1
    assert result["status"] == "no_solution"


@pytest.mark.parametrize("options", [{"t0": 1, "t1": 0}, {"n": 5}, {"n": 10**6}, {"t0": "abc"}])
def test_rk4_rejects_bad_options(options):
    with pytest.raises(InputError):
        numeric("-2*y", "ode", **options)


def test_ode_rejects_foreign_variables():
    with pytest.raises(InputError):
        numeric("x*y", "ode", t0=0, t1=1, y0=1)


# ---------------------------------------------------------------- Ньютон

def test_newton_transcendental_equation():
    result = numeric("cos(x) - x", "root", x0=1)
    assert result["status"] == "success"
    assert math.isclose(float(result["result"]), 0.7390851332, rel_tol=1e-9)


@pytest.mark.parametrize("expression", ["cos(x) = x", "cos(x) - x = 0", "x = cos(x)"])
def test_newton_accepts_equation_form(expression):
    # Саме рівняння з «=» сервіс рекомендує розв’язувати методом Ньютона (recommend.py, правило 4)
    result = numeric(expression, "root", x0=1)
    assert result["status"] == "success"
    assert math.isclose(float(result["result"]), 0.7390851332, rel_tol=1e-9)


def test_newton_rejects_system():
    with pytest.raises(InputError):
        numeric("[x + 1 = 0, x - 1 = 0]", "root", x0=1)


def test_newton_zero_derivative():
    result = numeric("x**2 + 1", "root", x0=0)
    assert result["status"] == "no_solution"


# ---------------------------------------------------------------- симплекс-метод

LP_CASES = [
    ("max 3x + 5y; x <= 4; 2y <= 12; 3x + 2y <= 18", 36),
    ("min 2x + 3y; x + y >= 4; x + 3y >= 6; x <= 10", 9),
    ("max x + 2y + 3z; x + y + z = 10; x - y >= 1; z <= 4", 20.5),
    ("max 5x + 4y; 6x + 4y <= 24; x + 2y <= 6; -x + y <= 1; y <= 2", 21),
]


@pytest.mark.parametrize("text, expected", LP_CASES)
def test_simplex_optimum(text, expected):
    result = numeric(text, "simplex")
    assert result["status"] == "success"
    assert result["result"].endswith(f"= {expected:g}")


@pytest.mark.parametrize("text, _", LP_CASES)
def test_simplex_agrees_with_scipy_linprog(text, _):
    problem = parse_lp(text)
    sign = -1 if problem.sense == "max" else 1
    c = [sign * float(v) for v in problem.objective]
    a_ub, b_ub, a_eq, b_eq = [], [], [], []
    for coeffs, rel, rhs in problem.rows:
        row = [float(v) for v in coeffs]
        if rel == "<=":
            a_ub.append(row); b_ub.append(float(rhs))
        elif rel == ">=":
            a_ub.append([-v for v in row]); b_ub.append(-float(rhs))
        else:
            a_eq.append(row); b_eq.append(float(rhs))
    ref = linprog(c, A_ub=a_ub or None, b_ub=b_ub or None, A_eq=a_eq or None, b_eq=b_eq or None,
                  method="highs")
    own = simplex(problem)
    own_value = float(own["result"].rsplit("=", 1)[1])
    assert math.isclose(own_value, sign * ref.fun, rel_tol=1e-9)


def test_simplex_unbounded_and_infeasible():
    assert numeric("max x + y; x - y <= 1", "simplex")["result"] == "Цільова функція необмежена"
    assert numeric("max x + y; x + y <= 1; x + y >= 3", "simplex")["result"] == "Допустимих розв’язків немає"


def test_simplex_plot_for_two_variables():
    plot = numeric("max 3x + 5y; x <= 4; 2y <= 12; 3x + 2y <= 18", "simplex")["plot"]
    assert len(plot["traces"]) == 4            # три обмеження та оптимальна точка
    assert plot["traces"][-1]["x"] == [2.0] and plot["traces"][-1]["y"] == [6.0]


@pytest.mark.parametrize("text", [
    "max x*y; x <= 1",                          # нелінійна цільова функція
    "max x + y",                                # немає обмежень
    "max x + y; x < 1",                         # строга нерівність не підтримується
    "max x + y; __import__('os') <= 1",         # недозволена функція в обмеженні
])
def test_simplex_rejects_invalid_problems(text):
    with pytest.raises(InputError):
        numeric(text, "simplex")


def test_address_space_limit_is_relative_to_current_size(tmp_path):
    from compute import worker
    statm = tmp_path / "statm"
    statm.write_text("250000 20000 5000 1 0 30000 0\n", encoding="ascii")
    current = worker.current_address_space(str(statm))
    if current is None:            # Windows: os.sysconf недоступний
        assert worker.address_space_limit(None) is None
        return
    assert current == 250000 * __import__("os").sysconf("SC_PAGE_SIZE")
    assert worker.address_space_limit(current) == current + worker.MEMORY_HEADROOM_BYTES


def test_address_space_limit_missing_proc_returns_none(tmp_path):
    from compute import worker
    assert worker.current_address_space(str(tmp_path / "absent")) is None
    assert worker.address_space_limit(None) is None
