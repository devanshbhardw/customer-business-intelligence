"""Thin, robust wrapper around the Gemini API.

* Reads GEMINI_API_KEY / GEMINI_MODEL from .env. If no key is set, `available()` is False and callers
  fall back to non-LLM output - the platform works without an LLM.
* Retries temporary errors (503 overloaded, 429 rate limit, timeouts) with exponential back-off, then
  falls back to other Flash models the key can use.
* Caches every answer in ml.llm_cache (keyed by a hash of model-independent prompt), so re-running the
  pipeline costs nothing and gives identical text.
* Only review text and aggregate statistics are sent - never customer identifiers.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time

from sqlalchemy import text

from ml.common import engine
from pipeline.db import PROJECT_ROOT

FALLBACK_MODELS = ["gemini-flash-latest", "gemini-3.7-flash", "gemini-3.5-flash",
                   "gemini-flash-lite-latest", "gemini-3.1-flash-lite"]
TIMEOUT_MS = 90_000
RETRIES_PER_MODEL = 2

_client = None
_skip: set[str] = set()      # models that failed every retry in this run -> don't retry them on every call


def available() -> bool:
    return bool(os.getenv("GEMINI_API_KEY", "").strip())


def _models() -> list[str]:
    first = os.getenv("GEMINI_MODEL", "").strip()
    return [m for m in dict.fromkeys([first, *FALLBACK_MODELS]) if m]


def _get_client():
    global _client
    if _client is None:
        from google import genai
        from google.genai import types
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip(),
                               http_options=types.HttpOptions(timeout=TIMEOUT_MS))
    return _client


def _ensure_cache():
    with engine().begin() as c:
        c.execute(text("""create table if not exists ml.llm_cache (
                            prompt_hash text primary key, model text, prompt text, response text,
                            created_at timestamp default now())"""))


def _cache_get(h: str) -> str | None:
    with engine().connect() as c:
        return c.execute(text("select response from ml.llm_cache where prompt_hash = :h"), {"h": h}).scalar()


def _cache_put(h: str, model: str, prompt: str, response: str):
    with engine().begin() as c:
        c.execute(text("""insert into ml.llm_cache (prompt_hash, model, prompt, response) values (:h, :m, :p, :r)
                          on conflict (prompt_hash) do update set response = excluded.response, model = excluded.model"""),
                  {"h": h, "m": model, "p": prompt, "r": response})


def generate(prompt: str, as_json: bool = False, temperature: float = 0.2) -> str:
    """Return the model's text (cached). Raises RuntimeError if every model/retry fails."""
    _ensure_cache()
    h = hashlib.sha256(f"{as_json}|{temperature}|{prompt}".encode()).hexdigest()
    cached = _cache_get(h)
    if cached is not None:
        return cached
    from google.genai import types
    cfg = types.GenerateContentConfig(temperature=temperature,
                                      response_mime_type="application/json" if as_json else "text/plain")
    last_err = None
    for model in [m for m in _models() if m not in _skip] or _models():
        for attempt in range(RETRIES_PER_MODEL):
            try:
                resp = _get_client().models.generate_content(model=model, contents=prompt, config=cfg)
                out = (resp.text or "").strip()
                if out:
                    _cache_put(h, model, prompt, out)
                    return out
                last_err = RuntimeError("empty response")
            except Exception as e:  # noqa: BLE001 - classify below
                last_err = e
                msg = str(e)
                if re.search(r"\b(404|NOT_FOUND|403|PERMISSION_DENIED|400|INVALID_ARGUMENT)\b", msg):
                    break                       # this model will never work -> next model
            time.sleep(min(60, 4 * 2 ** attempt))
        _skip.add(model)
        print(f"    [llm] model {model} unavailable ({str(last_err)[:80]}...), trying next")
    raise RuntimeError(f"All Gemini models failed: {last_err}")


_cooldown: dict[str, float] = {}     # interactive use: model -> time until which it is skipped


