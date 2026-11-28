-- =====================================================================
-- APP SCHEMA: users, roles (RBAC), team invitations, login sessions
-- Idempotent and NEVER dropped by the pipeline (users survive data rebuilds).
--
-- Security
--   * Only cbi_app (the API's auth connection) can read this schema. cbi_readonly - used by dashboards,
--     Power BI and Ask AI - has NO access, so password hashes and sessions are never exposed.
--   * Passwords: argon2id hashes. Session and invite tokens: only their SHA-256 is stored.
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS app;
REVOKE ALL ON SCHEMA app FROM PUBLIC;
REVOKE ALL ON SCHEMA app FROM cbi_readonly;

CREATE TABLE IF NOT EXISTS app.users (
    user_id        BIGSERIAL PRIMARY KEY,
    email          TEXT NOT NULL UNIQUE,                 -- stored lower-case
    full_name      TEXT NOT NULL,
    role           TEXT NOT NULL CHECK (role IN ('admin', 'manager', 'analyst')),
    password_hash  TEXT NOT NULL,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    invited_by     BIGINT REFERENCES app.users(user_id),
    last_login_at  TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS app.invitations (
    invitation_id  BIGSERIAL PRIMARY KEY,
    email          TEXT NOT NULL,
    role           TEXT NOT NULL CHECK (role IN ('admin', 'manager', 'analyst')),
    token_hash     TEXT NOT NULL UNIQUE,
    invited_by     BIGINT NOT NULL REFERENCES app.users(user_id),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at     TIMESTAMPTZ NOT NULL,
    accepted_at    TIMESTAMPTZ,
    revoked_at     TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS app.sessions (
    token_hash     TEXT PRIMARY KEY,
    user_id        BIGINT NOT NULL REFERENCES app.users(user_id) ON DELETE CASCADE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at     TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user_idx ON app.sessions (user_id);

-- simple audit trail of security-relevant actions
CREATE TABLE IF NOT EXISTS app.audit_log (
    id         BIGSERIAL PRIMARY KEY,
    at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    user_id    BIGINT,
    action     TEXT NOT NULL,          -- login, login_failed, invite, accept_invite, role_change, deactivate, ...
    detail     TEXT
);
