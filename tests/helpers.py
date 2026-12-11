"""Допоміжні функції тестів (імпортуються як helpers з каталогу tests)."""


def csrf_headers(client) -> dict:
    token = client.get_cookie("csrf_access_token")
    return {"X-CSRF-TOKEN": token.value if token else ""}


def register_and_login(client, email="student@example.com", password="secret-pass-1"):
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": password,
                                                     "password_confirm": password})
    assert reg.status_code == 201, reg.get_json()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.get_json()
    return login
