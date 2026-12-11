"""Перетворення введення у нотації LaTeX на синтаксис Python/SymPy (ТЗ, п. 4.5.1).

Перетворення текстове і не виконує жодного коду: результат далі проходить ту саму
перевірку білим списком AST, що й звичайне введення (safe_parser.parse_input).
Підтримується підмножина LaTeX, достатня для навчальних задач:
\\frac{a}{b}, \\sqrt{a}, \\sqrt[n]{a}, a^{b}, \\cdot, \\times, \\sin, \\cos, \\tan, \\exp, \\ln, \\log,
\\pi, e^{...}, \\left( \\right), \\int f \\, dx, \\frac{d}{dx} f, неявне множення (2x, 3(x+1), (x+1)(x-1)).
"""

from __future__ import annotations

import re

from .errors import InputError

_FUNCS = {"sin": "sin", "cos": "cos", "tan": "tan", "tg": "tan", "exp": "exp", "ln": "log",
          "log": "log", "arcsin": None, "arccos": None}
_SPACING = re.compile(r"\\[,;:!]|\\ |\\quad|\\qquad")
_FUNC_NAMES = ("sqrt", "sin", "cos", "tan", "exp", "log", "abs", "integrate", "diff", "solve",
               "simplify", "factor", "expand", "pi")


def looks_like_latex(text: str) -> bool:
    return "\\" in text or "{" in text


def _read_group(text: str, start: int) -> tuple[str, int]:
    """Повертає вміст групи {...} або один символ/токен, що починається з позиції start."""
    while start < len(text) and text[start] == " ":
        start += 1
    if start >= len(text):
        raise InputError("Незавершена конструкція LaTeX", position=start + 1)
    if text[start] == "{":
        depth, i = 0, start
        while i < len(text):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    return text[start + 1:i], i + 1
            i += 1
        raise InputError("Незакрита фігурна дужка у LaTeX", position=start + 1)
    if text[start] == "\\":
        match = re.match(r"\\[A-Za-z]+", text[start:])
        if match:
            return match.group(0), start + len(match.group(0))
    match = re.match(r"\d+(?:\.\d+)?|[A-Za-z]", text[start:])
    if match:
        return match.group(0), start + len(match.group(0))
    return text[start], start + 1


def _convert(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            match = re.match(r"\\([A-Za-z]+)", text[i:])
            if not match:
                raise InputError("Невідома команда LaTeX", position=i + 1)
            cmd = match.group(1)
            i += len(match.group(0))
            if cmd in ("left", "right"):
                continue
            if cmd in ("cdot", "times"):
                out.append("*")
            elif cmd == "pi":
                out.append("(pi)")  # дужки дають змогу вставити неявне множення: 2\pi x → 2*(pi)*x
            elif cmd == "frac":
                num, i = _read_group(text, i)
                den, i = _read_group(text, i)
                if num.strip() == "d" and re.fullmatch(r"d\s*[a-z]", den.strip()):
                    var = den.strip()[-1]
                    body, i = _read_group(text, i) if i < len(text) and text[i:].lstrip().startswith("{") \
                        else (text[i:], len(text))
                    out.append(f"diff({_convert(body)}, {var})")
                else:
                    out.append(f"(({_convert(num)})/({_convert(den)}))")
            elif cmd == "sqrt":
                if i < len(text) and text[i] == "[":
                    end = text.index("]", i)
                    degree = _convert(text[i + 1:end])
                    i = end + 1
                    arg, i = _read_group(text, i)
                    out.append(f"(({_convert(arg)})**(1/({degree})))")
                else:
                    arg, i = _read_group(text, i)
                    out.append(f"sqrt({_convert(arg)})")
            elif cmd == "int":
                match_dx = re.search(r"(?:\\,|\s)*d([a-z])\s*$", text[i:])
                if not match_dx:
                    raise InputError("Для \\int вкажіть диференціал, наприклад dx", position=i + 1)
                body = text[i:i + match_dx.start()]
                out.append(f"integrate({_convert(body)}, {match_dx.group(1)})")
                i = len(text)
            elif cmd in _FUNCS:
                name = _FUNCS[cmd]
                if name is None:
                    raise InputError(f"Функція \\{cmd} не підтримується", position=i)
                rest = text[i:].lstrip()
                skipped = len(text[i:]) - len(rest)
                if rest.startswith("(") or rest.startswith("\\left("):
                    out.append(name)  # аргумент у дужках обробиться далі
                    i += skipped
                else:
                    arg, i = _read_group(text, i)
                    out.append(f"{name}({_convert(arg)})")
            else:
                raise InputError(f"Команда \\{cmd} не підтримується", position=i - len(cmd))
            continue
        if ch == "^":
            arg, i = _read_group(text, i + 1)
            out.append(f"**({_convert(arg)})")
            continue
        if ch in "{}":
            out.append("(" if ch == "{" else ")")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _implicit_multiplication(expr: str) -> str:
    """Вставляє «*» там, де в математичній нотації множення неявне: 2x, 2(x+1), )(, )x, x(…)."""
    # Імена функцій тимчасово замінюються маркерами з великих літер, щоб правила нижче їх не розірвали
    protected = {name: f"\x00{chr(65 + n)}\x00" for n, name in enumerate(_FUNC_NAMES)}
    for name, token in protected.items():
        expr = re.sub(rf"\b{name}\b", token, expr)
    expr = re.sub(r"(\d)\s*([A-Za-z(\x00])", r"\1*\2", expr)
    expr = re.sub(r"\)\s*([A-Za-z0-9(\x00])", r")*\1", expr)
    expr = re.sub(r"\b([a-z])\s+(?=[a-z(\x00])", r"\1*", expr)
    for name, token in protected.items():
        expr = expr.replace(token, name)
    return expr


def to_python(text: str) -> tuple[str, bool]:
    """Повертає (вираз у синтаксисі Python, чи було перетворення з LaTeX)."""
    source = text.strip().strip("$").strip()
    converted = False
    if looks_like_latex(source):
        source = _SPACING.sub(" ", source)
        source = re.sub(r"\be\^", "E^", source)
        source = _convert(source)
        converted = True
    if "^" in source:  # поширена звичка: x^2 замість x**2
        source = source.replace("^", "**")
        converted = True
    # Неявне множення (2x, (x+1)(x-1)) у синтаксисі Python завжди є помилкою, тож вставка «*» безпечна
    with_mult = _implicit_multiplication(source)
    if with_mult != source:
        source, converted = with_mult, True
    source = re.sub(r"\*\*\((-?\d+(?:\.\d+)?)\)", r"**\1", source)   # x**(2) → x**2
    source = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", source))
    return re.sub(r"\s+", " ", source).strip(), converted
