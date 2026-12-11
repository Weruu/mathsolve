"""Хешування паролів (bcrypt, work factor 12 згідно з ТЗ, п. 4.1.2.3), перевірка email
і обмеження частоти спроб входу."""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque

import bcrypt

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s]{2,}$")
DEFAULT_ROUNDS = 12
# bcrypt враховує лише перші 72 байти пароля; довші паролі відхиляються явно,
# щоб два різні паролі зі спільним початком не давали однаковий хеш
MAX_PASSWORD_BYTES = 72


def hash_password(password: str, rounds: int = DEFAULT_ROUNDS) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=rounds)).decode("ascii")


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def password_too_long(password: str) -> bool:
    return len(password.encode("utf-8")) > MAX_PASSWORD_BYTES


def is_valid_email(email: str) -> bool:
    return len(email) <= 254 and bool(EMAIL_RE.match(email))


class SlidingWindowLimiter:
    """Дозволяє не більше `limit` подій за `window_s` секунд для кожного ключа (IP + email)."""

    def __init__(self, limit: int, window_s: float = 60.0):
        self._limit = limit
        self._window = window_s
        self._events: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, float]:
        """Повертає (дозволено, секунд_до_наступної_спроби)."""
        now = time.monotonic()
        with self._lock:
            events = self._events[key]
            while events and now - events[0] > self._window:
                events.popleft()
            if len(events) >= self._limit:
                return False, max(0.0, self._window - (now - events[0]))
            events.append(now)
            return True, 0.0
