"""Тести обчислювального ядра: еталонні значення з пояснювальної записки (T-07, T-08, T-14, T-17, T-18)."""

import math

import pytest

from compute.engine import compute
from compute.safe_parser import InputError


def symbolic(expression, operation="solve", **options):
    return compute({"expression": expression, "type": "symbolic", "operation": operation, "options": options})


def test_solve_quadratic_t08():
    result = symbolic("x**2 - 4")
    assert result["status"] == "success"
    assert result["result"] == "[-2, 2]"
    assert len(result["steps"]) >= 3


def test_solve_equation_with_equals_sign():
    assert symbolic("x**2 - 5*x + 6 = 0")["result"] == "[2, 3]"


def test_no_real_solution_t14():
    result = symbolic("x**2 + 1", "solve")
    assert result["status"] == "no_solution"
    assert "Дійсних розв’язків немає" in result["steps"][-1]


def test_integrate_by_parts_t07():
    result = symbolic("integrate(x**2*sin(x), x)")
    assert result["operation"] == "integrate"
    assert result["result"] == "-x**2*cos(x) + 2*x*sin(x) + 2*cos(x) + C"
    text = "\n".join(result["steps"])
    assert "Інтегрування частинами" in text
    assert result["plot"] is not None


def test_differentiate_with_call_syntax():
    result = symbolic("diff(sin(x)*exp(x), x)")
    assert result["operation"] == "differentiate"
    assert result["plot"] is not None
    assert "exp(x)" in result["result"]


def test_simplify_operation_without_call():
    result = compute({"expression": "(x**2 - 1)/(x - 1)", "type": "symbolic", "operation": "simplify",
                      "options": {}})
    assert result["result"] == "x + 1"


def test_ode_value_t18():
    # y' = -2y, y(0) = 1 на [0; 5]: точний розв’язок y = exp(-2t), y(5) = exp(-10) ≈ 4.54e-5
    result = compute({"expression": "-2*y", "type": "numeric", "operation": "ode",
                      "options": {"t0": 0, "t1": 5, "y0": 1}})
    assert result["status"] == "success"
    assert math.isclose(float(result["result"]), math.exp(-10), rel_tol=1e-4)
    assert result["plot"]["x_label"] == "t"


def test_newton_root():
    result = compute({"expression": "x**2 - 2", "type": "numeric", "operation": "root",
                      "options": {"x0": 1}})
    assert result["status"] == "success"
    assert math.isclose(float(result["result"]), math.sqrt(2), rel_tol=1e-9)


def test_numeric_rejects_symbolic_operation():
    with pytest.raises(InputError):
        compute({"expression": "x", "type": "numeric", "operation": "integrate", "options": {}})


def test_ode_requires_t1_greater_than_t0():
    with pytest.raises(InputError):
        compute({"expression": "-2*y", "type": "numeric", "operation": "ode",
                 "options": {"t0": 5, "t1": 0, "y0": 1}})


@pytest.mark.parametrize("operation", ["integrate", "differentiate", "simplify", "factor", "expand"])
def test_equation_with_non_solve_operation_is_rejected(operation):
    with pytest.raises(InputError, match="Розв’язати рівняння"):
        compute({"type": "symbolic", "operation": operation, "expression": "x**2 - 5*x + 6 = 0"})


def test_equation_without_analytic_solution_is_not_a_server_error():
    # SymPy не розв'язує cos x = x аналітично: очікується no_solution з порадою, а не збій обчислювача
    result = symbolic("cos(x) = x")
    assert result["status"] == "no_solution"
    assert any("Ньютона" in step for step in result["steps"])


@pytest.mark.parametrize("expression, status", [("exp(x) = 0", "no_solution"), ("2 = 2", "success")])
def test_equation_that_simplifies_to_constant(expression, status):
    assert symbolic(expression)["status"] == status


def test_equation_with_constant_value_is_rejected_for_other_operations():
    with pytest.raises(InputError):
        symbolic("exp(x) = 0", "integrate")


def test_absolute_value_equation_is_solved_over_reals():
    result = symbolic("abs(x) - 1 = 0")
    assert result["status"] == "success"
    assert result["result"] == "[-1, 1]"


@pytest.mark.parametrize("expression, x0, expected", [("abs(x) - 1", 3, 1.0), ("(x**2 - 1)/(x - 1)", 0.5, -1.0)])
def test_newton_handles_abs_and_removable_singularity(expression, x0, expected):
    result = compute({"expression": expression, "type": "numeric", "operation": "root", "options": {"x0": x0}})
    assert result["status"] == "success"
    assert math.isclose(float(result["result"]), expected, abs_tol=1e-9)


def test_newton_undefined_point_returns_no_solution():
    # (x² − 1)/(x − 1) не визначена при x = 1: контрольований результат замість ZeroDivisionError
    result = compute({"expression": "(x**2 - 1)/(x - 1)", "type": "numeric", "operation": "root",
                      "options": {"x0": 1}})
    assert result["status"] == "no_solution"
