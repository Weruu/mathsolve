"""Спільні фікстури тестів MathSolve.

Обчислювальний сервіс і вебзастосунок запускаються в тому самому процесі pytest:
вебзастосунок викликає обчислювач через підмінений транспорт (Flask test client).
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))            # пакет compute
sys.path.insert(0, str(ROOT / "web"))    # пакет app (вебзастосунок)

import pytest  # noqa: E402

from app import create_app  # noqa: E402
from compute.app import create_app as create_compute_app  # noqa: E402


@pytest.fixture(scope="session")
def compute_client():
    return create_compute_app().test_client()


@pytest.fixture
def web_app(tmp_path, compute_client, monkeypatch):
    db_file = tmp_path / "test.db"
    app = create_app({
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file}",
        "TESTING": True,
        "JWT_COOKIE_SECURE": False,
        "BCRYPT_ROUNDS": 4,   # мінімальний work factor лише для швидкості тестів; у роботі – 12
    })

    def post(path, payload, timeout_s):
        response = compute_client.post(path, json=payload)
        return response.status_code, response.get_json()

    app.extensions["task_manager"]._post = post
    yield app
    from app.models import db
    with app.app_context():
        db.session.remove()
        db.engine.dispose()   # закриваємо з’єднання SQLite, щоб тимчасовий файл можна було видалити


@pytest.fixture
def client(web_app):
    return web_app.test_client()
