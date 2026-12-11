"""Помилки вхідних даних обчислювального сервісу."""

from __future__ import annotations


class InputError(ValueError):
    """Помилка вхідних даних. Відповідає HTTP 400.

    position – позиція помилкового символу у введеному рядку (з 1) або None, якщо її
    неможливо визначити; використовується інтерфейсом для підсвічування помилки (ТЗ, F2).
    """

    def __init__(self, message: str, code: str = "INVALID_EXPRESSION", position: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.position = position

    def to_dict(self) -> dict:
        data = {"code": self.code, "message": self.message}
        if self.position is not None:
            data["position"] = self.position
        return data
