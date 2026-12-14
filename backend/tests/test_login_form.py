"""Owner 2026-12-14: 브라우저 비밀번호 관리자 저장용 일반 폼 로그인(페이지 이동) — 같은 출처만, 실패는 /login?error=. 합성 계정."""
from fastapi.testclient import TestClient

from app.main import app

PW = "Demo!2026"
SAME = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}


def _post(c, data, headers):
    return c.post("/api/auth/login-form", data=data, headers=headers, follow_redirects=False)


def test_form_login_sets_cookie_and_redirects():
    c = TestClient(app)
    r = _post(c, {"username": "staff.a@demo.local", "password": PW, "next": "/reports"}, SAME)
    assert r.status_code == 303 and r.headers["location"] == "/reports" and "set-cookie" in r.headers
    assert c.get("/api/auth/me").status_code == 200


def test_form_login_failures_and_safety():
    c = TestClient(app)
    bad = _post(c, {"username": "staff.a@demo.local", "password": "wrong", "next": "/"}, SAME)
    assert bad.status_code == 303 and bad.headers["location"].startswith("/login?error=INVALID_CREDENTIALS") and "set-cookie" not in bad.headers
    cross = _post(c, {"username": "staff.a@demo.local", "password": PW}, {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"})
    assert cross.headers["location"] == "/login?error=ORIGIN" and "set-cookie" not in cross.headers     # 로그인 위조 방어
    noorigin = _post(c, {"username": "staff.a@demo.local", "password": PW}, {})
    assert noorigin.headers["location"] == "/login?error=ORIGIN"
    ext = _post(c, {"username": "staff.a@demo.local", "password": PW, "next": "//evil.example/x"}, SAME)
    assert ext.headers["location"] == "/"                                                              # 외부 주소로 보내지 않음


def test_json_login_still_works():
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": "staff.b@demo.local", "password": PW})
    assert r.status_code == 200 and r.json()["email"] == "staff.b@demo.local"
