"""Login / logout, invitation acceptance, and team management (admin only)."""
from __future__ import annotations

import datetime as dt
import os
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from backend.app import auth
from backend.app.auth import (COOKIE, COOKIE_SECURE, CSRF_HEADER, CSRF_VALUE, INVITE_DAYS, ROLE_LABELS, SESSION_HOURS,
                              audit, current_user, public_user, q, require, sha256)

router = APIRouter(tags=["auth"])
Role = Literal["admin", "manager", "analyst"]


def _csrf(request: Request) -> None:
    if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise HTTPException(403, "Missing X-Requested-With header (CSRF protection).")


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(COOKIE, token, max_age=SESSION_HOURS * 3600, httponly=True, samesite="lax",
                        secure=COOKIE_SECURE, path="/")


# ------------------------------------------------------------------ login / logout / me
class LoginIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    _csrf(request)
    email = body.email.strip().lower()
    auth.check_lockout(email)
    r = q("select * from app.users where email = :e", e=email)
    if not r or not auth.verify_password(body.password, r[0]["password_hash"]) or not r[0]["is_active"]:
        auth.record_failure(email)
        audit("login_failed", r[0]["user_id"] if r else None, email)
        raise HTTPException(401, "Wrong e-mail or password.")     # same message: don't reveal which
    u = r[0]
    auth.clear_failures(email)
    _set_cookie(response, auth.create_session(u["user_id"]))
    q("update app.users set last_login_at = now() where user_id = :u", u=u["user_id"])
    audit("login", u["user_id"])
    return public_user(u)


@router.post("/auth/logout")
def logout(request: Request, response: Response, user: dict = Depends(current_user)):
    tok = request.cookies.get(COOKIE)
    if tok:
        auth.end_session(tok)
    response.delete_cookie(COOKIE, path="/")
    audit("logout", user["user_id"])
    return {"ok": True}


@router.get("/auth/me")
def me(user: dict = Depends(current_user)):
    return user


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


@router.post("/auth/change-password")
def change_password(body: PasswordIn, request: Request, response: Response, user: dict = Depends(current_user)):
    r = q("select password_hash from app.users where user_id = :u", u=user["user_id"])[0]
    if not auth.verify_password(body.current_password, r["password_hash"]):
        raise HTTPException(400, "Current password is wrong.")
    q("update app.users set password_hash = :h where user_id = :u", h=auth.hash_password(body.new_password), u=user["user_id"])
    auth.end_all_sessions(user["user_id"])                         # log out everywhere ...
    _set_cookie(response, auth.create_session(user["user_id"]))     # ... except here
    audit("change_password", user["user_id"])
    return {"ok": True}


# ------------------------------------------------------------------ invitations (public part)
def _valid_invite(token: str) -> dict:
    r = q("""select * from app.invitations where token_hash = :h and accepted_at is null and revoked_at is null
             and expires_at > now()""", h=sha256(token))
    if not r:
        raise HTTPException(404, "This invitation link is invalid, expired or already used.")
    return r[0]


@router.get("/auth/invitation/{token}")
def invitation(token: str):
    inv = _valid_invite(token)
    return {"email": inv["email"], "role": inv["role"], "role_label": ROLE_LABELS[inv["role"]],
            "expires_at": inv["expires_at"].isoformat()}


class AcceptIn(BaseModel):
    token: str = Field(max_length=200)
    full_name: str = Field(min_length=2, max_length=100)
    password: str = Field(max_length=200)


@router.post("/auth/accept-invite")
def accept_invite(body: AcceptIn, request: Request, response: Response):
    _csrf(request)
    inv = _valid_invite(body.token)
    if q("select 1 from app.users where email = :e", e=inv["email"]):
        raise HTTPException(409, "An account with this e-mail already exists. Please log in.")
    u = q("""insert into app.users (email, full_name, role, password_hash, invited_by)
             values (:e, :n, :r, :h, :b) returning *""",
          e=inv["email"], n=body.full_name.strip(), r=inv["role"], h=auth.hash_password(body.password),
          b=inv["invited_by"])[0]
    q("update app.invitations set accepted_at = now() where invitation_id = :i", i=inv["invitation_id"])
    _set_cookie(response, auth.create_session(u["user_id"]))
    audit("accept_invite", u["user_id"], inv["email"])
    return public_user(u)


