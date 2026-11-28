"""POST /api/ask - natural-language questions answered from the database by Gemini."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from backend.app import ask as engine
from backend.app import ask_scope as scope
from backend.app.auth import audit, require
from ml import llm

router = APIRouter(tags=["ask"], dependencies=[Depends(require("use_ask_ai"))])


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=4000)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=12)


@router.get("/ask/status")
def status():
    return {"enabled": llm.available(), "model": llm._models()[0] if llm.available() else None}


@router.post("/ask")
async def ask(q: Question, user: dict = Depends(require("use_ask_ai"))):
    wait = scope.rate_limit(user["user_id"])
    if wait:
        raise HTTPException(429, f"Too many questions. Please wait {wait // 60 + 1} minute(s) and try again.")
    reason = scope.precheck(q.question)
    if reason:                                   # instant refusal, Gemini is never called
        audit("ask_refused", user["user_id"], f"{reason}: {q.question[:300]}")
        return {"answer": scope.REFUSAL, "queries": [], "model": None, "refused": True, "reason": reason}
    if not llm.available():
        raise HTTPException(503, "Ask AI is disabled: set GEMINI_API_KEY in .env and restart the API.")
    try:
        out = await run_in_threadpool(engine.ask, q.question, [t.model_dump() for t in q.history])
        if out.get("refused"):
            audit("ask_refused", user["user_id"], f"{out.get('reason')}: {q.question[:300]}")
        return out
    except RuntimeError as e:
        raise HTTPException(503, str(e)) from e
