"""Тести вебзастосунку: автентифікація, CSRF, обчислення, історія, відкликання токенів, обмеження (T-01…T-06, T-15, T-16, T-19)."""

from helpers import csrf_headers, register_and_login

SOLVE = {"expression": "integrate(x**2*sin(x), x)", "type": "symbolic", "operation": "solve", "options": {}}


def test_register_creates_account_t01(client):
    response = client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "secret-pass-1",
                                                          "password_confirm": "secret-pass-1"})
    assert response.status_code == 201
    assert response.get_json()["email"] == "a@example.com"


def test_register_short_password_t02(client):
    response = client.post("/api/v1/auth/register", json={"email": "b@example.com", "password": "1234567"})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_PASSWORD"


def test_register_duplicate_email_t03(client):
    body = {"email": "c@example.com", "password": "secret-pass-1"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 201
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 409
    assert response.get_json()["error"]["message"] == "Обліковий запис з такою поштою вже існує"


def test_login_wrong_password_does_not_reveal_field_t04(client):
    client.post("/api/v1/auth/register", json={"email": "d@example.com", "password": "secret-pass-1"})
    response = client.post("/api/v1/auth/login", json={"email": "d@example.com", "password": "wrong-pass"})
    assert response.status_code == 401
    assert response.get_json()["error"]["message"] == "Невірна електронна пошта або пароль"


def test_login_sets_http_only_cookie_t05(client):
    login = register_and_login(client)
    cookie_header = " ".join(login.headers.getlist("Set-Cookie"))
    assert "access_token_cookie" in cookie_header
    assert "HttpOnly" in cookie_header
    assert "SameSite=Lax" in cookie_header


def test_solve_requires_authentication(client):
    response = client.post("/api/v1/solve", json=SOLVE)
    assert response.status_code == 401


def test_solve_requires_csrf_header(client):
    register_and_login(client)
    response = client.post("/api/v1/solve", json=SOLVE)
    assert response.status_code == 401  # CSRF-заголовок відсутній


def test_solve_returns_result_t07(client):
    register_and_login(client)
    response = client.post("/api/v1/solve", json=SOLVE, headers=csrf_headers(client))
    body = response.get_json()
    assert response.status_code == 200
    assert body["status"] == "success"
    assert body["result"] == "-x**2*cos(x) + 2*x*sin(x) + 2*cos(x) + C"


def test_solve_invalid_expression_returns_400(client):
    register_and_login(client)
    response = client.post("/api/v1/solve", json={"expression": "__import__('os')", "type": "symbolic",
                                                  "operation": "solve", "options": {}},
                           headers=csrf_headers(client))
    assert response.status_code == 400


def test_validate_endpoint(client):
    register_and_login(client)
    ok = client.post("/api/v1/validate", json={"expression": "x**2 - 4"}, headers=csrf_headers(client))
    bad = client.post("/api/v1/validate", json={"expression": "x +"}, headers=csrf_headers(client))
    assert ok.status_code == 200 and ok.get_json()["valid"] is True
    assert bad.status_code == 400


def test_capacity_exceeded_returns_503_with_retry_after(web_app, client):
    register_and_login(client)
    manager = web_app.extensions["task_manager"]
    for _ in range(4):  # заповнюємо всі слоти паралельності
        assert manager._slots.acquire(blocking=False)
    response = client.post("/api/v1/solve", json=SOLVE, headers=csrf_headers(client))
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "COMPUTE_CAPACITY_EXCEEDED"
    assert response.headers["Retry-After"] == "5"
    for _ in range(4):
        manager._slots.release()


def test_history_save_list_get_delete_and_duplicate(client):
    register_and_login(client)
    solved = client.post("/api/v1/solve", json=SOLVE, headers=csrf_headers(client)).get_json()
    payload = {"expression": SOLVE["expression"], "type": "symbolic", "operation": "solve", "result": solved}

    saved = client.post("/api/v1/history", json=payload, headers=csrf_headers(client))
    assert saved.status_code == 201                                          # UC-12
    duplicate = client.post("/api/v1/history", json=payload, headers=csrf_headers(client))
    assert duplicate.status_code == 409                                      # T-15
    item_id = saved.get_json()["id"]

    listing = client.get("/api/v1/history").get_json()
    assert len(listing) == 1 and listing[0]["id"] == item_id
    detail = client.get(f"/api/v1/history/{item_id}")
    assert detail.status_code == 200 and detail.get_json()["result"]["plot"] is not None  # T-17

    deleted = client.delete(f"/api/v1/history/{item_id}", headers=csrf_headers(client))
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/history/{item_id}").status_code == 404


def test_history_isolated_between_users(client):
    register_and_login(client, "one@example.com")
    solved = client.post("/api/v1/solve", json=SOLVE, headers=csrf_headers(client)).get_json()
    saved = client.post("/api/v1/history", json={"expression": SOLVE["expression"], "type": "symbolic",
                                                 "operation": "integrate", "result": solved},
                        headers=csrf_headers(client))
    item_id = saved.get_json()["id"]
    client.post("/api/v1/auth/logout", headers=csrf_headers(client))

    register_and_login(client, "two@example.com")
    assert client.get("/api/v1/history").get_json() == []
    assert client.get(f"/api/v1/history/{item_id}").status_code == 404      # T-16


def test_logout_revokes_token(client):
    register_and_login(client)
    headers = csrf_headers(client)
    token = client.get_cookie("access_token_cookie").value
    assert client.post("/api/v1/solve", json=SOLVE, headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    # Той самий токен після виходу відхиляється сервером (запис у token_revocations)
    client.set_cookie("access_token_cookie", token)
    assert client.post("/api/v1/solve", json=SOLVE, headers=headers).status_code == 401


def test_login_rate_limit_t19(client):
    client.post("/api/v1/auth/register", json={"email": "rl@example.com", "password": "secret-pass-1"})
    statuses = [client.post("/api/v1/auth/login", json={"email": "rl@example.com", "password": "bad-pass-0"})
                .status_code for _ in range(6)]
    assert statuses[:5] == [401] * 5
    assert statuses[5] == 429


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["database"] is True


def test_pages_render(client):
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/solve").status_code == 302  # без входу — перенаправлення


# ---------------------------------------------------------------- вимоги ТЗ, додані після РГР

def test_password_stored_as_bcrypt_hash(web_app, client):
    from app.models import User, db
    client.post("/api/v1/auth/register", json={"email": "h@example.com", "password": "secret-pass-1"})
    with web_app.app_context():
        user = db.session.query(User).filter_by(email="h@example.com").one()
        assert user.password_hash.startswith("$2b$")          # формат bcrypt
        assert "secret-pass-1" not in user.password_hash


def test_production_work_factor_is_12():
    from app import _default_config
    from app.security import hash_password
    assert _default_config()["BCRYPT_ROUNDS"] == 12
    assert hash_password("secret-pass-1", 12).startswith("$2b$12$")


def test_password_longer_than_72_bytes_is_rejected(client):
    response = client.post("/api/v1/auth/register", json={"email": "l@example.com", "password": "я" * 40})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_PASSWORD"


def test_rate_limit_is_per_account_not_per_shared_ip(client):
    for email in ("u1@example.com", "u2@example.com"):
        client.post("/api/v1/auth/register", json={"email": email, "password": "secret-pass-1"})
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": "u1@example.com", "password": "bad-pass-0"})
    assert client.post("/api/v1/auth/login", json={"email": "u1@example.com",
                                                   "password": "bad-pass-0"}).status_code == 429
    # Інший обліковий запис з тієї самої адреси (NAT) не заблоковано
    assert client.post("/api/v1/auth/login", json={"email": "u2@example.com",
                                                   "password": "secret-pass-1"}).status_code == 200


def test_proxy_fix_uses_forwarded_client_address(tmp_path):
    from app import create_app
    app = create_app({"SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'p.db'}", "TESTING": True,
                      "TRUSTED_PROXIES": 1, "BCRYPT_ROUNDS": 4})
    seen = {}

    @app.get("/_ip")
    def _ip():
        from flask import request
        seen["ip"] = request.remote_addr
        return "ok"

    app.test_client().get("/_ip", headers={"X-Forwarded-For": "203.0.113.7"})
    assert seen["ip"] == "203.0.113.7"


def test_validate_returns_error_position_and_recommendation(client):
    register_and_login(client)
    bad = client.post("/api/v1/validate", json={"expression": "x + * 2"}, headers=csrf_headers(client))
    assert bad.status_code == 400 and bad.get_json()["error"]["position"] == 5
    ok = client.post("/api/v1/validate", json={"expression": "cos(x) = x"}, headers=csrf_headers(client))
    assert ok.get_json()["recommendation"]["operation"] == "root"
    latex = client.post("/api/v1/validate", json={"expression": r"\frac{x^2-1}{x-1}"},
                        headers=csrf_headers(client))
    assert latex.get_json()["interpreted_as"] == "((x**2-1)/(x-1))"


def test_simplex_via_web_api(client):
    register_and_login(client)
    response = client.post("/api/v1/solve", json={
        "expression": "max 3x + 5y; x <= 4; 2y <= 12; 3x + 2y <= 18",
        "type": "numeric", "operation": "simplex", "options": {}}, headers=csrf_headers(client))
    assert response.status_code == 200
    assert response.get_json()["result"] == "x = 2, y = 6; Zmax = 36"


def test_critical_operations_are_logged(client, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="mathsolve.api")
    register_and_login(client)
    client.post("/api/v1/auth/logout", headers=csrf_headers(client))
    text = caplog.text
    assert "user registered" in text and "login ok" in text and "logout" in text
    assert "student@example.com" not in text   # персональні дані в журнал не потрапляють


def test_solve_page_has_preview_and_recommendation_elements(client):
    register_and_login(client)
    html = client.get("/solve").get_data(as_text=True)
    for element_id in ("preview-card", "preview", "recommendation", "error-highlight", "numeric-options"):
        assert f'id="{element_id}"' in html
