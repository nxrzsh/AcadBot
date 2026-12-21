"""20 bad logins in a minute get 429s, and a good login still works afterwards."""
from fastapi.testclient import TestClient

import main
from app.routes import auth_routes
from auth import hash_password


class FakeStudents:
    def __init__(self):
        self.docs = {
            usn: {"usn": usn, "name": name, "password": hash_password(pw)}
            for usn, name, pw in [
                ("1XX00CS001", "Test Student One", "right-pass-1"),
                ("1XX00CS002", "Test Student Two", "right-pass-2"),
            ]
        }

    async def find_one(self, query, projection=None):
        return self.docs.get(query["usn"])


def make_client(monkeypatch):
    monkeypatch.setattr(auth_routes, "students_col", FakeStudents())
    monkeypatch.setattr(auth_routes, "throttle", type(auth_routes.throttle)(
        window=60, max_per_user=5, max_per_ip=20))
    return TestClient(main.app)


def login(client, usn, password):
    return client.post("/auth/login", json={"usn": usn, "password": password})


def test_twenty_bad_logins_get_429_with_retry_after(monkeypatch):
    client = make_client(monkeypatch)
    statuses = [login(client, "1XX00CS001", "wrong").status_code for _ in range(20)]
    assert statuses[:5] == [401] * 5
    assert statuses[5:] == [429] * 15
    blocked = login(client, "1XX00CS001", "wrong")
    assert int(blocked.headers["Retry-After"]) > 0


def test_good_login_for_another_user_still_works_after_a_lockout(monkeypatch):
    client = make_client(monkeypatch)
    for _ in range(20):
        login(client, "1XX00CS001", "wrong")
    ok = login(client, "1XX00CS002", "right-pass-2")
    assert ok.status_code == 200 and "access_token" in ok.json()


def test_correct_password_is_also_refused_while_locked_out(monkeypatch):
    client = make_client(monkeypatch)
    for _ in range(5):
        login(client, "1XX00CS001", "wrong")
    assert login(client, "1XX00CS001", "right-pass-1").status_code == 429
