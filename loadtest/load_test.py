"""Навантажувальний тест MathSolve (перевірка нефункціональних вимог ТЗ, п. 3).

Сценарій кожного віртуального користувача: реєстрація → вхід → серія задач (символьні й числові)
з паузою «на обдумування» між запитами. Вимірюється час відповіді /api/v1/solve окремо для
символьних і числових задач, частка помилок і кількість відповідей 503 (перевантаження).

Запуск (система має бути розгорнута):
    python loadtest/load_test.py --base-url https://localhost --users 100 --requests 5
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import threading
import time
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)  # самопідписаний сертифікат стенду

TASKS = [
    ("symbolic", "solve", "x**2 - 5*x + 6 = 0", {}),
    ("symbolic", "integrate", "integrate(x**2*sin(x), x)", {}),
    ("symbolic", "differentiate", "diff(sin(x)*exp(x), x)", {}),
    ("symbolic", "simplify", r"\frac{x^2 - 1}{x - 1}", {}),
    ("symbolic", "factor", "x**3 - 6*x**2 + 11*x - 6", {}),
    ("numeric", "ode", "-2*y + sin(t)", {"t0": 0, "t1": 10, "y0": 1, "n": 2000}),
    ("numeric", "root", "cos(x) - x", {"x0": 1}),
    ("numeric", "simplex", "max 3x + 5y; x <= 4; 2y <= 12; 3x + 2y <= 18", {}),
]


class Stats:
    def __init__(self):
        self.lock = threading.Lock()
        self.latency = defaultdict(list)     # тип → список часу відповіді, с
        self.statuses = defaultdict(int)     # HTTP-статус → кількість
        self.active = 0
        self.max_active = 0

    def record(self, kind: str, status: int, seconds: float):
        with self.lock:
            self.statuses[status] += 1
            if status == 200:
                self.latency[kind].append(seconds)


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    k = (len(ordered) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def virtual_user(base: str, n_requests: int, think_s: float, stats: Stats, start_barrier: threading.Barrier):
    session = requests.Session()
    session.verify = False
    email = f"load-{uuid.uuid4().hex[:12]}@example.com"
    password = "LoadTest-2026"
    session.post(f"{base}/api/v1/auth/register", json={"email": email, "password": password,
                                                       "password_confirm": password}, timeout=30)
    login = session.post(f"{base}/api/v1/auth/login", json={"email": email, "password": password}, timeout=30)
    if login.status_code != 200:
        stats.record("login", login.status_code, 0)
        return
    headers = {"X-CSRF-TOKEN": session.cookies.get("csrf_access_token", "")}
    start_barrier.wait()            # усі користувачі починають обчислення одночасно
    with stats.lock:
        stats.active += 1
        stats.max_active = max(stats.max_active, stats.active)
    try:
        for _ in range(n_requests):
            kind, op, expression, options = random.choice(TASKS)
            started = time.perf_counter()
            try:
                response = session.post(f"{base}/api/v1/solve", headers=headers, timeout=30, json={
                    "expression": expression, "type": kind, "operation": op, "options": options})
                status = response.status_code
            except requests.RequestException:
                status = 0
            stats.record(kind, status, time.perf_counter() - started)
            time.sleep(random.uniform(0.5 * think_s, 1.5 * think_s))
    finally:
        with stats.lock:
            stats.active -= 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="https://localhost")
    parser.add_argument("--users", type=int, default=100)
    parser.add_argument("--requests", type=int, default=5)
    parser.add_argument("--think", type=float, default=2.0, help="середня пауза між запитами, с")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    stats = Stats()
    barrier = threading.Barrier(args.users)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.users) as pool:
        for _ in range(args.users):
            pool.submit(virtual_user, args.base_url.rstrip("/"), args.requests, args.think, stats, barrier)
    duration = time.perf_counter() - started

    total = sum(stats.statuses.values())
    summary = {
        "users": args.users,
        "requests_per_user": args.requests,
        "think_time_s": args.think,
        "max_concurrent_users": stats.max_active,
        "duration_s": round(duration, 1),
        "total_solve_requests": total,
        "status_counts": dict(sorted(stats.statuses.items())),
        "error_rate": round(1 - stats.statuses.get(200, 0) / total, 4) if total else None,
    }
    for kind, limit in (("symbolic", 5.0), ("numeric", 10.0)):
        values = stats.latency[kind]
        summary[kind] = {
            "count": len(values),
            "mean_s": round(statistics.fmean(values), 3) if values else None,
            "p50_s": round(percentile(values, 0.50), 3),
            "p95_s": round(percentile(values, 0.95), 3),
            "max_s": round(max(values), 3) if values else None,
            "limit_s": limit,
            "within_limit": bool(values) and max(values) <= limit,
        }
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)


if __name__ == "__main__":
    main()
