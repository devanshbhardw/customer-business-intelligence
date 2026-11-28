"""Database helpers: engine creation and fast bulk loading with PostgreSQL COPY."""
from __future__ import annotations

import io
import os
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def get_engine(readonly: bool = False) -> Engine:
    key = "READONLY_DATABASE_URL" if readonly else "DATABASE_URL"
    url = os.getenv(key)
    if not url:
        raise RuntimeError(f"{key} is not set. Copy .env.example to .env and fill it in.")
    return create_engine(url, future=True)


def run_sql_file(engine: Engine, path: Path) -> None:
    """Execute a .sql file (multiple statements) in one transaction."""
    sql = path.read_text(encoding="utf-8")
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.execute(sql)
        raw.commit()
    finally:
        raw.close()


def copy_dataframe(engine: Engine, df: pd.DataFrame, table: str, columns: list[str] | None = None) -> int:
    """Bulk-insert a DataFrame into an existing table using COPY (much faster than to_sql).

    `table` is schema-qualified, e.g. 'core.fact_order'. Column order follows `columns`
    (default: DataFrame columns). NaN/None become NULL.
    """
    columns = columns or list(df.columns)
    buf = io.StringIO()
    df[columns].to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    col_list = ", ".join(f'"{c}"' for c in columns)
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            with cur.copy(f"COPY {table} ({col_list}) FROM STDIN WITH (FORMAT csv, NULL '\\N')") as cp:
                while chunk := buf.read(1 << 20):
                    cp.write(chunk)
        raw.commit()
    finally:
        raw.close()
    return len(df)


def load_raw_table(engine: Engine, df: pd.DataFrame, name: str) -> int:
    """(Re)create raw.<name> with all-TEXT columns and load df exactly as read."""
    cols = ", ".join(f'"{c}" TEXT' for c in df.columns)
    with engine.begin() as conn:
        conn.execute(text(f'DROP TABLE IF EXISTS raw."{name}"'))
        conn.execute(text(f'CREATE TABLE raw."{name}" ({cols})'))
    return copy_dataframe(engine, df, f'raw."{name}"')


def scalar(engine: Engine, sql: str):
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar()
