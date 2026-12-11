"""Тести HTTP-інтерфейсу обчислювального сервісу (/compute, /validate, /health) і таймауту (T-12)."""

import compute.worker as worker


def test_health(compute_client):
    response = compute_client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_compute_solve(compute_client):
    response = compute_client.post("/compute", json={"expression": "x**2 - 4", "type": "symbolic",
                                                     "operation": "solve", "options": {}})
    body = response.get_json()
    assert response.status_code == 200
    assert body["result"] == "[-2, 2]"
    assert body["request_id"]


def test_compute_invalid_expression_returns_400(compute_client):
    response = compute_client.post("/compute", json={"expression": "__import__('os')", "type": "symbolic",
                                                     "operation": "solve", "options": {}})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_EXPRESSION"


def test_compute_rejects_unknown_type(compute_client):
    response = compute_client.post("/compute", json={"expression": "x", "type": "other",
                                                     "operation": "solve"})
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "INVALID_REQUEST"


def test_validate_endpoint(compute_client):
    ok = compute_client.post("/validate", json={"expression": "sin(x)"})
    bad = compute_client.post("/validate", json={"expression": "open(x)"})
    assert ok.status_code == 200 and ok.get_json()["valid"] is True
    assert bad.status_code == 400


def test_timeout_returns_504(compute_client, monkeypatch):
    # T-12: обчислення, що не встигає за таймаут, завершується з HTTP 504
    monkeypatch.setitem(worker.TIMEOUTS, "symbolic", 0.001)
    monkeypatch.setattr(worker, "STARTUP_GRACE_S", 0.0)
    response = compute_client.post("/compute", json={"expression": "x**2 - 4", "type": "symbolic",
                                                     "operation": "solve", "options": {}})
    assert response.status_code == 504
    assert response.get_json()["error"]["code"] == "COMPUTATION_TIMEOUT"
