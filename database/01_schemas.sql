-- Run as cbi_app (owner of database cbi). Idempotent.
CREATE SCHEMA IF NOT EXISTS raw;        -- CSVs exactly as downloaded (text columns)
CREATE SCHEMA IF NOT EXISTS core;       -- cleaned, typed star schema
CREATE SCHEMA IF NOT EXISTS analytics;  -- KPI / RFM views
CREATE SCHEMA IF NOT EXISTS ml;         -- model outputs (predictions, scores)

-- Read-only user (web app, Power BI, AI chat) can read everything except raw.
GRANT USAGE ON SCHEMA core, analytics, ml TO cbi_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA core, analytics, ml GRANT SELECT ON TABLES TO cbi_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA core, analytics, ml TO cbi_readonly;
