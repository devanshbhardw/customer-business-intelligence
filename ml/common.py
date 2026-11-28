"""Shared helpers for all ML jobs: DB I/O, writing results to the `ml` schema, run registry."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

from pipeline.db import PROJECT_ROOT, copy_dataframe, get_engine, run_sql_file

MODELS_DIR = PROJECT_ROOT / "models"
MODELS_DIR.mkdir(exist_ok=True)
SNAPSHOT = pd.Timestamp("2018-09-01")   # "today" for every model (same as analytics.settings)
RANDOM_STATE = 42

_engine = None


def engine():
    global _engine
    if _engine is None:
        _engine = get_engine()
        run_sql_file(_engine, PROJECT_ROOT / "database" / "04_ml_tables.sql")
    return _engine


def read_sql(sql: str, **params) -> pd.DataFrame:
    with engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


_PG_TYPES = {"i": "BIGINT", "u": "BIGINT", "f": "DOUBLE PRECISION", "b": "BOOLEAN", "M": "TIMESTAMP"}


def write_table(df: pd.DataFrame, name: str, primary_key: str | None = None) -> None:
    """Replace ml.<name> with df (fast COPY) and make it readable by cbi_readonly."""
    cols = []
    for c in df.columns:
        kind = df[c].dtype.kind
        cols.append(f'"{c}" {_PG_TYPES.get(kind, "TEXT")}')
    pk = f', PRIMARY KEY ("{primary_key}")' if primary_key else ""
    with engine().begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS ml.{name} CASCADE"))
        conn.execute(text(f"CREATE TABLE ml.{name} ({', '.join(cols)}{pk})"))
    out = df.copy()
    for c in out.columns:
        if out[c].dtype == bool:
            out[c] = np.where(out[c], "true", "false")
    copy_dataframe(engine(), out, f"ml.{name}")
    with engine().begin() as conn:
        conn.execute(text(f"GRANT SELECT ON ml.{name} TO cbi_readonly"))
    print(f"    wrote ml.{name:<24} {len(df):>8,} rows")


def log_run(model_name: str, params: dict, metrics: dict, notes: str = "") -> None:
    def _clean(d):
        return json.loads(json.dumps(d, default=lambda v: float(v) if isinstance(v, (np.floating, np.integer)) else str(v)))
    with engine().begin() as conn:
        conn.execute(text("""insert into ml.model_runs (model_name, params, metrics, notes)
                             values (:m, cast(:p as jsonb), cast(:x as jsonb), :n)"""),
                     {"m": model_name, "p": json.dumps(_clean(params)), "x": json.dumps(_clean(metrics)), "n": notes})
