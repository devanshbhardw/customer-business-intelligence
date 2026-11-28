"""Authentication & role-based access control (RBAC).

Roles -> permissions (one place to change who can do what):
    admin    everything, incl. managing the team (invite, change roles, deactivate)
    manager  all data incl. customer contact details (PII), exports, Ask AI
    analyst  dashboards, listings and Ask AI; customer e-mail / phone / surname are MASKED; no exports

Security design
  * Passwords hashed with argon2id (argon2-cffi). Minimum length 10.
  * Login creates a random 256-bit session token. The browser gets it in an httpOnly, SameSite=Lax cookie
    (JavaScript can't read it); the database stores only its SHA-256, so a DB leak can't be replayed.
    Logout / deactivation / role change take effect immediately (sessions are checked on every request).
  * State-changing requests (POST/PATCH/DELETE) must carry the header `X-Requested-With: cbi`, which a
    cross-site form can't send -> CSRF protection on top of SameSite.
  * Repeated failed logins for an e-mail are locked for 5 minutes (in-memory, per API process).
  * The auth tables live in schema `app`, readable only by cbi_app - never by cbi_readonly / Ask AI.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import secrets
import time
from collections import defaultdict

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import text

from pipeline.db import PROJECT_ROOT, get_engine, run_sql_file

ROLES = ("admin", "manager", "analyst")
PERMISSIONS = {
    "admin":   {"view_dashboards", "view_customer_pii", "export_data", "use_ask_ai", "manage_team"},
    "manager": {"view_dashboards", "view_customer_pii", "export_data", "use_ask_ai"},
    "analyst": {"view_dashboards", "use_ask_ai"},
}
ROLE_LABELS = {"admin": "Admin", "manager": "Manager", "analyst": "Analyst"}

COOKIE = "cbi_session"
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "12"))
INVITE_DAYS = 7
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"   # set true behind HTTPS
MIN_PASSWORD = 10
CSRF_HEADER, CSRF_VALUE = "x-requested-with", "cbi"

_ph = PasswordHasher()
_engine = None


def engine():
    """Writer connection used ONLY for the app schema (auth). Data queries stay on cbi_readonly."""
    global _engine
    if _engine is None:
        _engine = get_engine()
        run_sql_file(_engine, PROJECT_ROOT / "database" / "06_app_auth.sql")   # idempotent
    return _engine


def q(sql: str, **params) -> list[dict]:
    with engine().begin() as c:
        res = c.execute(text(sql), params)
        return [dict(r._mapping) for r in res] if res.returns_rows else []


def sha256(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# ------------------------------------------------------------------ passwords
def hash_password(pw: str) -> str:
    check_password_strength(pw)
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except (VerificationError, InvalidHashError):
        return False


def check_password_strength(pw: str) -> None:
    if len(pw) < MIN_PASSWORD:
        raise HTTPException(400, f"Password must be at least {MIN_PASSWORD} characters.")
    if pw.isdigit() or pw.isalpha():
        raise HTTPException(400, "Password must mix letters with numbers or symbols.")


# ------------------------------------------------------------------ audit + lockout
def audit(action: str, user_id: int | None = None, detail: str = "") -> None:
    q("insert into app.audit_log (user_id, action, detail) values (:u, :a, :d)", u=user_id, a=action, d=detail[:500])


_failures: dict[str, list[float]] = defaultdict(list)
LOCK_AFTER, LOCK_SECONDS = 5, 300


def check_lockout(email: str) -> None:
    recent = [t for t in _failures[email] if time.time() - t < LOCK_SECONDS]
    _failures[email] = recent
    if len(recent) >= LOCK_AFTER:
        raise HTTPException(429, "Too many failed attempts. Try again in 5 minutes.")


def record_failure(email: str) -> None:
    _failures[email].append(time.time())


def clear_failures(email: str) -> None:
    _failures.pop(email, None)


# ------------------------------------------------------------------ sessions
def create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    q("insert into app.sessions (token_hash, user_id, expires_at) values (:h, :u, :e)",
      h=sha256(token), u=user_id, e=now() + dt.timedelta(hours=SESSION_HOURS))
    q("delete from app.sessions where expires_at < now()")          # housekeeping
    return token


def end_session(token: str) -> None:
    q("delete from app.sessions where token_hash = :h", h=sha256(token))


def end_all_sessions(user_id: int) -> None:
    q("delete from app.sessions where user_id = :u", u=user_id)


def public_user(u: dict) -> dict:
    return {"user_id": u["user_id"], "email": u["email"], "full_name": u["full_name"], "role": u["role"],
            "role_label": ROLE_LABELS[u["role"]], "permissions": sorted(PERMISSIONS[u["role"]])}


def _token_from(request: Request) -> str | None:
    tok = request.cookies.get(COOKIE)
    if not tok:
        h = request.headers.get("authorization", "")
        if h.lower().startswith("bearer "):
            tok = h[7:].strip()
    return tok or None


def current_user(request: Request) -> dict:
    """FastAPI dependency: the logged-in, active user, or 401."""
    tok = _token_from(request)
    if not tok:
        raise HTTPException(401, "Please log in.")
    r = q("""select u.* from app.sessions s join app.users u using (user_id)
             where s.token_hash = :h and s.expires_at > now() and u.is_active""", h=sha256(tok))
    if not r:
        raise HTTPException(401, "Your session has expired. Please log in again.")
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.cookies.get(COOKIE) \
            and request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise HTTPException(403, "Missing X-Requested-With header (CSRF protection).")
    return public_user(r[0])


def require(permission: str):
    """FastAPI dependency factory: user must have `permission`."""
    def dep(user: dict = Depends(current_user)) -> dict:
        if permission not in user["permissions"]:
            raise HTTPException(403, f"Your role ({user['role_label']}) can't do this.")
        return user
    return dep


def can(user: dict, permission: str) -> bool:
    return permission in user.get("permissions", [])
