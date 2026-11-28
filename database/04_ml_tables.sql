-- ML schema: model outputs are (re)written by ml/*.py with pandas; this file only
-- defines the permanent model registry. Idempotent.
CREATE SCHEMA IF NOT EXISTS ml;
ALTER DEFAULT PRIVILEGES IN SCHEMA ml GRANT SELECT ON TABLES TO cbi_readonly;

CREATE TABLE IF NOT EXISTS ml.model_runs (
    run_id      BIGSERIAL PRIMARY KEY,
    model_name  TEXT NOT NULL,             -- e.g. 'segmentation_kmeans', 'clv_bgnbd_gg'
    trained_at  TIMESTAMP NOT NULL DEFAULT now(),
    params      JSONB,
    metrics     JSONB,
    notes       TEXT
);
GRANT SELECT ON ALL TABLES IN SCHEMA ml TO cbi_readonly;