log = logging.getLogger("cbi.llm")          # per-attempt timings at DEBUG level
_no_thinking_cfg: set[str] = set()   # kept for compatibility: models that accept no thinking setting at all
_thinking_override: dict[str, str | None] = {}   # model -> thinking level it accepts ("LOW"), None = no setting
_STATE = PROJECT_ROOT / "models" / "gemini_last_good_model.txt"   # survives API restarts
COOLDOWN = {"quota": 3600, "busy": 120, "bad_request": 3600}      # seconds a failing model is skipped


def _last_good() -> str | None:
    try:
        return _STATE.read_text().strip() or None
    except OSError:
        return None


def _remember_good(model: str) -> None:
    try:
        if _last_good() != model:
            _STATE.parent.mkdir(exist_ok=True)
            _STATE.write_text(model)
    except OSError:
        pass


def _with_thinking(config, level: str | None):
    try:
        from google.genai import types
        tc = None if level is None else types.ThinkingConfig(thinking_level=level)
        return config.model_copy(update={"thinking_config": tc})
    except Exception:  # noqa: BLE001
        return config


def _without_thinking(config):
    return _with_thinking(config, None)


def _failure_kind(msg: str) -> str:
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        return "quota"
    if re.search(r"\b(400|INVALID_ARGUMENT|403|PERMISSION_DENIED|404|NOT_FOUND)\b", msg):
        return "bad_request"
    return "busy"                                   # 503 overloaded, timeouts, network errors


def generate_raw(contents, config, cooldown_seconds: int | None = None, deadline: float | None = None):
    """Uncached call for interactive features (chat with tools). Returns (response, model).

    Built for speed on the free tier:
      * the model that answered last time is tried FIRST (remembered in models/, also across restarts);
      * one attempt per model, no back-off sleeps; failing models are skipped for a while
        (quota used up 429 -> 1 h, overloaded 503 -> 2 min, unsupported -> 1 h);
      * a model that rejects the requested thinking level is retried with "LOW", then with no setting.
    Stops at `deadline` (time.time() value) and raises RuntimeError with a readable message.
    """
    now = time.time()
    order = _models()
    good = _last_good()
    if good in order:
        order = [good] + [m for m in order if m != good]
    models = [m for m in order if _cooldown.get(m, 0) < now] or order
    last_err = None
    for model in models:
        cfg = _with_thinking(config, _thinking_override[model]) if model in _thinking_override else config
        for _ in range(3):
            if deadline and time.time() > deadline:
                raise RuntimeError("Gemini is too slow right now (free tier is busy) — please try again in a minute.")
            t0 = time.time()
            try:
                out = _get_client().models.generate_content(model=model, contents=contents, config=cfg), model
                log.debug("gemini %s ok in %.1fs (thinking=%s)", model, time.time() - t0,
                          getattr(getattr(cfg, "thinking_config", None), "thinking_level", None))
                _remember_good(model)
                return out
            except Exception as e:  # noqa: BLE001
                last_err = e
                msg = str(e)
                log.debug("gemini %s FAILED in %.1fs: %s", model, time.time() - t0, msg[:160])
                tc = getattr(cfg, "thinking_config", None)
                if tc is not None and re.search(r"think", msg, re.I) and _failure_kind(msg) == "bad_request":
                    level = str(getattr(tc, "thinking_level", "") or "")
                    nxt = None if level.endswith("LOW") else "LOW"   # MINIMAL -> LOW -> no setting
                    _thinking_override[model] = nxt
                    if nxt is None:
                        _no_thinking_cfg.add(model)
                    cfg = _with_thinking(cfg, nxt)
                    continue
                break                                    # quota / busy / other bad request -> next model now
        _cooldown[model] = time.time() + (cooldown_seconds or COOLDOWN[_failure_kind(str(last_err))])
    msg = str(last_err)
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        raise RuntimeError("Gemini free-tier quota is used up for now — please try again later (or use a paid API key).")
    if "503" in msg or "UNAVAILABLE" in msg:
        raise RuntimeError("Gemini is overloaded right now — please try again in a moment.")
    raise RuntimeError(f"Gemini request failed: {msg[:200]}")


def generate_json(prompt: str, temperature: float = 0.2) -> dict | list:
    raw = generate(prompt, as_json=True, temperature=temperature)
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    return json.loads(raw)
