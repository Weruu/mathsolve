"""Автоматична рекомендація типу обчислень і операції за виглядом виразу (ТЗ, F2).

Рекомендація є підказкою для інтерфейсу: користувач може її застосувати або залишити свій вибір.
Правила (у порядку перевірки):
1. запис «max …; …» або «min …; …» – задача лінійного програмування → числове, симплекс-метод;
2. явний виклик операції (integrate(…), diff(…), …) → символьне, відповідна операція;
3. вираз містить лише змінні t та y, причому y є → права частина ОДУ → числове, RK4;
4. рівняння з однією змінною x, що поєднує алгебраїчні та трансцендентні доданки (cos x = x) –
   аналітичного розв’язку зазвичай немає → числове, метод Ньютона;
5. рівняння → символьне, розв’язання; інший вираз → символьне без зміни операції.
"""

from __future__ import annotations

import sympy as sp

from .numeric import looks_like_lp
from .safe_parser import ParsedInput

_CALL_TO_OP = {"diff": "differentiate", "integrate": "integrate", "solve": "solve",
               "simplify": "simplify", "factor": "factor", "expand": "expand"}


def recommend(text: str, parsed: ParsedInput | None) -> dict:
    if looks_like_lp(text):
        return {"type": "numeric", "operation": "simplex",
                "reason": "Задача лінійного програмування: рекомендовано симплекс-метод"}
    if parsed is None:
        return {"type": None, "operation": None, "reason": ""}
    if parsed.call:
        return {"type": "symbolic", "operation": _CALL_TO_OP[parsed.call],
                "reason": "Операцію задано у виразі"}
    target = parsed.args[0] if parsed.args else None
    if isinstance(target, list) or target is None:
        return {"type": "symbolic", "operation": "solve", "reason": "Система рівнянь: символьне розв’язання"}

    t, y, x = sp.Symbol("t"), sp.Symbol("y"), sp.Symbol("x")
    is_equation = isinstance(target, sp.Eq)
    expr = target.lhs - target.rhs if is_equation else target
    symbols = expr.free_symbols
    if not is_equation and y in symbols and symbols <= {t, y}:
        return {"type": "numeric", "operation": "ode",
                "reason": "Вираз схожий на праву частину ОДУ y′ = f(t, y): рекомендовано метод RK4"}
    if is_equation and symbols == {x}:
        terms = sp.Add.make_args(sp.expand(expr))
        algebraic = any(term.has(x) and term.is_polynomial(x) for term in terms)
        transcendental = any(term.has(x) and not term.is_polynomial(x) for term in terms)
        if algebraic and transcendental:
            return {"type": "numeric", "operation": "root",
                    "reason": "Рівняння поєднує алгебраїчні й трансцендентні доданки: "
                              "рекомендовано метод Ньютона"}
    if is_equation:
        return {"type": "symbolic", "operation": "solve", "reason": "Рівняння: символьне розв’язання"}
    return {"type": "symbolic", "operation": None, "reason": ""}