# ------------------------------------------------------------------ team management (admin)
admin = require("manage_team")


@router.get("/team/users")
def team_users(user: dict = Depends(admin)):
    return q("""select user_id, email, full_name, role, is_active, created_at, last_login_at,
                       (select full_name from app.users i where i.user_id = u.invited_by) as invited_by
                from app.users u order by is_active desc, role, full_name""")


class UserPatch(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


@router.patch("/team/users/{user_id}")
def update_user(user_id: int, body: UserPatch, user: dict = Depends(admin)):
    target = q("select * from app.users where user_id = :u", u=user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    if user_id == user["user_id"]:
        raise HTTPException(400, "You can't change your own role or deactivate yourself.")
    t = target[0]
    demoting_admin = t["role"] == "admin" and t["is_active"] and (body.role not in (None, "admin") or body.is_active is False)
    if demoting_admin and q("select count(*) n from app.users where role = 'admin' and is_active")[0]["n"] <= 1:
        raise HTTPException(400, "There must always be at least one active admin.")
    if body.role is not None:
        q("update app.users set role = :r where user_id = :u", r=body.role, u=user_id)
        audit("role_change", user["user_id"], f"{t['email']}: {t['role']} -> {body.role}")
    if body.is_active is not None:
        q("update app.users set is_active = :a where user_id = :u", a=body.is_active, u=user_id)
        audit("activate" if body.is_active else "deactivate", user["user_id"], t["email"])
    auth.end_all_sessions(user_id)              # new role / deactivation applies immediately
    return q("select user_id, email, full_name, role, is_active from app.users where user_id = :u", u=user_id)[0]


@router.get("/team/invitations")
def team_invitations(user: dict = Depends(admin)):
    return q("""select i.invitation_id, i.email, i.role, i.created_at, i.expires_at, i.accepted_at, i.revoked_at,
                       u.full_name as invited_by,
                       case when i.accepted_at is not null then 'accepted' when i.revoked_at is not null then 'revoked'
                            when i.expires_at < now() then 'expired' else 'pending' end as status
                from app.invitations i join app.users u on u.user_id = i.invited_by
                order by i.created_at desc limit 100""")


class InviteIn(BaseModel):
    email: str = Field(min_length=5, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: Role


@router.post("/team/invitations")
def invite(body: InviteIn, request: Request, user: dict = Depends(admin)):
    email = body.email.strip().lower()
    if q("select 1 from app.users where email = :e", e=email):
        raise HTTPException(409, "This person already has an account.")
    q("""update app.invitations set revoked_at = now()
         where email = :e and accepted_at is null and revoked_at is null""", e=email)   # one live invite per e-mail
    token = secrets.token_urlsafe(32)
    q("""insert into app.invitations (email, role, token_hash, invited_by, expires_at)
         values (:e, :r, :h, :b, :x)""", e=email, r=body.role, h=sha256(token), b=user["user_id"],
      x=auth.now() + dt.timedelta(days=INVITE_DAYS))
    audit("invite", user["user_id"], f"{email} as {body.role}")
    origin = os.getenv("APP_URL", "http://localhost:3000").rstrip("/")     # not taken from request headers
    return {"email": email, "role": body.role, "expires_in_days": INVITE_DAYS,
            "invite_url": f"{origin}/accept-invite?token={token}",
            "note": "Send this link to the person (no e-mail server is configured). It works once and expires in 7 days."}


@router.delete("/team/invitations/{invitation_id}")
def revoke_invite(invitation_id: int, user: dict = Depends(admin)):
    r = q("""update app.invitations set revoked_at = now()
             where invitation_id = :i and accepted_at is null and revoked_at is null returning email""", i=invitation_id)
    if not r:
        raise HTTPException(404, "No pending invitation with this id.")
    audit("revoke_invite", user["user_id"], r[0]["email"])
    return {"ok": True}
