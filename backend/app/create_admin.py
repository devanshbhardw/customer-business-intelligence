"""Create (or reset) an admin account from the command line - the first user of the platform.

    python -m backend.app.create_admin

Asks for e-mail, name and password (the password is typed hidden). Run it once after installing;
afterwards the admin invites everyone else from the web app (Admin > Team).
"""
from __future__ import annotations

import getpass
import sys

from fastapi import HTTPException

from backend.app import auth


def main() -> int:
    print("Create an ADMIN account for the CBI platform\n")
    email = input("E-mail: ").strip().lower()
    if "@" not in email:
        print("That doesn't look like an e-mail address.")
        return 1
    name = input("Full name: ").strip() or email.split("@")[0]
    pw = getpass.getpass(f"Password (min {auth.MIN_PASSWORD} characters, letters + numbers/symbols): ")
    if pw != getpass.getpass("Repeat password: "):
        print("Passwords don't match.")
        return 1
    try:
        hashed = auth.hash_password(pw)
    except HTTPException as e:
        print(e.detail)
        return 1
    existing = auth.q("select user_id from app.users where email = :e", e=email)
    if existing:
        auth.q("update app.users set password_hash = :h, role = 'admin', is_active = true, full_name = :n where email = :e",
               h=hashed, n=name, e=email)
        auth.end_all_sessions(existing[0]["user_id"])
        auth.audit("admin_reset_cli", existing[0]["user_id"], email)
        print(f"\nUpdated existing user {email}: role admin, new password set.")
    else:
        u = auth.q("""insert into app.users (email, full_name, role, password_hash) values (:e, :n, 'admin', :h)
                      returning user_id""", e=email, n=name, h=hashed)[0]
        auth.audit("admin_created_cli", u["user_id"], email)
        print(f"\nAdmin {email} created. Log in at http://localhost:3000/login")
    return 0


if __name__ == "__main__":
    sys.exit(main())
