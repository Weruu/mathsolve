"""Запуск обчислення в окремому процесі з таймаутом і лімітом пам’яті.

Кожна задача виконується у дочірньому процесі. Якщо час перевищено, процес примусово
завершується (wall-clock timeout). На Linux (Docker) дочірньому процесу задається
ліміт адресного простору (RLIMIT_AS) і ліміт CPU.
"""

from __future__ import annotations

import multiprocessing as mp

from .engine import compute
from .errors import InputError

# Додаткова пам’ять, яку задача може виділити понад розмір батьківського процесу.
# Дочірній процес після fork успадковує весь адресний простір батька (SymPy, NumPy, стеки потоків –
# близько 1 ГіБ віртуальної пам’яті), тому ліміт RLIMIT_AS задається відносно поточного розміру.
MEMORY_HEADROOM_BYTES = 512 * 1024 * 1024
TIMEOUTS = {"symbolic": 5.0, "numeric": 10.0}
# На платформах без fork (Windows) дочірній процес імпортує SymPy заново (кілька секунд).
# Для таких платформ до таймауту додається запас на запуск; у Docker (Linux, fork) запас 0.
STARTUP_GRACE_S = 0.0 if "fork" in mp.get_all_start_methods() else 15.0


class ComputationTimeout(Exception):
    pass


def _warm_up() -> None:
    """Попереднє завантаження просторів імен lambdify у батьківському процесі.

    Перший виклик sp.lambdify(..., "numpy") виконує імпорт модулів NumPy; якщо це відбувається
    у дочірньому процесі під лімітом пам’яті, імпорт може завершитися помилкою. Після fork
    дочірній процес отримує вже завантажені модулі.
    """
    import sympy as sp
    x = sp.Symbol("x")
    sp.lambdify(x, sp.sin(x) + sp.exp(x), "numpy")(0.5)
    sp.lambdify(x, sp.sin(x), "math")(0.5)


_warm_up()


def current_address_space(statm_path: str = "/proc/self/statm") -> int | None:
    """Поточний розмір віртуального адресного простору процесу, байт (Linux), або None."""
    try:
        import os
        with open(statm_path, encoding="ascii") as fh:
            pages = int(fh.read().split()[0])
        return pages * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def address_space_limit(current: int | None) -> int | None:
    """Ліміт RLIMIT_AS: поточний розмір + запас на обчислення."""
    return None if current is None else current + MEMORY_HEADROOM_BYTES


def _limit_resources(timeout_s: float) -> None:
    try:
        import resource
    except ImportError:  # Windows: ліміти ресурсів недоступні
        return
    try:
        limit = address_space_limit(current_address_space())
        if limit is not None:
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        cpu = int(timeout_s) + 2
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    except (ValueError, OSError):
        pass


def _child(payload: dict, conn, timeout_s: float) -> None:
    _limit_resources(timeout_s)
    try:
        conn.send(("ok", compute(payload)))
    except InputError as exc:
        conn.send(("input_error", (exc.code, exc.message, exc.position)))
    except MemoryError:
        conn.send(("input_error", ("EXPRESSION_TOO_COMPLEX", "Перевищено ліміт пам’яті", None)))
    except Exception as exc:  # внутрішня помилка обчислювача
        conn.send(("internal", repr(exc)))
    finally:
        conn.close()


def run_with_timeout(payload: dict) -> dict:
    """Повертає результат обчислення. Піднімає InputError, ComputationTimeout або RuntimeError."""
    timeout_s = TIMEOUTS.get(payload.get("type"), 5.0)
    ctx = mp.get_context("fork") if "fork" in mp.get_all_start_methods() else mp.get_context()
    parent_conn, child_conn = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_child, args=(payload, child_conn, timeout_s), daemon=True)
    proc.start()
    child_conn.close()
    try:
        if not parent_conn.poll(timeout_s + STARTUP_GRACE_S):
            raise ComputationTimeout(f"Перевищено {timeout_s:g} с")
        kind, data = parent_conn.recv()
    except EOFError:
        proc.join(timeout=1)
        # SIGXCPU (24) – вичерпано ліміт процесорного часу RLIMIT_CPU: це теж перевищення часу
        if proc.exitcode == -24:
            raise ComputationTimeout(f"Перевищено {timeout_s:g} с") from None
        raise RuntimeError("Обчислювальний процес завершився аварійно") from None
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(timeout=1)
        parent_conn.close()

    if kind == "ok":
        return data
    if kind == "input_error":
        code, message, position = data
        raise InputError(message, code, position)
    raise RuntimeError(data)
