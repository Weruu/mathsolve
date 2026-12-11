"""Безпечний розбір вхідних виразів MathSolve.

Вхідний рядок ніколи не передається у eval(), exec(), sympify() або parse_expr().
Спочатку рядок розбирається стандартним модулем ast у дерево, яке перевіряється
за білим списком вузлів і обмеженнями. Лише після цього дерево перетворюється на
об’єкти SymPy власним обходом (функція _convert).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

import sympy as sp

from .errors import InputError
from .latex_input import to_python

MAX_LENGTH = 512          # максимальна довжина виразу, символів
MAX_DEPTH = 40            # максимальна глибина AST
MAX_NODES = 200           # максимальна кількість вузлів AST
MAX_EXPONENT = 1000       # максимальний модуль показника степеня

VARIABLES = {"x", "y", "z", "t", "a", "b", "c", "n", "k"}
CONSTANTS = {"pi": sp.pi, "E": sp.E}
FUNCTIONS = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "exp": sp.exp,
    "log": sp.log,
    "sqrt": sp.sqrt,
    "abs": sp.Abs,
}
# Операції, які можна задати викликом на верхньому рівні, наприклад integrate(x**2, x)
OPERATIONS = {"solve", "diff", "integrate", "simplify", "factor", "expand"}


@dataclass
class ParsedInput:
    call: str | None                       # назва операції з виклику або None
    args: list = field(default_factory=list)  # список об’єктів SymPy
    source: str = ""                       # текст, введений користувачем
    python: str = ""                       # вираз у синтаксисі Python після перетворення з LaTeX
    from_latex: bool = False               # чи було перетворення з LaTeX/«^»


def _pos(node: ast.AST) -> int | None:
    """Позиція вузла у нормалізованому рядку (з 1); перераховується у parse_input."""
    offset = getattr(node, "col_offset", None)
    return None if offset is None else offset + 1


def _check_structure(tree: ast.AST) -> None:
    nodes = 0

    def walk(node: ast.AST, depth: int) -> None:
        nonlocal nodes
        if isinstance(node, (ast.expr_context, ast.Expression)):
            pass
        else:
            nodes += 1
        if depth > MAX_DEPTH:
            raise InputError("Вираз занадто вкладений", "EXPRESSION_TOO_COMPLEX")
        if nodes > MAX_NODES:
            raise InputError("Вираз містить занадто багато елементів", "EXPRESSION_TOO_COMPLEX")
        for child in ast.iter_child_nodes(node):
            walk(child, depth + 1)

    walk(tree, 0)


def _convert(node: ast.AST, top_level: bool = False):
    """Перетворює перевірений вузол AST на об’єкт SymPy."""
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InputError("Допустимі лише числові константи")
        return sp.Integer(value) if isinstance(value, int) else sp.Float(value)

    if isinstance(node, ast.Name):
        if node.id in VARIABLES:
            return sp.Symbol(node.id)
        if node.id in CONSTANTS:
            return CONSTANTS[node.id]
        raise InputError(f"Невідоме ім’я: {node.id}", position=_pos(node))

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        operand = _convert(node.operand)
        return -operand if isinstance(node.op, ast.USub) else operand

    if isinstance(node, ast.BinOp):
        left = _convert(node.left)
        if isinstance(node.op, ast.Pow):
            # Числовий показник (2, -1, 1/2) обмежено за модулем, що захищає від x**(10**9);
            # символьний показник (2**x, E**x) дозволено: він не породжує великих обчислень сам по собі
            exponent = _convert(node.right)
            if isinstance(exponent, list):
                raise InputError("Показник степеня має бути виразом", position=_pos(node.right))
            if exponent.is_number and exponent.is_real is not False and abs(float(exponent)) > MAX_EXPONENT:
                raise InputError("Показник степеня за модулем не може перевищувати 1000",
                                 "EXPRESSION_TOO_COMPLEX", position=_pos(node.right))
            return left ** exponent
        right = _convert(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        raise InputError("Недозволений оператор", position=_pos(node))

    if isinstance(node, ast.Compare):
        if len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            return sp.Eq(_convert(node.left), _convert(node.comparators[0]))
        raise InputError("Дозволена лише рівність «=»", position=_pos(node))

    if isinstance(node, (ast.List, ast.Tuple)):
        return [_convert(elt) for elt in node.elts]

    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise InputError("Недозволений виклик функції", position=_pos(node))
        if node.keywords:
            raise InputError("Ключові аргументи не підтримуються", position=_pos(node))
        name = node.func.id
        if top_level and name in OPERATIONS:
            return ("op", name, [_convert(arg) for arg in node.args])
        if name in FUNCTIONS:
            return FUNCTIONS[name](*[_convert(arg) for arg in node.args])
        raise InputError(f"Недозволена функція: {name}", position=_pos(node))

    raise InputError("Недозволена конструкція у виразі", position=_pos(node))

_UNICODE_SAME_LENGTH = str.maketrans({"−": "-", "–": "-", "×": "*", "·": "*", "⋅": "*", "÷": "/"})
_UNICODE_POWERS = {"²": "**2", "³": "**3"}


def _normalize_relations(text: str) -> tuple[str, list[int]]:
    """Готує рядок до ast.parse: «=» → «==», система «a; b» → «[a, b]».

    Повертає новий рядок і для кожного його символу – індекс відповідного символу у вхідному рядку,
    щоб позиція синтаксичної помилки вказувала на те, що ввів користувач.
    """
    chars: list[str] = []
    mapping: list[int] = []
    system = ";" in text
    if system:
        chars.append("["); mapping.append(0)
    for i, ch in enumerate(text):
        prev = text[i - 1] if i else ""
        nxt = text[i + 1] if i + 1 < len(text) else ""
        if ch == "=" and prev not in "=<>!" and nxt != "=":
            chars.extend("=="); mapping.extend((i, i))
        elif ch == ";" and system:
            chars.append(","); mapping.append(i)
        else:
            chars.append(ch); mapping.append(i)
    if system:
        chars.append("]"); mapping.append(max(len(text) - 1, 0))
    return "".join(chars), mapping or [0]


def parse_input(text: str) -> ParsedInput:
    """Розбирає вираз користувача і повертає ParsedInput або піднімає InputError."""
    if not isinstance(text, str):
        raise InputError("Вираз має бути рядком")
    source = text.strip()
    if not source:
        raise InputError("Вираз порожній")
    if len(source) > MAX_LENGTH:
        raise InputError("Вираз довший за 512 символів", "EXPRESSION_TOO_COMPLEX", position=MAX_LENGTH + 1)

    # Типографські символи Unicode: −, ×, ·, ÷ замінюються без зміни довжини рядка,
    # ², ³ – на **2, **3 (після цього позицію помилки вже не можна точно зіставити з введенням)
    typed = source.translate(_UNICODE_SAME_LENGTH)
    exact_positions = True
    if any(ch in typed for ch in _UNICODE_POWERS):
        for ch, repl in _UNICODE_POWERS.items():
            typed = typed.replace(ch, repl)
        exact_positions = False

    python, from_latex = to_python(typed)
    normalized, mapping = _normalize_relations(python)
    if not exact_positions:
        from_latex = True

    def original_position(pos: int | None) -> int | None:
        # Позицію можна точно зіставити з введенням лише без перетворення з LaTeX
        if pos is None or from_latex:
            return None
        index = min(max(pos - 1, 0), len(mapping) - 1)
        return max(1, min(mapping[index] + 1, len(source)))

    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        position = original_position(exc.offset or 1)
        where = f" у позиції {position}" if position else ""
        raise InputError(f"Синтаксична помилка{where}", position=position) from None

    _check_structure(tree)
    try:
        result = _convert(tree.body, top_level=True)
    except InputError as exc:
        exc.position = original_position(exc.position)
        raise

    if isinstance(result, tuple) and result and result[0] == "op":
        _, name, args = result
        return ParsedInput(call=name, args=args, source=source, python=python, from_latex=from_latex)
    return ParsedInput(call=None, args=[result], source=source, python=python, from_latex=from_latex)
