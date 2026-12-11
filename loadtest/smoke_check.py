"""Наскрізна перевірка розгорнутого MathSolve через HTTPS.

Створює тестові облікові записи з випадковими email і паролем. Запуск: python loadtest/smoke_check.py [--base-url https://localhost]
"""
import secrets, requests, urllib3, json
urllib3.disable_warnings()
import argparse
_ap = argparse.ArgumentParser(); _ap.add_argument("--base-url", default="https://localhost")
B = _ap.parse_args().base_url.rstrip("/")
res = []
def check(name, cond, info=""):
    res.append((name, bool(cond))); print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if not cond else ""))
s = requests.Session(); s.verify = False
r = requests.get(B.replace("https://", "http://") + "/", allow_redirects=False)
check("80 -> 443 redirect", r.status_code in (301, 308) and r.headers.get("Location","").startswith("https://"), r.status_code)
r = s.get(B + "/")
h = r.headers
for k in ("Strict-Transport-Security", "Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy"):
    check(f"header {k}", k in h, h.get(k))
check("health", s.get(B + "/health").json().get("status") == "ok")
check("solve page requires login", s.get(B + "/solve", allow_redirects=False).status_code in (302, 303, 401))
email = f"smoke{secrets.randbelow(10**6)}@example.com"; pw = secrets.token_urlsafe(12)
check("register short pw 400", s.post(B + "/api/v1/auth/register", json={"email": email, "password": "1234567", "password_confirm": "1234567"}).status_code == 400)
r = s.post(B + "/api/v1/auth/register", json={"email": email, "password": pw, "password_confirm": pw}); check("register 201", r.status_code == 201, r.text[:200])
check("register dup 409", s.post(B + "/api/v1/auth/register", json={"email": email, "password": pw, "password_confirm": pw}).status_code == 409)
r = s.post(B + "/api/v1/auth/login", json={"email": email, "password": pw + "x"}); check("login wrong 401", r.status_code == 401)
r = s.post(B + "/api/v1/auth/login", json={"email": email, "password": pw}); check("login 200", r.status_code == 200, r.text[:200])
sc = r.headers.get("Set-Cookie", ""); check("cookie HttpOnly+Secure", "HttpOnly" in sc and "Secure" in sc, sc[:200])
csrf = s.cookies.get("csrf_access_token")
H = {"X-CSRF-TOKEN": csrf or ""}
check("solve without csrf rejected", s.post(B + "/api/v1/solve", json={"expression": "x+1", "type": "symbolic", "operation": "simplify", "options": {}}).status_code in (400, 401, 403))
def solve(expr, t="symbolic", op="solve", opts=None):
    return s.post(B + "/api/v1/solve", json={"expression": expr, "type": t, "operation": op, "options": opts or {}}, headers=H)
cases = [("x**2 - 5*x + 6 = 0", "symbolic", "solve", {}, "[2, 3]"), ("[x + y = 3, x - y = 1]", "symbolic", "solve", {}, "{x: 2, y: 1}"),
         ("x + y = 3; x - y = 1", "symbolic", "solve", {}, "{x: 2, y: 1}"), ("x² − 4 = 0", "symbolic", "solve", {}, "[-2, 2]"),
         ("integrate(x**2*sin(x), x)", "symbolic", "integrate", {}, "-x**2*cos(x) + 2*x*sin(x) + 2*cos(x) + C"),
         (r"\frac{d}{dx}(\sin x \cdot e^{x})", "symbolic", "differentiate", {}, "exp(x)*sin(x) + exp(x)*cos(x)"),
         ("(x**2-1)/(x-1)", "symbolic", "simplify", {}, "x + 1"), ("x**3 - 6*x**2 + 11*x - 6", "symbolic", "factor", {}, "(x - 3)*(x - 2)*(x - 1)"),
         ("(x+1)**2", "symbolic", "expand", {}, "x**2 + 2*x + 1"),
         ("-2*y", "numeric", "ode", {"t0": 0, "t1": 5, "y0": 1, "n": 1000}, "4.53999298e-05"), ("cos(x) - x", "numeric", "root", {"x0": 1}, "0.7390851332"),
         ("max 3x + 5y; x <= 4; 2y <= 12; 3x + 2y <= 18", "numeric", "simplex", {}, None)]
for e, t, op, o, exp in cases:
    r = solve(e, t, op, o); d = r.json()
    ok = r.status_code == 200 and d.get("status") == "success" and (exp is None or d.get("result") == exp)
    check(f"solve {e!r}", ok, f"{r.status_code} {d.get('status')} {d.get('result')}")
    if e.startswith("max"): check("simplex Zmax 36", "36" in json.dumps(d, ensure_ascii=False), d.get("result"))
r = solve("x**2 +* 3"); check("syntax error 400 with position", r.status_code == 400 and r.json()["error"].get("position") == 7, r.text[:200])
r = solve("__import__('os').system('id')"); check("code injection rejected", r.status_code == 400, r.text[:200])
r = solve("x" + "+x" * 300); check("too long 400", r.status_code == 400 and r.json()["error"]["code"] == "EXPRESSION_TOO_COMPLEX")
r = solve("x**2 + 1 = 0"); check("no real solution", r.status_code == 200 and r.json()["status"] == "no_solution")
r = solve("cos(x) = x"); check("no analytic solution handled", r.status_code == 200 and r.json()["status"] == "no_solution", r.text[:150])
r = s.post(B + "/api/v1/validate", json={"expression": "cos(x) = x"}, headers=H); check("validate + recommendation", r.status_code == 200 and r.json().get("recommendation"), r.text[:200])
d = solve("x**2 - 5*x + 6 = 0").json()
r = s.post(B + "/api/v1/history", json={"expression": "x**2 - 5*x + 6 = 0", "type": "symbolic", "operation": "solve", "result": d}, headers=H); check("history save 201", r.status_code == 201, r.text[:200])
hid = r.json().get("id")
check("history dup 409", s.post(B + "/api/v1/history", json={"expression": "x**2 - 5*x + 6 = 0", "type": "symbolic", "operation": "solve", "result": d}, headers=H).status_code == 409)
check("history list", any(i["id"] == hid for i in s.get(B + "/api/v1/history").json()))
check("history page html", s.get(B + f"/history/{hid}").status_code == 200)
# другий користувач не бачить запис
s2 = requests.Session(); s2.verify = False; e2 = "o" + email; s2.post(B + "/api/v1/auth/register", json={"email": e2, "password": pw, "password_confirm": pw}); s2.post(B + "/api/v1/auth/login", json={"email": e2, "password": pw})
check("isolation API 404", s2.get(B + f"/api/v1/history/{hid}").status_code == 404)
check("isolation page 404", s2.get(B + f"/history/{hid}").status_code == 404)
check("history delete 204", s.delete(B + f"/api/v1/history/{hid}", headers=H).status_code == 204)
check("deleted -> 404", s.get(B + f"/api/v1/history/{hid}").status_code == 404)
check("unknown api 404 json", s.get(B + "/api/v1/nope").status_code == 404)
r = s.post(B + "/api/v1/auth/logout", headers=H); check("logout 204", r.status_code == 204)
check("after logout 401", s.get(B + "/api/v1/history").status_code == 401)
codes = [requests.post(B + "/api/v1/auth/login", json={"email": e2, "password": "wrongpass1"}, verify=False).status_code for _ in range(6)]
check("rate limit 429 on 6th", codes[-1] == 429, codes)
print(f"\n{sum(ok for _, ok in res)}/{len(res)} passed")
raise SystemExit(0 if all(ok for _, ok in res) else 1)
