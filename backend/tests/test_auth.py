"""Real login, sessions, RBAC and invitations (uses the database; test users are removed afterwards)."""
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app import auth
from backend.app.main import app

H = {"X-Requested-With": "cbi"}
PW = "Correct-horse-42"


@pytest.fixture
def users(real_auth):
    tag = uuid.uuid4().hex[:8]
    made = {}
    for role in ("admin", "manager", "analyst"):
        email = f"pytest-{role}-{tag}@example.test"
        made[role] = auth.q("""insert into app.users (email, full_name, role, password_hash)
                               values (:e, :n, :r, :h) returning user_id, email""",
                            e=email, n=f"Pytest {role}", r=role, h=auth.hash_password(PW))[0]
    yield made
    auth.q("delete from app.invitations where email like :p or invited_by in (select user_id from app.users where email like :p)",
           p=f"%{tag}%")
    auth.q("delete from app.users where email like :p", p=f"%{tag}%")


def login(email, pw=PW):
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"email": email, "password": pw}, headers=H)
    return c, r


def test_everything_requires_login(real_auth):
    c = TestClient(app)
    for path in ["/api/overview", "/api/data/customers", "/api/data/orders", "/api/auth/me", "/api/team/users"]:
        assert c.get(path).status_code == 401, path
    assert c.get("/api/health").status_code == 200


def test_login_logout_and_wrong_password(users):
    c, r = login(users["analyst"]["email"], "wrong-password-1")
    assert r.status_code == 401
    c, r = login(users["analyst"]["email"])
    assert r.status_code == 200 and r.json()["role"] == "analyst"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert c.get("/api/auth/me").json()["email"] == users["analyst"]["email"]
    assert c.post("/api/auth/logout", headers=H).status_code == 200
    assert c.get("/api/auth/me").status_code == 401                  # session really ended


def test_login_needs_csrf_header(users):
    r = TestClient(app).post("/api/auth/login", json={"email": users["admin"]["email"], "password": PW})
    assert r.status_code == 403


def test_rbac_permissions(users):
    analyst, _ = login(users["analyst"]["email"])
    manager, _ = login(users["manager"]["email"])
    admin, _ = login(users["admin"]["email"])
    assert analyst.get("/api/team/users").status_code == 403         # only admin manages the team
    assert manager.get("/api/team/users").status_code == 403
    assert admin.get("/api/team/users").status_code == 200
    assert analyst.get("/api/churn/customers.csv").status_code == 403   # analyst can't export
    assert manager.get("/api/churn/customers.csv").status_code == 200
    # PII: analyst sees masked contact details, manager sees them in full
    a = analyst.get("/api/data/customers?page_size=5").json()["rows"][0]
    m = manager.get("/api/data/customers?page_size=5").json()["rows"][0]
    assert "•" in a["email"] and "•" in a["phone"] and a.get("pii_masked")
    assert "•" not in m["email"] and m["email"].endswith("@example.com")


def test_invitation_flow(users):
    admin, _ = login(users["admin"]["email"])
    tag = users["admin"]["email"].split("-")[-1].split("@")[0]
    email = f"pytest-invitee-{tag}@example.test"
    r = admin.post("/api/team/invitations", json={"email": email, "role": "manager"}, headers=H)
    assert r.status_code == 200
    token = r.json()["invite_url"].split("token=")[1]
    pub = TestClient(app)
    assert pub.get(f"/api/auth/invitation/{token}").json()["role"] == "manager"
    weak = pub.post("/api/auth/accept-invite", json={"token": token, "full_name": "New Person", "password": "short"}, headers=H)
    assert weak.status_code == 400                                   # password policy
    ok = pub.post("/api/auth/accept-invite", json={"token": token, "full_name": "New Person", "password": PW}, headers=H)
    assert ok.status_code == 200 and ok.json()["role"] == "manager"
    assert pub.get("/api/auth/me").json()["email"] == email          # logged in straight away
    again = TestClient(app).post("/api/auth/accept-invite", json={"token": token, "full_name": "X Y", "password": PW}, headers=H)
    assert again.status_code == 404                                  # link works only once


def test_admin_safety_rules(users):
    admin, me = login(users["admin"]["email"])
    my_id = me.json()["user_id"]
    assert admin.patch(f"/api/team/users/{my_id}", json={"role": "analyst"}, headers=H).status_code == 400
    # role change applies immediately: the analyst's existing session is ended
    analyst, a = login(users["analyst"]["email"])
    r = admin.patch(f"/api/team/users/{a.json()['user_id']}", json={"role": "manager"}, headers=H)
    assert r.status_code == 200 and r.json()["role"] == "manager"
    assert analyst.get("/api/auth/me").status_code == 401
    # deactivated users can't log in
    admin.patch(f"/api/team/users/{a.json()['user_id']}", json={"is_active": False}, headers=H)
    assert login(users["analyst"]["email"])[1].status_code == 401


def test_password_is_hashed_not_stored(users):
    h = auth.q("select password_hash from app.users where email = :e", e=users["admin"]["email"])[0]["password_hash"]
    assert h.startswith("$argon2") and PW not in h


def test_readonly_user_cannot_read_auth_tables():
    from sqlalchemy import text
    from pipeline.db import get_engine
    with get_engine(readonly=True).connect() as c, pytest.raises(Exception):
        c.execute(text("select count(*) from app.users"))
