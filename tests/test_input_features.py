"""Тести введення (ТЗ, F2): нотація LaTeX, позиція помилки для підсвічування, рекомендація типу."""

import pytest

from compute.engine import compute
from compute.errors import InputError
from compute.recommend import recommend
from compute.safe_parser import parse_input


@pytest.mark.parametrize("latex, python", [
    (r"\frac{x^2 - 1}{x - 1}", "((x**2 - 1)/(x - 1))"),
    (r"\int x^2 \sin x \, dx", "integrate(x**2*sin(x), x)"),
    (r"\sqrt{x} + \ln(x)", "sqrt(x) + log(x)"),
    (r"2x^2 - 5x + 6 = 0", "2*x**2 - 5*x + 6 = 0"),
    (r"(x+1)(x-1)", "(x+1)*(x-1)"),
    (r"2\pi x", "2*(pi)*x"),
    (r"$x^{3} \cdot e^{x}$", "x**3 * E**(x)"),
])
def test_latex_is_converted_to_python(latex, python):
    parsed = parse_input(latex)
    assert parsed.from_latex
    assert parsed.python == python


def test_latex_integral_gives_same_result_as_python_syntax():
    a = compute({"expression": r"\int x^2 \sin x \, dx", "type": "symbolic", "operation": "solve"})
    b = compute({"expression": "integrate(x**2*sin(x), x)", "type": "symbolic", "operation": "solve"})
    assert a["result"] == b["result"]
    assert a["interpreted_as"] == "integrate(x**2*sin(x), x)"


def test_latex_derivative():
    result = compute({"expression": r"\frac{d}{dx}(\sin x \cdot e^{x})", "type": "symbolic",
                      "operation": "solve"})
    assert result["operation"] == "differentiate"
    assert result["result"] == "exp(x)*sin(x) + exp(x)*cos(x)"


@pytest.mark.parametrize("text", [r"\alpha + x", r"\frac{x}{", r"\int x"])
def test_unsupported_latex_is_rejected(text):
    with pytest.raises(InputError):
        parse_input(text)


@pytest.mark.parametrize("text, position", [
    ("x + * 2", 5),           # синтаксична помилка – на символі «*»
    ("x + foo(2)", 5),        # недозволена функція – початок виклику
    ("x**2 + y9", 8),         # невідоме ім’я
    ("x = = 2", 5),           # друга «=» (позиція у введенні, а не у нормалізованому тексті)
    ("x**1001", 4),           # завеликий показник
])
def test_error_position_points_to_wrong_part(text, position):
    with pytest.raises(InputError) as info:
        parse_input(text)
    assert info.value.position == position


@pytest.mark.parametrize("text, kind, operation", [
    ("max 3x + 5y; x <= 4", "numeric", "simplex"),
    ("-2*y + t", "numeric", "ode"),
    ("cos(x) = x", "numeric", "root"),
    ("x**2 - 4 = 0", "symbolic", "solve"),
    ("integrate(x, x)", "symbolic", "integrate"),
    ("[x + y - 3, x - y - 1]", "symbolic", "solve"),
])
def test_type_recommendation(text, kind, operation):
    parsed = None if text.startswith("max") else parse_input(text)
    rec = recommend(text, parsed)
    assert rec["type"] == kind
    assert rec["operation"] == operation
    assert rec["reason"]


def test_symbolic_exponent_is_allowed_but_large_numeric_is_not():
    assert str(parse_input("2**x").args[0]) == "2**x"
    with pytest.raises(InputError):
        parse_input("x**(10**9)")


@pytest.mark.parametrize("text, expected", [
    ("integrate(x**2*sin(x), x)", r"\int x^{2} \sin{\left(x \right)}\, dx"),
    ("[x + y - 3, x - y - 1]", "\\begin{cases}x + y - 3 \\\\ x - y - 1\\end{cases}"),
    (r"\frac{x^2-1}{x-1}", r"\frac{x^{2} - 1}{x - 1}"),
])
def test_validate_returns_input_preview_latex(compute_client, text, expected):
    body = compute_client.post("/validate", json={"expression": text}).get_json()
    assert body["latex"] == expected


def _solve(expression):
    return compute({"expression": expression, "type": "symbolic", "operation": "solve", "options": {}})


@pytest.mark.parametrize("expression", ["[x + y = 3, x - y = 1]", "x + y = 3; x - y = 1", "[x + y - 3, x - y - 1]"])
def test_system_can_be_written_with_equals_or_semicolons(expression):
    result = _solve(expression)
    assert result["status"] == "success"
    assert result["result"] == "{x: 2, y: 1}"


@pytest.mark.parametrize("expression, expected", [("x² − 4 = 0", "[-2, 2]"), ("2·x × 3 = 12", "[2]")])
def test_typographic_unicode_symbols_are_accepted(expression, expected):
    assert _solve(expression)["result"] == expected


def test_error_position_in_second_equation_of_system():
    with pytest.raises(InputError) as info:
        parse_input("x + y = 3; x - * y = 1")
    assert info.value.position == 16
