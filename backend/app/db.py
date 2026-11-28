"""Read-only database access for the API.

Uses READONLY_DATABASE_URL (user cbi_readonly), so the API can never modify data.
All queries are parameterised - user input is never formatted into SQL text.
"""
from __future__ import annotations

import copy
import datetime as dt
import time
import decimal
import math
from typing import Any

from sqlalchemy import text

from pipeline.db import get_engine

_engine = get_engine(readonly=True)


def _clean(v: Any) -> Any:
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


CACHE_SECONDS = 600          # data only changes when the pipeline / ML jobs run
_cache: dict[tuple, tuple[float, list[dict]]] = {}


def rows(sql: str, **params) -> list[dict]:
    key = (sql, tuple(sorted(params.items())))
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return copy.deepcopy(hit[1])
    with _engine.connect() as c:
        res = c.execute(text(sql), params)
        out = [{k: _clean(v) for k, v in r._mapping.items()} for r in res]
    if len(_cache) > 2000:
        _cache.clear()
    _cache[key] = (time.monotonic(), out)
    return copy.deepcopy(out)


def one(sql: str, **params) -> dict | None:
    r = rows(sql, **params)
    return r[0] if r else None
