"""Shared test setup.

Most API tests are about data, not login, so by default every request runs as a fake ADMIN
(dependency override). Tests that check authentication itself use the `real_auth` fixture, which removes
the override and talks to the real app.users / sessions tables.
"""
import pytest

from backend.app.auth import PERMISSIONS, current_user
from backend.app.main import app

FAKE = {"admin": {"user_id": -1, "email": "test-admin@example.test", "full_name": "Test Admin", "role": "admin",
                  "role_label": "Admin", "permissions": sorted(PERMISSIONS["admin"])},
        "analyst": {"user_id": -2, "email": "test-analyst@example.test", "full_name": "Test Analyst", "role": "analyst",
                    "role_label": "Analyst", "permissions": sorted(PERMISSIONS["analyst"])}}

app.dependency_overrides[current_user] = lambda: FAKE["admin"]


@pytest.fixture
def as_role():
    """Switch the fake user's role inside a test: as_role('analyst')."""
    def switch(role):
        app.dependency_overrides[current_user] = lambda: FAKE[role]
    yield switch
    app.dependency_overrides[current_user] = lambda: FAKE["admin"]


@pytest.fixture
def real_auth():
    saved = app.dependency_overrides.pop(current_user, None)
    yield
    app.dependency_overrides[current_user] = saved or (lambda: FAKE["admin"])


@pytest.fixture(autouse=True, scope="session")
def _remove_fake_user_audit_rows():
    """Fake test users have negative ids; drop any audit rows they created."""
    yield
    from backend.app import auth
    auth.q("delete from app.audit_log where user_id < 0")
