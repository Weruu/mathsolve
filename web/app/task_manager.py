"""Task Manager: контроль паралельності, виклик обчислювального сервісу, єдина модель помилок."""

from __future__ import annotations

import logging
import threading
from typing import Callable

import requests

logger = logging.getLogger("mathsolve.task_manager")

# post(path, payload, timeout_s) -> (status_code, json_dict); підміняється в тестах
Post = Callable[[str, dict, float], tuple[int, dict]]


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after: int | None = None,
                 position: int | None = None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after
        self.position = position      # позиція помилки у виразі для підсвічування в інтерфейсі

    def to_dict(self, request_id: str = "") -> dict:
        data = {"code": self.code, "message": self.message, "request_id": request_id}
        if self.position is not None:
            data["position"] = self.position
        return data


class TaskManager:
    """Обмежує кількість одночасних обчислень на екземпляр і звертається до /compute."""

    def __init__(self, compute_url: str, max_parallel: int = 4, timeout_s: float = 12.0,
                 post: Post | None = None):
        self._compute_url = compute_url.rstrip("/")
        self._timeout_s = timeout_s
        self._slots = threading.BoundedSemaphore(max_parallel)
        self._post = post or self._http_post

    # --- транспорт ---
    def _http_post(self, path: str, payload: dict, timeout_s: float) -> tuple[int, dict]:
        response = requests.post(f"{self._compute_url}{path}", json=payload, timeout=timeout_s)
        return response.status_code, response.json()

    # --- публічні методи ---
    def run(self, payload: dict) -> dict:
        if not self._slots.acquire(blocking=False):
            raise ServiceError(503, "COMPUTE_CAPACITY_EXCEEDED",
                               "Сервер зайнятий, спробуйте пізніше", retry_after=5)
        try:
            status, body = self._post("/compute", payload, self._timeout_s)
        except requests.Timeout:
            raise ServiceError(504, "COMPUTATION_TIMEOUT", "Перевищено час обчислення") from None
        except requests.RequestException:
            logger.error("compute service unavailable")
            raise ServiceError(503, "COMPUTE_UNAVAILABLE", "Обчислювальний сервіс недоступний",
                               retry_after=5) from None
        finally:
            self._slots.release()
        return self._unwrap(status, body)

    def validate(self, expression: str) -> dict:
        try:
            status, body = self._post("/validate", {"expression": expression}, self._timeout_s)
        except requests.RequestException:
            raise ServiceError(503, "COMPUTE_UNAVAILABLE", "Обчислювальний сервіс недоступний",
                               retry_after=5) from None
        return self._unwrap(status, body)

    # --- внутрішнє ---
    @staticmethod
    def _unwrap(status: int, body: dict) -> dict:
        if status == 200:
            return body
        error = body.get("error", {}) if isinstance(body, dict) else {}
        code = error.get("code", "COMPUTE_FAILED")
        message = error.get("message", "Помилка обчислення")
        if status == 400:
            raise ServiceError(400, code, message, position=error.get("position"))
        if status == 504:
            raise ServiceError(504, "COMPUTATION_TIMEOUT", "Перевищено час обчислення")
        if status == 503:
            raise ServiceError(503, code, message, retry_after=5)
        raise ServiceError(502, "COMPUTE_FAILED", "Внутрішня помилка обчислювача")
