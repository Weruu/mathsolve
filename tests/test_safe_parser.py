"""Тести безпечного розбору вхідних виразів (T-09, T-10, T-11 та інші)."""

import pytest

from compute.safe_parser import InputError, parse_input


@pytest.mark.parametrize("text", [
    "x**2 - 4",
    "integrate(x**2*sin(x), x)",
    "solve(x**2 - 5*x + 6, x)",
    "diff(sin(x)*exp(x), x)",
    "x**2 - 5*x + 6 = 0",
    "sqrt(x) + log(x) + abs(x) + tan(x) + cos(x)",
    "simplify((x**2 - 1)/(x - 1))",
])
def test_allowed_expressions_are_parsed(text):
    parsed = parse_input(text)
    assert parsed.args


def test_top_level_call_is_detected():
    parsed = parse_input("integrate(x**2*sin(x), x)")
    assert parsed.call == "integrate"
    assert len(parsed.args) == 2


@pytest.mark.parametrize("text, code", [
    ("__import__('os').system('ls')", "INVALID_EXPRESSION"),       # T-09: імпорт і виклик ОС
    ("open('/etc/passwd')", "INVALID_EXPRESSION"),                # невідома функція
    ("x.__class__", "INVALID_EXPRESSION"),                        # атрибути заборонені
    ("(lambda: 1)()", "INVALID_EXPRESSION"),                      # lambda заборонена
    ("x**1001", "EXPRESSION_TOO_COMPLEX"),                        # T-11: показник понад 1000
    ("'text'", "INVALID_EXPRESSION"),                             # рядкові константи
    ("x +", "INVALID_EXPRESSION"),                                # синтаксична помилка
    ("", "INVALID_EXPRESSION"),                                   # порожній вираз
    ("y9 + 1", "INVALID_EXPRESSION"),                             # невідоме ім’я
])
def test_forbidden_input_is_rejected(text, code):
    with pytest.raises(InputError) as info:
        parse_input(text)
    assert info.value.code == code


def test_length_limit_512():
    # T-10: вираз довший за 512 символів
    with pytest.raises(InputError) as info:
        parse_input("x+" * 257 + "x")
    assert info.value.code == "EXPRESSION_TOO_COMPLEX"


def test_depth_limit_40():
    # Кожен унарний мінус додає рівень AST; 45 рівнів перевищують ліміт 40
    text = "-" * 45 + "x"
    with pytest.raises(InputError) as info:
        parse_input(text)
    assert info.value.code == "EXPRESSION_TOO_COMPLEX"


def test_nested_operation_name_is_not_allowed_inside_expression():
    with pytest.raises(InputError):
        parse_input("x + solve(x, x)")
